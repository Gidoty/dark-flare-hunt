"""Sentinel-2 L2A access via the Microsoft Planetary Computer STAC API (free, no account needed
for read access; assets are signed with short-lived anonymous SAS tokens)."""
from __future__ import annotations

import math
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import planetary_computer as pc
from shapely.geometry import Point, shape
import pystac_client
import rasterio
from rasterio.windows import Window
from rasterio.warp import transform as warp_transform

STAC_URL = "https://planetarycomputer.microsoft.com/api/stac/v1"
COLLECTION = "sentinel-2-l2a"
ITEM_URL = f"{STAC_URL}/collections/{COLLECTION}/items/"
GDAL_ENV = dict(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif",
                GDAL_HTTP_MAX_RETRY="5", GDAL_HTTP_RETRY_DELAY="2", GDAL_HTTP_TIMEOUT="60")


def open_catalog():
    return pystac_client.Client.open(STAC_URL)


def search_scenes(cat, lat, lon, start, end):
    """All L2A acquisitions covering the point in [start, end], one item per acquisition.

    Neighbouring MGRS tiles overlap, so a site can appear in up to four items of the same
    acquisition. We keep the item whose footprint has the site farthest from its edge (best
    centred, least chance of a clipped window), so each overpass is counted once.
    """
    s = cat.search(collections=[COLLECTION], intersects={"type": "Point", "coordinates": [lon, lat]},
                   datetime=f"{start}/{end}", limit=100)
    pt = Point(lon, lat)
    best = {}
    for it in s.items():
        key = it.datetime.replace(microsecond=0)
        margin = pt.distance(shape(it.geometry).boundary) if it.geometry else 0.0
        if key not in best or margin > best[key][0]:
            best[key] = (margin, it)
    return sorted((v[1] for v in best.values()), key=lambda i: i.datetime)


def boa_offset(item) -> float:
    """L2A processing baseline >= 04.00 (from 2022-01-25) adds +1000 to DN: reflectance = (DN-1000)/10000.
    The STAC items carry no raster:bands offset, so it is applied here from the baseline field."""
    base = item.properties.get("s2:processing_baseline")
    if base is None:
        raise ValueError(f"{item.id}: no s2:processing_baseline, cannot choose reflectance offset")
    return -0.1 if float(base) >= 4.0 else 0.0


def scene_meta(it):
    p = it.properties
    return {"scene_id": it.id, "date": it.datetime.date().isoformat(), "datetime": it.datetime.isoformat(),
            "tile": p.get("s2:mgrs_tile"), "relative_orbit": p.get("sat:relative_orbit"),
            "tile_cloud_cover": p.get("eo:cloud_cover"), "platform": p.get("platform"),
            "link": ITEM_URL + it.id}


def _read_band(item, band, lat, lon, half):
    href = item.assets[band].href
    with rasterio.Env(**GDAL_ENV), rasterio.open(href) as r:
        x, y = warp_transform("EPSG:4326", r.crs, [lon], [lat])
        col_f, row_f = ~r.transform * (x[0], y[0])
        r0, c0 = math.floor(row_f) - half, math.floor(col_f) - half
        arr = r.read(1, window=Window(c0, r0, 2 * half + 1, 2 * half + 1), boundless=True, fill_value=0)
        centre = (row_f - 0.5 - r0, col_f - 0.5 - c0)
    return arr, centre


def read_window(item, lat, lon, half_px, bands=("SCL", "B11", "B12")):
    """Windowed read centred on the site. Returns dict of arrays (reflectance 0..1 for B*, uint8 SCL)
    and the (row, col) of the site inside the window. Out-of-tile pixels come back as SCL 0."""
    signed = pc.sign(item)
    out, centre = {}, None
    for b in bands:
        arr, c = _read_band(signed, b, lat, lon, half_px)
        centre = c
        if b == "SCL":
            out[b] = arr.astype(np.uint8)
        else:
            refl = arr.astype(np.float32) * 1e-4 + boa_offset(item)
            refl[arr == 0] = 0.0
            np.clip(refl, 0.0, None, out=refl)
            out[b] = refl
    out["centre"] = centre
    return out


def parallel(fn, jobs, workers=8):
    """Run fn over jobs with a thread pool; exceptions are returned, not raised, so one failed
    read never aborts the batch and is never silently dropped (caller must inspect)."""
    def wrap(j):
        try:
            return fn(j)
        except Exception as e:  # noqa: BLE001
            return e
    with ThreadPoolExecutor(workers) as ex:
        return list(ex.map(wrap, jobs))

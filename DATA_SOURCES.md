# Data sources

Every dataset used by this project, with the exact URL, the date it was accessed and its licence.
Access date is the date the pipeline or the author retrieved it. Nothing in this repository is
simulated; if a source cannot be reached the pipeline stops and says so.

## 1. Flare site list: EOG VIIRS Nightfire MYC25Q4 (upstream gas flaring, 2012 to 2025)

| Field | Value |
|---|---|
| Publisher | Earth Observation Group, Payne Institute for Public Policy, Colorado School of Mines |
| Record | https://zenodo.org/records/23091822 (DOI 10.5281/zenodo.23091822), version 1.0 |
| File used | `annual_flare_site_records.csv` via `https://zenodo.org/api/records/23091822/files/annual_flare_site_records.csv/content` |
| SHA-256 | `a462555fcb03ecfa37bb1e04ed28127121bcdaaefa3c8a04a790f291eb2001cb` (matches the record's `CHECKSUMS.sha256`; the script refuses to run on a mismatch) |
| Also read | `CHECKSUMS.sha256`, `README.md`, `data_dictionary.csv`, `country_codes.csv` from the same record |
| Accessed | 2026-12-08 |
| Licence | **CC BY-NC 4.0** (https://creativecommons.org/licenses/by-nc/4.0/): attribution required, **non-commercial use only**. Commercial use needs permission from the EOG (eog@mines.edu). |
| Used for | Flare site coordinates (rounded to 4 decimals by the publisher), site ids, and the annual persistence fields used to choose sites (`regime`, `months_detected`, `bcm`). Derived files `data/sites.csv` and `data/control_sites.csv` contain a subset of these fields and carry the same licence. |

Citation requested by the publisher: Zhizhin, M.; Ghosh, T.; Gleason, G.; Elvidge, C.D.; Bazilian, M.
VIIRS Nightfire Upstream Gas-Flaring Volumes, 2012–2025: Annual Site, Country and Global Records and
Monthly Series (MYC25Q4), Version 1.0 [Data set]. Zenodo, 2026. https://doi.org/10.5281/zenodo.23091822

Notes: the catalogue has no onshore/offshore field and no operator field. Onshore status is established
by this project from Sentinel-2 (see `scripts/select_sites.py`). No operator or company names are used.

Other site lists considered and not used: the NOSDRA Gas Flare Tracker (gasflaretracker.ng), because
a data licence could not be confirmed from public pages; the EOG subscriber VNF portal, which needs
an account.

## 2. Night-time heat detections: NASA FIRMS VIIRS 375 m active fire

| Field | Value |
|---|---|
| Service | NASA LANCE FIRMS Area API: `https://firms.modaps.eosdis.nasa.gov/api/area/csv/[MAP_KEY]/[SOURCE]/[west,south,east,north]/[1-5 days]/[YYYY-MM-DD]` |
| Documentation | https://firms.modaps.eosdis.nasa.gov/api/area/ and https://firms.modaps.eosdis.nasa.gov/api/data_availability/ |
| Sources queried | `VIIRS_SNPP_SP`, `VIIRS_NOAA20_SP`, `VIIRS_NOAA21_SP` (standard processing), falling back to the `_NRT` product only for dates SP does not yet cover. Which product served each date is recorded in `data/processed/viirs_summary.json`. |
| Access | Free `MAP_KEY` (requested by the user, read from a gitignored `.env` file or the `FIRMS_MAP_KEY` environment variable, never committed). Limit: 5000 transactions per 10 minutes. |
| Accessed | 2026-12-08 (2023-01-01 to 2025-12-31, bounding box 4.0 to 6.8 N, 4.8 to 8.6 E). Products served: `VIIRS_SNPP_SP`, `VIIRS_NOAA20_SP`, `VIIRS_NOAA21_SP`; no NRT product was needed. NOAA-21 SP has no data before about March 2023, and SNPP SP returned an empty file for 2024-05-30 to 06-03. Raw responses are cached in `data/raw/firms/` (gitignored, about 33 MB). |
| Licence | NASA EOSDIS open data policy: the FIRMS product pages state the data are openly shared without restriction, with acknowledgement. See the product page https://www.earthdata.nasa.gov/data/instruments/viirs/near-real-time-data/viirs-i-band-375-m-active-fire-data and the EOSDIS Data Use and Citation Guidance linked from it. (That page could not be fetched from the build environment; re-check the wording before relying on it.) |
| Used for | Night-time (`daynight == N`) detections within a configurable radius of each site, counted as distinct detection nights per month. |

Algorithm reference for the product (title, first author, year and journal confirmed by a literature search; volume, pages and DOI not checked, so they are not given): Schroeder, W. et al. (2014), The new VIIRS 375 m active fire detection data product: algorithm description and initial assessment, *Remote Sensing of Environment*.

## 3. Daytime imagery: Sentinel-2 L2A via Microsoft Planetary Computer

| Field | Value |
|---|---|
| Catalogue (STAC API) | https://planetarycomputer.microsoft.com/api/stac/v1, collection `sentinel-2-l2a` |
| Collection page | https://planetarycomputer.microsoft.com/api/stac/v1/collections/sentinel-2-l2a |
| Assets read | `SCL`, `B11`, `B12` cloud-optimised GeoTIFFs, windowed reads, signed with anonymous short-lived SAS tokens issued by `https://planetarycomputer.microsoft.com/api/sas/v1/token/` (no account, no key) |
| Accessed | 2026-12-08 |
| Licence | Copernicus Sentinel data terms (the STAC collection's `license` link: https://scihub.copernicus.eu/twiki/pub/SciHubWebPortal/TermsConditions/Sentinel_Data_Terms_and_Conditions.pdf). The collection's `license` field reads `proprietary`; the terms grant free, open access. Planetary Computer terms of use apply to the API. |
| Used for | Surface reflectance in B11 (1.6 µm) and B12 (2.2 µm), the SCL scene classification (cloud, shadow, water, no data), and scene identifiers. Each result row links to its STAC item. |

Contains modified Copernicus Sentinel data (2025).

## 4. Python dependencies

Open-source packages listed in `requirements.txt`, each under its own licence.

## Satellite basemap (display only)
- Sentinel-2 cloudless 2024 by EOX IT Services GmbH, WMTS `https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless-2024_3857/default/g/{z}/{y}/{x}.jpg`, info at https://s2maps.eu.
- Licence: free for non-commercial use with attribution ("Contains modified Copernicus Sentinel data 2024"), per EOX release notes for the 2022 to 2024 layers. Checked from search results, not from the licence page itself. Not used in any result.
- Accessed: not fetched in the build sandbox (host not allowed there).

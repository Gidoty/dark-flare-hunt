# Dark Flare Hunt (prototype)

An open Python pipeline and static web map that checks known onshore Niger Delta gas flare sites against free public satellite data. Each site and date gets one label, and every label is a **candidate for expert review**. None is a finding about any company, and no operator names appear anywhere in this repository.

| Class | Meaning |
|---|---|
| `BURNING` | Flare heat detected |
| `DARK_CANDIDATE` | Known site, heat absent where it was previously persistent |
| `PLUME_CANDIDATE` | Possible methane plume, needs expert review |
| `NOT_ASSESSABLE` | Cloud, water or low surface reflectance prevents a reliable check |

A fifth value, `NO_FLAG`, is neutral: the scene was assessable and nothing needed flagging. It is not one of the four review classes. Forcing that case into one of them would be misleading.

**Live map:** see "How to run" below for enabling GitHub Pages (`docs/` folder).

## Status: read this first

| Stage | State |
|---|---|
| Site list (17 onshore sites, EOG catalogue) | Done |
| Sentinel-2 hot spot, detectability, methane screen | Done, run on real 2025 scenes |
| **NASA FIRMS VIIRS night heat and the dark-candidate test** | **Code and tests done, NOT yet run on real data.** It needs a free FIRMS key that was not available to the build session. |
| VIIRS vs Sentinel-2 validation | Not run, for the same reason |

Until the VIIRS stage runs, no site can be labelled `DARK_CANDIDATE`, and the map says so in a banner. Nothing is simulated or filled in. To finish: put your key in `.env` and run `python -m dfh.viirs && python -m dfh.build && python -m dfh.validate`.

## Problem

Gas flares in the Niger Delta burn associated gas. A flare that goes dark could mean the gas is now captured or the well is shut in, which is good, or it could mean the flare is venting unburned methane, which is worse than burning it. Public satellite data can raise candidates for a human reviewer: night-time heat (VIIRS), daytime shortwave infrared (Sentinel-2), and a methane screen. The hard part is honesty about what the data cannot see, so every site-date carries its own detectability check.

## Method

**Sites.** The EOG VIIRS Nightfire MYC25Q4 catalogue (Zenodo, CC BY-NC 4.0, checksum verified) lists 473 Nigerian flare sites. It has no onshore field, so `scripts/select_sites.py` tests each candidate against the Sentinel-2 scene classification (a site is onshore if SCL shows land at the site and under half water in a 0.8 km window across its six clearest scenes). Two fixed rules pick the sites, nothing is hand-picked:
- **active** (12 sites): the top onshore sites by 2025 flared volume that the catalogue rates persistent in 2025.
- **gap** (5 sites): persistent in at least 2 of 2021 to 2023 but detected in 4 or fewer months of 2025. These exist to test the dark-candidate logic.

Year used: **2025** (Sentinel-2 coverage is complete; the FIRMS 2025 coverage check runs inside `python -m dfh.viirs` and stops if any month is empty).

**A. Night heat (VIIRS, NASA FIRMS 375 m).** Night detections within 750 m of a site are counted as distinct detection nights per month, pooling SNPP, NOAA-20 and NOAA-21. A month is *active* with 2 or more nights. A site is *persistent* when 5 of the previous 6 months were active. A **sustained gap** is 3 or more consecutive inactive months after a persistent window. To stop cloud being mistaken for a shutdown, a month only counts toward a gap if at least half of the region's known persistent flares (the control set) were seen that month. All thresholds are in `config.toml`.

**B. Daytime check (Sentinel-2 L2A, Planetary Computer STAC).** For every site and every scene (B11, B12, SCL at 20 m, 3 km window):
- *Detectability.* NOT_ASSESSABLE if cloud, shadow or cirrus exceeds 20% of the 1.4 km disc, water exceeds 50%, the 200 m site area is obscured, or mean B12 surface reflectance is below 0.05. Cloud is judged from the local SCL band, not the tile-level percentage, which is 88% to 100% for most scenes here.
- *Hot spot.* The brightest B12 pixel within 200 m must have a robust z-score of at least 5 against the 500 to 1400 m background, exceed it by at least 0.03 reflectance, and either have B12/B11 of at least 1 (flame emits more at 2.2 µm than surfaces reflect) or be saturated (B12 at least 1.0).
- *Methane screen.* A simplified screen in the spirit of the multi-band multi-pass approach of Varon et al. (2021): it uses B11 and B12 and a non-plume reference scene of the same site, same orbit. It is **not a reproduction** of the published retrieval, gives no emission rate, and is not validated. Details are in `dfh/s2core.py`.

**C. Labels.** `dfh/classify.py` combines them. Order: S2 hot spot gives BURNING; a screen-positive assessable scene without hot spot gives PLUME_CANDIDATE; VIIRS heat in the month gives BURNING; a VIIRS sustained gap gives DARK_CANDIDATE (basis noted as with or without a clear S2 scene); an unassessable scene gives NOT_ASSESSABLE.

**Changes made after looking at data (disclosed).** (1) Reflectance offset and duplicate-tile bugs were found on the first test site and fixed. (2) Strong flames saturate B11 and B12, pushing B12/B11 to about 1, so a saturation branch was added to the hot-spot test. (3) The first methane-screen pass produced 13 flags, all with implausible 33% to 120% B12 drops, so a physical ceiling (25%) and a sensitivity check were added. No threshold was tuned to improve a validation number; validation has not been run.

## Results (2025, Sentinel-2 part, real data)

| Site | Group | Lat, Lon | S2 scenes | Assessable | Hot-spot scenes | Plume candidates |
|---|---|---|---|---|---|---|
| s_3683 | active | 4.663, 7.074 | 200 | 2 | 2 | 0 |
| s_3874 | active | 4.814, 5.962 | 100 | 2 | 2 | 0 |
| s_3909 | active | 5.505, 6.832 | 100 | 1 | 1 | 0 |
| s_3914 | active | 5.660, 6.517 | 100 | 3 | 3 | 0 |
| s_3939 | active | 5.952, 5.051 | 99 | 4 | 3 | 0 |
| s_3941 | active | 5.525, 5.468 | 99 | 1 | 1 | 0 |
| s_3943a | active | 4.553, 7.045 | 200 | 1 | 0 | 0 |
| s_3971 | active | 5.387, 6.657 | 100 | 3 | 3 | 0 |
| s_3978 | active | 6.063, 5.587 | 99 | 8 | 8 | 0 |
| s_3986 | active | 5.615, 5.202 | 99 | 6 | 6 | 0 |
| s_3991 | active | 4.517, 7.758 | 100 | 2 | 2 | 0 |
| s_4041a | active | 5.522, 6.674 | 100 | 0 | 0 | 0 |
| s_3777 | gap | 5.414, 5.364 | 100 | 6 | 0 | 0 |
| s_3781 | gap | 4.606, 8.016 | 100 | 0 | 0 | 0 |
| s_3807 | gap | 5.144, 6.920 | 100 | 8 | 1 | 0 |
| s_3865 | gap | 4.852, 5.692 | 100 | 6 | 1 | 1 |
| s_4036a | gap | 5.003, 7.169 | 201 | 13 | 0 | 4 |

- **1,997 site-scenes, 66 assessable (3.3%).** 1,916 were cloud, 15 had the site obscured. This is expected for the Niger Delta and is reported as it is.
- **Hot spots:** 33 of the 66 assessable scenes. Active group 31 of 33 (94%, 95% interval 80% to 98%); gap group 2 of 33 (6%, interval 2% to 20%). These groups come from EOG's annual catalogue, not from FIRMS, so this is an interim consistency check and **not** the VIIRS validation you asked for. It shows the hot-spot test separates flaring sites from bare gravel pads. The two gap-group hot scenes (`s_3807` on 2025-03-07, `s_3865` on 2025-02-25) show flame-like pixels at sites the catalogue rates quiet. They are leads for review, not conclusions.
- **Methane screen:** ran on 25 scenes, was too noisy to say anything on 11 more, and could not run on 41 for lack of two clean references. It flagged **5 PLUME_CANDIDATE scenes at two sites** (4 at `s_4036a`, 1 at `s_3865`). The `s_4036a` flags are against the same few reference scenes and repeat across the year, which is what a surface feature in the reference would also produce. Treat all five as unvalidated and as most likely artifacts until an expert looks at them. No scene images have been reviewed by a person.
- **VIIRS timeline, dark candidates, VIIRS vs Sentinel-2 agreement:** pending, see Status.

## Limitations

- **Cloud.** 97% of scenes are unusable. Most site-dates are NOT_ASSESSABLE, and a single clear scene is weak evidence.
- **Swamp and wet surfaces.** Water, mangrove and dark wet ground reflect little SWIR light. The onshore test is coarse and a few sites sit near creeks.
- **Sentinel-2 sees only large plumes.** The cited work reports detection down to about 3 t/h over favourable surfaces. Absence of a plume says nothing about smaller releases.
- **A dark site may be legitimately shut in,** under maintenance, or decommissioned. A gap is a reason to look, not a conclusion. VIIRS 375 m also misses small flares, so a flare can look dark simply because it is small.
- **VIIRS gaps can be cloud.** The regional control check reduces this but does not remove it.
- **Thresholds are heuristic defaults** with no ground truth. Sites are a satellite-derived catalogue with coordinates rounded to 4 decimals, not an asset register.
- **Small sample.** 17 sites, one year.

## How to run

```bash
pip install -r requirements.txt
cp .env.example .env            # add your free FIRMS_MAP_KEY (https://firms.modaps.eosdis.nasa.gov/api/map_key/)
python scripts/select_sites.py  # site list (already committed in data/sites.csv)
python -m dfh.viirs             # FIRMS night heat, persistence, gaps
python -m dfh.s2run             # Sentinel-2 scenes (about 12 min)
python -m dfh.build             # data/processed/sites_results.json and .csv, copied to docs/data/
python -m dfh.validate          # VIIRS vs Sentinel-2 agreement
python -m pytest                # tests: matching, persistence, classification, detectability
python -m http.server -d docs   # preview the map
```

**GitHub Pages:** Settings, Pages, Source "Deploy from a branch", choose the branch that holds `docs/` and the `/docs` folder.

## How funding scales coverage

This run took about 12 minutes for 17 sites on one machine. Extrapolating, all 473 Nigerian catalogue sites for 2019 to 2026 is roughly 22 hours of compute on the same setup, so the limits are people and validation, not compute. Funding would buy, in order:
1. **All Nigeria, 2019 to 2026:** full monthly VIIRS timelines and every Sentinel-2 scene, with a proper onshore/offshore layer.
2. **Validation:** expert review of plume candidates and a comparison against reported flaring volumes, which replaces today's unvalidated thresholds.
3. **Gulf of Guinea,** then **Africa:** the same pipeline on more catalogue sites, with added sensors for cloud-limited areas.

## Sources and citations

Full list with URLs, access dates and licences: [`DATA_SOURCES.md`](DATA_SOURCES.md).
- Varon, D. J., et al. (2021). High-frequency monitoring of anomalous methane point sources with multispectral Sentinel-2 satellite observations. *Atmospheric Measurement Techniques*, 14, 2771. https://doi.org/10.5194/amt-14-2771-2021
- Zhizhin, M., Ghosh, T., Gleason, G., Elvidge, C.D., Bazilian, M. (2026). VIIRS Nightfire Upstream Gas-Flaring Volumes, 2012 to 2025 (MYC25Q4), v1.0. Zenodo. https://doi.org/10.5281/zenodo.23091822 (CC BY-NC 4.0)
- Schroeder, W., et al. (2014). The new VIIRS 375 m active fire detection data product. *Remote Sensing of Environment*.

## Licence

Code: MIT (`LICENSE`). The site list derived from the EOG catalogue (`data/sites.csv`, `data/control_sites.csv`, and result files carrying its site ids and coordinates) is **CC BY-NC 4.0: non-commercial use only**, with attribution. Leaflet in `docs/vendor/` is BSD-2-Clause.

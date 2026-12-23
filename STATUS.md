# Status

Last updated: 2026-12-08. All numbers come from files in `data/processed/` (built by `python -m dfh.build`).

## Stages

| # | Stage | State |
|---|---|---|
| 1 | Site list (17 onshore sites, EOG MYC25Q4) | Done |
| 2 | VIIRS persistence (NASA FIRMS, 2023 to 2025, 3 satellites) | Done, real data |
| 3 | Sentinel-2 hot spot | Done, real 2025 scenes (1,997 site-scenes) |
| 4 | Detectability | Done |
| 5 | Methane screen | Done (unvalidated) |
| 6 | Results files (`sites_results.json`, `.csv`) | Done, VIIRS included |
| 7 | Web map (`docs/`) | Done, "partial build" banner removed because VIIRS ran |
| 8 | VIIRS vs Sentinel-2 validation | Done: hit rate 28/31 (90.3%), hot spot without VIIRS heat 5/35 (14.3%), agreement 58/66 (87.9%) |
| 9 | GitHub Pages from `docs/` on `main` | **Pending: GitHub API call refused from the build container, enable by hand** |

Pending: nothing else in the pipeline. Open items are under Known issues.

## Real result counts per class

| Class | Sites (17) | Site-scenes (1,997) | Site-months 2025 (204) |
|---|---|---|---|
| BURNING | 12 | 1,398 (33 S2 hot spots, 1,365 from VIIRS heat in the month) | 144 |
| DARK_CANDIDATE | 1 (`s_3807`) | 81 (6 with a clear S2 scene, 75 VIIRS gap only) | 10 |
| PLUME_CANDIDATE | 2 (`s_4036a`, `s_3865`) | 5 | 0 |
| NOT_ASSESSABLE | 0 | 493 (490 cloud, 3 site obscured) | 10 |
| NO_FLAG (neutral) | 2 (`s_3777`, `s_3781`) | 20 | 40 |

Only 66 of 1,997 scenes (3.3%) were assessable.

## Known issues

- **Conflicting evidence at the one dark candidate.** `s_3807` has a VIIRS gap since Nov 2024 but a Sentinel-2 flame-like hot spot on 2025-03-07. Needs expert review.
- **Four of five catalogue "gap" sites cannot be tested.** FIRMS 375 m saw at most 2 detection nights per site over 2023 to 2025, so no persistence baseline exists (`s_3865`, `s_3777`, `s_3781`, `s_4036a`).
- **Rule changes after the first real run.** The persistence logic was corrected twice after the first VIIRS run found no dark candidate (see README, "Changes made after looking at data"). The single DARK_CANDIDATE exists because of that fix.
- **Methane screen is unvalidated.** All 5 PLUME_CANDIDATE scenes are probably surface artifacts; the 4 at `s_4036a` repeat against the same references.
- **Data gaps:** SNPP empty file 2024-05-30 to 06-03; NOAA-21 starts 2023; 11 regionally unusable months in 2023 to 2025 (2025: July, September).
- **Small sample:** 17 sites, one year. Thresholds are heuristic defaults.
- **Licence:** site list is CC BY-NC 4.0 (non-commercial).
- **FIRMS quota:** 5000 transactions per 10 minutes; the fetcher waits and resumes from its cache.

## Next step

1. Enable GitHub Pages: Settings, Pages, Source "Deploy from a branch", branch `main`, folder `/docs`.
2. Have a person look at the `s_3807` scenes (links in the map panel) and the 5 plume candidates.
3. Scale up per the README funding section.

## Web interface (update)
- Header with a hamburger menu at the top right and a site search box.
- Menu pages (hash routes, shareable): Sites table (sortable, filterable, CSV download), Results and validation, How it works, Data and downloads, About and limitations.
- Map options in the menu: basemap (OpenStreetMap, OpenTopoMap, plain), class filters, group filter, "conflicting evidence only", marker size by 2025 VIIRS nights.
- Every number on these pages is computed in the browser from `docs/data/*.json`/`.csv`, which `dfh.build` and `dfh.validate` copy there.
- Not included: a satellite basemap, because its terms were not checked for this use.

# Dark Flare Hunt (prototype)

An open Python pipeline and static web map that checks known onshore Niger Delta gas flare sites against free public satellite data, and labels each site as a **candidate for review**:

| Class | Meaning |
|---|---|
| `BURNING` | Flare heat detected |
| `DARK_CANDIDATE` | Known site, heat absent where it was previously persistent |
| `PLUME_CANDIDATE` | Possible methane plume, needs expert review |
| `NOT_ASSESSABLE` | Cloud, water or low surface reflectance prevents a reliable check |

Every label is a candidate for expert review. None is a finding about any company, and no operator names are attached.

> **Status: work in progress.** This README is a draft. Method, results and limitations are filled in as each stage lands.

## Planned stages

1. Repo skeleton, licence (done)
2. Open flare-site list and `DATA_SOURCES.md` (done: 17 onshore sites, see `data/sites.csv`)
3. VIIRS night-time heat persistence
4. Sentinel-2 hot spot, detectability and methane screen
5. Results files and web map
6. Final README with measured results and limitations

## Licence

Code: MIT (see `LICENSE`). Input datasets keep their own licences, listed in `DATA_SOURCES.md`.

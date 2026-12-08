# Status

Last updated: 2026-12-08. Maintained by hand at every push. All numbers come from files in `data/processed/`.

## Blocker (stage stopped, nothing faked)

**Stage 2, VIIRS persistence, did not run.** `python -m dfh.viirs` stopped with:

> STOP (FIRMS): FIRMS_MAP_KEY not found.

The key was not available to the build session. It runs in a cloud container, so it cannot read a key pasted into a local terminal, and the environment variable set in the environment settings only reaches *new* sessions. No VIIRS file exists and no VIIRS value has been substituted. A `.env` placeholder with an empty `FIRMS_MAP_KEY=` exists locally and is gitignored (verified with `git check-ignore`; not tracked, not staged).

## Stages

| # | Stage | State |
|---|---|---|
| 1 | Site list (17 onshore sites, EOG MYC25Q4) | Done, reproduced 2026-12-08, same 17 sites |
| 2 | VIIRS persistence (FIRMS) | **BLOCKED: no key** |
| 3 | Sentinel-2 hot spot | Done earlier on real 2025 scenes (1,997 site-scenes) |
| 4 | Detectability | Done earlier |
| 5 | Methane screen | Done earlier (unvalidated, see issues) |
| 6 | Results files | Partial build only (`--s2-only`), VIIRS fields empty |
| 7 | Web map | Built, shows a "partial build" banner |
| 8 | VIIRS vs Sentinel-2 validation | Pending on stage 2 |
| 9 | GitHub Pages from `docs/` on `main` | See Pages section |

## Real result counts per class (Sentinel-2 only, VIIRS not run)

| Class | Sites (highest-priority class per site) | Site-scenes |
|---|---|---|
| BURNING | 11 | 33 |
| DARK_CANDIDATE | 0 (cannot be assigned without VIIRS) | 0 |
| PLUME_CANDIDATE | 2 | 5 |
| NOT_ASSESSABLE | 2 | 1,931 |
| NO_FLAG (neutral) | 2 | 28 |
| **Total** | **17** | **1,997** |

BURNING here means a Sentinel-2 SWIR hot spot only. Of 1,997 scenes, 66 (3.3%) were assessable. These counts will change when VIIRS data is added.

## Known issues

- DARK_CANDIDATE needs VIIRS. Until stage 2 runs there are zero, and that zero means "not computed", not "none found".
- The 5 PLUME_CANDIDATE scenes (4 at `s_4036a`, 1 at `s_3865`) are unvalidated. The `s_4036a` flags repeat against the same reference scenes, so a surface feature in the references is a likely cause.
- All thresholds are heuristic defaults (`config.toml`) with no ground truth.
- Site list licence is CC BY-NC 4.0 (non-commercial).
- GitHub Pages could not be enabled through the API from the build container (the proxy refused the call).

## Next step

1. Get the key into a session: add `FIRMS_MAP_KEY` as an environment variable in the `dark-flare-hunt` environment settings, then start a **new** session, or run locally with `FIRMS_MAP_KEY` in a local `.env`.
2. Run `python -m dfh.viirs && python -m dfh.build && python -m dfh.validate`, run the tests, update this file and the README results, and push.

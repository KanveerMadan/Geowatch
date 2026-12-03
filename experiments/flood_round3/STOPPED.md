# Round 3 stopped (2026-12-03, owner's order)

**Why:** replaced by the flood finish contract. Round 3 is finished as a test: do not resume it and do not score it. No score was ever computed (`results/test_r3.json` does not exist).

## What was done
| item | state |
|---|---|
| reserve sealed (metadata only) | commit 1aae79a, tag `r3-reserve-seal` |
| freeze | commit 5949ef2, tag `r3-freeze`; frozen file hashes rechecked 2026-12-03 18:26, all match |
| reserve units built (labels + features) | 41 of 42: 35 usable (33 waterlogging, 2 river), 6 with fewer than 50 flooded cells, 1 failed once (`r3pl_nigeria_2022_036_061`, no baseline images) and was not retried |
| NYC box tables | 63 |
| FloodNet storm x box flood simulations | 85 of 673 pairs (two SFINCS runs per pair); the owner's note says 84 of 672, one more finished before the stop. List and SHA256: `results/stopped/sfincs_done.csv` |
| cloud VM route (R43) | 1,182 run inputs packaged; no VM was created, nothing ran, the bit-for-bit check never happened |

## Frozen models (`results/frozen_r3.json`, λ = 1.0 for both; trained on 235 DEV units)
- waterlogging `anc_elev_lgbm_wl@fluvial`: sha256 `4e3f87381f725e4ac0b4d2a1067d81e72c97984693c478f87cd3a0a0b60e29a5`
- rain `anc_elev_lgbm_fine@fluvial`: sha256 `f3811c35daae5d401eb412f64cd486519a8661dec11c6434aa140ea26473a5a5`

Both rehashed on disk on 2026-12-03; they match.

## What has and has not been seen (matters if any of this reserve is reused)
- **Built by machine, so opened:** the labels of 41 units. Their flooded and dry cell counts were logged and some were read. No model output was compared with any of them.
- **Not read:** every FloodNet reserve record. The only FloodNet event file on disk is Ida 2021 (DEV period). One reserve-period record (2026-11-09) was seen in November and its window excluded.
- **Known defects:** DECISIONS R42 (wrong `near_dev_unit_20km` flag, canal feature cannot tell "none" from "failed lookup"). Flash was not testable; river, coastal and compound could not pass.
- **DEV results** (not validation): `results/dev_cv_r3.json`, STATUS.md.

## Where the caches are (not in git)
Root `~/.cache/geowatch/flood_round3/`, 19 GB in total.

| folder | size | holds |
|---|---|---|
| big/frozen_r3/ | 1.1 MB | the two frozen models |
| big/tables/ | 2.5 GB | feature tables, DEV and reserve, and NYC boxes |
| big/cvlean/ | 10 GB | DEV comparison checkpoints (can be rebuilt) |
| big/tables_l/ | 2.0 GB | intermediate feature tables |
| big/inputs/, big/baseline/ | 588 MB, 262 MB | raw feature inputs, baseline rasters |
| big/refs/ | 5.0 MB | labels, including the 41 reserve units |
| big/r311_refs/ | 3.0 MB | 311 labels; FloodNet storm windows (no label) |
| big/extras/, big/ev/, big/ev_wl/, big/ev_mrms/ | 392, 17, 13, 1.8 MB | rain, river, waterlogging, radar-rain features |
| sfincs_drain/ | 67 MB | finished flood simulations, rain inputs |
| cloud/ | 105 MB | VM inputs; `sfincs_package.tgz` sha256 `44cba65794a946e0aed52735b1fa825d066bd23f897d6cea914316b07c8d85bb` |
| floodnet/ | 368 KB | sensor metadata, NYC rain, Ida 2021 |
| gfm/, coherence/, geoglows/ | 234, 874, 584 MB | GFM check, coherence check, river discharge |
| r311/, stormevents/, dem3dep10/, tilecache/ | 297, 161, 125, 325 MB | 311 raw reports (never commit), Storm Events, lidar, tile caches |

Progress log (merged): `results/stopped/heldout_r3_log_merged.json`. Cloud input hashes: `results/stopped/cloud_manifest.json`.

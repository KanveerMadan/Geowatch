# flood_round3: status

Branch `exp/flood-round3` (from `07e9920`, round 2's result), worktree gw-floodproto. Read this first on any restart, and never redo a phase marked done. Judgement calls are in DECISIONS.md (R18 onwards). The diagnosis is in DIAGNOSIS.md.

## STOPPED 2026-12-03 by the owner: see STOPPED.md. Never scored; do not resume. Everything below is history.

<!-- NOW-R3:BEGIN -->
## Where things stand (2026-11-28), in plain words
- **The reserve is sealed.** Commit `1aae79a`, tag `r3-reserve-seal`. It was chosen from metadata only, from sources that need no login (you decided: no EMS login):
  - **waterlogging:** 40 units, 8 km squares in flat plains (Sindh, Punjab, Bangladesh, South Sudan, Nigeria), 2022–2025, labelled by our own Sentinel-1 rule;
  - **rain:** 12 storms in New York City, labelled by FloodNet street sensors (the 12 rainiest that pass the rules; more would take ~270 h of flood simulation);
  - **river:** 2 public EMS areas, for information only.
- **What each type can still achieve:**
  - **Waterlogging and rain** are real tests. Their methods were picked on DEV (waterlogging: the ponding/soil/canal learner; rain: the 311-history/lidar/drainage learner).
  - **Flash:** not testable in round 3. Without the EMS login, no reserve flood with an accepted label exists (the two public EMS flash areas fail the size and distance rules, and radar labels are not accepted for flash). Its good DEV result (0.72) stays DEV-only.
  - **River, coastal, compound:** cannot pass. On DEV no method beat elevation, and a baseline can never pass (R35).
- **GFM:** checked against EMS maps on DEV. It agrees with them for river only; for rain, flash and coastal it misses the floods (κ 0). So GFM labels nothing in this round.
- **Pre-registration:** `PREREGISTRATION_R3.md`, written after the seal and before any reserve label.
- **Running now (unattended chain):**
  1. freeze (final models, hashes, tag `r3-freeze`);
  2. labels and features for the 40 + 2 units and the 12 storms × NYC boxes (likely 1–2 days, mostly flood simulations);
  3. score once;
  4. results written here, then commit and push.
- Log: `~/.cache/geowatch/flood_round3/run_chain_r3test.log`. The result appears below in "Held-out test" when the chain finishes.
- **Correction (2026-12-03, DECISIONS R42; nothing scored yet):**
  - The run was far slower than planned because I ran three flood simulations at once. It now runs one at a time, with the promised retries.
  - The sealed "near a DEV place" flag is wrong (false for every unit). 6 of the 40 waterlogging squares are within 20 km of a square the model trained on. Ignore the "Away from DEV places" line when the result appears; the verdict itself is unaffected.
<!-- NOW-R3:END -->

<!-- PINNED (not auto-updated) -->
## Pinned results
- **Flash, MRMS candidate (`anc_elev_lgbm_mrms`), DEV only, 2026-11-27 12:14 (local).**
  - 57 units, 56 clusters.
  - Mean within-unit AUC 0.7195 (≈ 0.720).
  - Gain over the stronger baseline (elevation) +0.0711, 95 % cluster × 990 m block bootstrap CI [0.0505, 0.0911].
  - Source: `cv_lean.py` at code commit e9306c3, log `~/.cache/geowatch/flood_round3/cv_lean.log`, lines 613–614. The run is chain R34's checkpointed lean rerun of the R33 comparison.
  - The candidate is not a baseline, so R35 does not change this row.
  - It is not yet in `results/dev_cv_r3.json`, which the chain rewrites when the run finishes.
  - This is a DEV result: it validates nothing on its own, and the auto-generated DEV table below still shows the pre-MRMS selection until that file is rewritten.
- **Update 2026-11-27 17:46:** both results are now in `results/dev_cv_r3.json`, rescored under R35 (DECISIONS R36).
  - **Flash** keeps the MRMS learner (as above).
  - **Waterlogging** now picks the ponding / soil-moisture / canal learner (`anc_elev_lgbm_wl`): mean AUC 0.741, gain +0.028 over elevation, CI [0.005, 0.052]. That clears the bar on DEV, narrowly.
  - The reserve test decides both.

<!-- R33:BEGIN -->
## Latest (2026-11-26), in plain words
- **Rain:** the 311 labels themselves cannot show 0.70.
  - Even an "oracle" that knows half of a storm's own flood reports predicts the other half at only about 0.60 (Chicago 0.59, San Francisco 0.59, NYC 0.67).
  - Our rain model already reaches 0.60, so we stop tuning it.
  - A better label is needed: same-day aerial photos, or FloodNet street sensors (2022+). Decision needed (DIAGNOSIS §l).
- **Flash:** NOAA MRMS radar rain (1 km, hourly) replaces coarse satellite rain as event features: event total, wettest hour, and rain upstream of each cell. Computing now; then the DEV comparison reruns.
- **Waterlogging:** new features are being computed now:
  - how often each spot held water in the same season in past years (JRC, Sentinel-1);
  - soil wetness the week before;
  - distance to canals and drains (local OSM files).
- **Coastal / compound:** Codex's hurricane high-water-mark cells are used only as a check. They have no dry cells, and they were chosen where water stood above the ground, which flatters elevation. Codex's aerial wet/dry labels are still to come.
- **Tools:** local OSM extracts are now used instead of the public Overpass servers, and every Earth Engine call shares Codex's lock, so the two never overlap.
- **Reserve:** still sealed and unopened. It waits for the GFM / EMS accounts.
<!-- R33:END -->

## Waiting on the owner: accounts (being created 2026-11-23; nothing waits on them)
Open substitutes are in use. This is what each account will add when it exists:

| account | open substitute in use now | what the account adds |
|---|---|---|
| **Copernicus EMS** | MMFlood footprints plus our own Sentinel-1 labels (river); 2022+ public EMS list (11 AOIs) | image times and reported extents for 2015–2021 activations: checkable R19 timing for MMFlood's 95 activations and more analyst-made (optical/VHR) labels for river, flash, rain and compound |
| **GFM** (`~/.config/geowatch/gfm.json`, `{"email","password"}`, chmod 600) | our v3 Sentinel-1 label (κ 0.82 vs radar EMS for waterlogging) | an independent ensemble Sentinel-1 flood extent to cross-check waterlogging plains and river units; GFM rain/urban events for the coherence route |
| **GES DISC** (Earthdata app authorisation) | IMERG V07 through Earth Engine | direct IMERG files (only needed if Earth Engine throttles) |
| **EWDS terms (GloFAS)** | GEOGloWS v2 discharge | a second discharge source for river and compound driver checks and event features |

- **311 data:** approved for validation (2026-11-22). Each city's portal is cited in LICENCES.md, and raw reports never enter the repo.

## Credentials (checked 2026-11-22; the files are never printed, logged or committed)
| service | state |
|---|---|
| CDS (`~/.cdsapirc`, cdsapi 0.7.7) | works: ERA5 and ERA5-Land both downloaded |
| EWDS (GloFAS) | key works; CEMS terms not accepted (403) |
| Earthdata → ASF HyP3 | works, 8000 credits |
| Earthdata → GES DISC | app not authorised; IMERG comes from Earth Engine instead |

## Phases
| # | phase | state | notes |
|---|---|---|---|
| 0a | PR #1: elevation instead of the learned model | done | `39d31e4`; output `flood_ranking`, `experimental`; PR updated |
| 0b | Ida compound SFINCS rerun | running (2 of 4 members done) | `~/.cache/geowatch/flood_round3/ida_queue.log`; ~65 min per member, Docker capped at 3 GB, peak use ~300 MB |
| 0c | city-rain SFINCS | moved to Phase 4 | never built in round 2 |
| 0d | round-2 appendix | done | APPENDIX_ROUND2.md |
| 1 | diagnosis | **done** | DIAGNOSIS.md: all 9 suspected causes plus 3 new ones measured |
| 2 | label rules v3 | rules done; burned units relabelled; **rain: 311 street-flooding labels designed** | labels_r3.py; R19; R21; RAIN_311_DESIGN.md (NYC: 103 DEV / 30 reserve events before driver checks) |
| 3 | seal the round-3 reserve | criteria drafted (draft pushed); sources being added | RESERVE_CRITERIA_R3.md §8 (MMFlood via Sentinel-1, no EMS account needed); 311 for rain; R24–R25 8 km units |
| 4 | features the terrain cannot know | started | model_r3.py (anchored learner). 8 km DEV tables building (`build_r3.py`, 77 units, 2 workers, ~16 h) |
| 5–8 | pre-register, freeze, score, evidence, product | todo | |

## What the diagnosis found, in plain words
- **The learned models were elevation in disguise.** Their scores rank cells like elevation (correlation 0.79–0.87), because no input says how much water this event brought or where it went.
- **Even a perfect re-weighting of the terrain layers cannot win by much.** An oracle that knows the answer gains only +0.02 (river), +0.01 (coastal) and +0.03 (compound) over elevation. A test of practical size needs about +0.04–0.05.
- **The rain test measured noise.** Rain labels came 3+ days after the rain in 77 % of events, and none within a day. Our Sentinel-1 rain labels flag high ground as often as low ground, and they agree with independent optical maps only at chance level (κ 0.02).
- **Radar labels cannot see floods among buildings.** Built-up cells are flagged at 2–13 % of the open-ground rate. They are now "unobserved", not "dry".
- **Our Sentinel-1 labels had fixable bugs:** a baseline that sometimes contained the flood, and no open-water test. Both are fixed in v3.
- **Compound's −0.08 was one marsh box** (Francine), where an unanchored model ranked backwards, plus one unit imaged 67 days late. The anchored learner prevents the first; the timing and type checks prevent the second.
- **Round 2 was underpowered.** Its gains (+0.012 to +0.016) would need hundreds of events to confirm.
- **Fresh events are scarce.** Only 11 never-used EMS areas pass the rules. Pre-2022 EMS events need an EMS account.

## Per type (plain English)
| type | round 2 | main cause found | what it needs to pass | outlook now |
|---|---|---|---|---|
| River | 0.91, +0.015 (CI crosses 0) | gain real but small; too few events | ~60 fresh events at the current gain, or a bigger gain from event water levels / physics | best placed; needs the bigger fresh pool |
| Flash | 0.82, +0.016 | labels mostly 3+ days late | peak-time labels (≤ 2 d) on ~30 events; terrain headroom +0.06 exists | new source: NOAA Storm Events + Sentinel-1 inside 2 days (FLASH_SE_DESIGN). DEV: 77 usable units; reserve projected ≈ 30 |
| Waterlogging | 0.72, +0.012 | gain noisy between events | ~40–100 events, or less noisy gains; terrain headroom +0.04 | needs a much bigger pool |
| Rain | 0.61 (elevation) | labels were noise and too late | urban, peak-time labels (coherence, VHR); scoring on open cells only otherwise | 311 street-flood reports give real labels (R28, DIAGNOSIS §k). NYC: lidar + report history reach 0.79 on DEV. Chicago (flat) reaches only 0.64, below the 0.70 floor. |
| Compound | 0.66, −0.08 | one marsh box plus one late, mistyped unit | anchored model; physics (Ida SFINCS) for a real gain; ~90 events at today's spread | hard: little terrain headroom |
| Coastal | not judged (4 events) | too few events; noisy labels | ≥ 12 storm candidates with a pass inside 2 days; physics or surge height for a gain | hard: little terrain headroom |

## Running now
- 8 km DEV tables (`build_r3.py dev`, two shards; 40 of 77 built; logs `~/.cache/geowatch/flood_round3/big_dev_*.log`). bad_neuenahr is rerun after the shards finish.
- Done: Ida SFINCS (R26), MMFlood screen (R27), 311 driver checks and box features.

## New since the Phase 1–2 checkpoint
- **Gain spread (DIAGNOSIS §j):** for coastal and compound it is mostly noise inside units that are too small (25 blocks). For river and waterlogging it is mostly real event-to-event difference. So round 3 uses 8 km units (R24, R25).
- **Rain gets a real label source:** city 311 street-flooding reports, timestamped during the storm, with other reports in the same window as the dry control. NYC has 133 storm events from 2010 onwards. Typing uses IMERG rain and the Battery tide gauge (surge days become coastal or compound).
- **MMFlood without the EMS account:** the criteria now take its 95 activations on a Sentinel-1 route, for river and waterlogging only. The discharge peak, Sentinel-1 pass times and baselines all come from metadata.
- **311 fixes and checks (R28, DIAGNOSIS §k):**
  - one labelled event per storm (identical duplicate labels were removed);
  - Chicago's street-flood reports do not follow 30 m terrain (AUC ≈ 0.47), but they do recur by place, so a causal report-history feature (pre-2022 reports only) and 10 m US lidar terrain are now candidates;
  - combined, on DEV: NYC 0.79, Chicago 0.64.
- **Flash and waterlogging sources searched, none fit yet:**
  - the CC BY Zenodo 10 m set is Copernicus EMS products (our EMS route);
  - Urban Flood Observations (CC BY 4.0, PlanetScope) is 12 of 14 river events, includes a used event, and its images are mostly days after the peak;
  - Kuro Siwo (MIT) is Sentinel-1 on EMS activations, and Sentinel-1 is at chance for flash (DIAGNOSIS §e).
  - Re-typing MMFlood's "no river wave" refusals as waterlogging is rejected: DEV waterlogging is river-driven (median return period 4.7 y), so it would change the type's meaning between DEV and reserve.

<!-- DEV-CV:BEGIN -->
## DEV comparison (auto-updated 2026-11-27 17:46; leave-region-out CV, DEV units only, reserve untouched)

- **gain** is the method's mean within-unit AUC minus the better of elevation and HAND (the bar's comparison), with its 95 % cluster-bootstrap CI.
- **vs elevation** is the method's mean AUC minus elevation's.
- **chosen** is picked by the pre-registered rule: highest lower CI bound, ties within 0.005 go to the simpler method.
- **A type is ready only if a non-baseline method clears the CI and reaches AUC 0.70.** If the rule picks elevation or HAND itself, no method beats the baseline on DEV.

### River: 31 units, 22 clusters; chosen **elev**

| method | mean AUC | vs elevation | gain vs better baseline | 95 % CI | clears CI? |
|---|---|---|---|---|---|
| elev | 0.798 | +0.000 | +0.000 | [0.0, 0.0] | no |
| hand | 0.648 | -0.150 | -0.150 | [-0.188, -0.1148] | no |
| elev_hand_lr | 0.796 | -0.002 | -0.002 | [-0.0042, -0.0008] | no |
| anc_elev_lgbm | 0.812 | +0.014 | +0.014 | [-0.013, 0.0386] | no |
| anc_elev_lgbm_ev | 0.824 | +0.025 | +0.025 | [-0.0001, 0.0486] | no |

_The elev row was recorded before R35 (against the other baseline) and is shown as R35 reads it: gain 0 against itself._

- **Still missing:** no method beats the baseline: the best learned method, anc_elev_lgbm_ev, gains +0.025 with CI [-0.0001, 0.0486].

### Flash: 57 units, 56 clusters; chosen **anc_elev_lgbm_mrms**

| method | mean AUC | vs elevation | gain vs better baseline | 95 % CI | clears CI? |
|---|---|---|---|---|---|
| elev | 0.648 | +0.000 | +0.000 | [0.0, 0.0] | no |
| hand | 0.633 | -0.016 | -0.016 | [-0.0503, 0.0134] | no |
| elev_hand_lr | 0.648 | -0.000 | -0.000 | [-0.0011, 0.0003] | no |
| anc_elev_lgbm | 0.695 | +0.047 | +0.047 | [0.0282, 0.0643] | yes |
| anc_elev_lgbm_mrms | 0.72 | +0.071 | +0.071 | [0.0505, 0.0911] | yes |

- **Still missing:** nothing on DEV; the reserve test decides.

### Waterlogging: 68 units, 44 clusters; chosen **anc_elev_lgbm_wl**

| method | mean AUC | vs elevation | gain vs better baseline | 95 % CI | clears CI? |
|---|---|---|---|---|---|
| elev | 0.713 | +0.000 | +0.000 | [0.0, 0.0] | no |
| hand | 0.598 | -0.114 | -0.114 | [-0.1518, -0.0795] | no |
| elev_hand_lr | 0.713 | +0.000 | +0.000 | [-0.0013, 0.0023] | no |
| anc_elev_lgbm | 0.706 | -0.007 | -0.007 | [-0.0383, 0.0198] | no |
| anc_elev_lgbm_ev | 0.708 | -0.004 | -0.004 | [-0.0402, 0.023] | no |
| anc_elev_lgbm_wl | 0.741 | +0.028 | +0.028 | [0.0052, 0.052] | yes |

- **Still missing:** nothing on DEV; the reserve test decides.

### Rain: 65 units, 54 clusters; chosen **anc_elev_lgbm_fine**

| method | mean AUC | vs elevation | gain vs better baseline | 95 % CI | clears CI? |
|---|---|---|---|---|---|
| elev | 0.521 | +0.000 | -0.021 | [-0.0372, -0.0009] | no |
| hand | 0.543 | +0.021 | +0.000 | [0.0, 0.0] | no |
| elev_hand_lr | 0.52 | -0.001 | -0.022 | [-0.0387, -0.0015] | no |
| anc_elev_lgbm | 0.525 | +0.003 | -0.018 | [-0.0338, 0.0016] | no |
| anc_elev_lgbm_fine | 0.602 | +0.080 | +0.059 | [0.043, 0.0757] | yes |

_The hand row was recorded before R35 (against the other baseline) and is shown as R35 reads it: gain 0 against itself._

- **Still missing:** mean AUC 0.602 is below 0.70.

### Coastal: 14 units, 11 clusters; chosen **elev**

| method | mean AUC | vs elevation | gain vs better baseline | 95 % CI | clears CI? |
|---|---|---|---|---|---|
| elev | 0.763 | +0.000 | +0.000 | [0.0, 0.0] | no |
| hand | 0.669 | -0.094 | -0.094 | [-0.1335, -0.0424] | no |
| elev_hand_lr | 0.763 | -0.000 | -0.001 | [-0.0026, 0.0015] | no |
| anc_elev_lgbm | 0.749 | -0.014 | -0.014 | [-0.0659, 0.0294] | no |

_The elev row was recorded before R35 (against the other baseline) and is shown as R35 reads it: gain 0 against itself._

- **Still missing:** no method beats the baseline: the best learned method, elev_hand_lr, gains -0.001 with CI [-0.0026, 0.0015].

### Compound: 10 units, 7 clusters; chosen **elev**

| method | mean AUC | vs elevation | gain vs better baseline | 95 % CI | clears CI? |
|---|---|---|---|---|---|
| elev | 0.759 | +0.000 | +0.000 | [0.0, 0.0] | no |
| hand | 0.685 | -0.074 | -0.074 | [-0.1268, -0.01] | no |
| elev_hand_lr | 0.757 | -0.002 | -0.002 | [-0.0045, 0.0002] | no |
| anc_elev_lgbm | 0.756 | -0.003 | -0.003 | [-0.0757, 0.0361] | no |
| anc_elev_lgbm_ev | 0.753 | -0.006 | -0.006 | [-0.0518, 0.0301] | no |

_The elev row was recorded before R35 (against the other baseline) and is shown as R35 reads it: gain 0 against itself._

- **Still missing:** no method beats the baseline: the best learned method, elev_hand_lr, gains -0.002 with CI [-0.0045, 0.0002].

<!-- DEV-CV:END -->

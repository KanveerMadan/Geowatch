# GeoWatch flood v2.1: M8 Snowmelt with a GHSL built-up feature

**Approved by the owner on 4 Dec 2026** as a separate next-version protocol. It is not a second v2 run: v2's records (`results_v2/`, tags `flood-v2-lock`, `flood-v2-results`) stay exactly as they are, and v2.1 writes new records next to them.

**Scope after the owner's amendment (4 Dec 2026): M8 Snowmelt only.** M2 Rain was removed from v2.1 by that amendment; it is handled separately by v2.2 (`FLOOD_V22_PLAN.md`). Wherever the text below says "M8 Snowmelt and M2 Rain" or "M8 and M2", v2.1 applies it to M8 only.

## The protocol, as approved (word for word)

> Run GeoWatch flood v2.1 — a one-change rerun of v2 for M8 Snowmelt and M2 Rain only. Approved by the owner on 4 Dec 2026 as a separate next-version protocol.
>
> THE ONLY CHANGE FROM v2
> - In v2, the built-up feature came from Dynamic World, which starts in 2015, so every pre-2015 flood was dropped and M8 and M2 had no test floods. In v2.1 the built-up feature comes from GHSL (JRC GHS-BUILT-S, Earth Engine), using the epoch at or just before each flood's year (2000, 2005, 2010, 2015, 2020). Everything else is exactly v2: the same pools, the 7-day/500 km cluster rule, the 1 km rule, seed 20261204, features, monotone constraints, hyperparameters, λ grid and choice, the bar (mean AUC ≥ 0.70 and strictly higher than plain elevation on unseen test clusters), the product check, and every v2 rule.
> - If after this change a type still has fewer than 2 test clusters, or λ = 0 is chosen, it stays validated_baseline with the reason. That is final.
>
> SETUP AND RULES
> - Never change v1, v2 or v3 records or the code paths the app uses for other types. Reuse v2's code and caches; delete nothing.
> - Training uses training clusters only. No test data is read before the tag flood-v21-lock is pushed. Each type is scored once.
> - One heavy job at a time, ee_lock.py, memory guard, caffeinate. On battery, pause below 20% and resume above 30%. Disk ≥ 16 GB. Wait loops must not match their own command line.
> - No secrets in git.
>
> DO
> 1. Rebuild the pools and split for M8 and M2 with the GHSL feature; write manifests_v21.
> 2. Build training features; train; choose λ; product check on a 4 km² area (≤ 400 MB, inside the timeout). The live server is already near its limits (the last full job used 627 s of 900 and 364 of 400 MB), so if adding a model would push a full job over the limits, it stays validated_baseline with that reason.
> 3. Commit, tag flood-v21-lock, push.
> 4. Score each type once; write results_v21/<type>.json; tag flood-v21-results, push; add a v2.1 section to FLOOD_RESULTS.md, generated from the JSON (earlier sections unchanged).
> 5. For a type that passes: switch its tab to the v2.1 model with `validated`, a one-line method and a link to the record; tests, web build, live smoke test; merge to master. Proof pack in paper/flood_final/v21/.

> **Amendment (owner, 4 Dec 2026):** v2.1 now covers M8 Snowmelt ONLY. Remove M2 Rain from v2.1 and say so in FLOOD_V21_PLAN.md.

## Decisions log (before `flood-v21-lock`, with nothing scored)

Everything not listed here is `FLOOD_V2_PLAN.md` and `validation/v2/protocol.py` unchanged.

- **Code.** `validation/v21/` is v2's code: `hydro.py`, the tree walk and every number (`validation/v2/protocol.py`) are imported unchanged; `split.py`, `features.py`, `train.py`, `evaluate.py`, `product_check.py` and `area.py` are copies of v2's whose only edits are v2.1's paths, tag and wording and the items below (`diff validation/v2/<file> validation/v21/<file>` shows each). v2's files, records, models and caches are untouched.
- **The change (feature 7).** Built-up share = GHSL `JRC/GHSL/P2023A/GHS_BUILT_S`, band `built_surface` (m² per 100 m cell) ÷ 10 000, epoch = the latest of 2000, 2005, 2010, 2015, 2020 at or before the flood's year, averaged from 100 m to the 250 m scoring cell exactly as v2 averaged Dynamic World. A flood before 2000 would be unavailable (rule 5); all 32 M8 pool floods are 2001–2017, so none is.
- **M8's type feature (§3.8), filled from v1.** v2 never trained M8, and its feature code never wrote M8's snow-water-equivalent loss. v2.1 takes it from v1's M8 input for the same flood (`validation.inputs.swe_loss_upstream`: ERA5-Land SWE 14 days before the flood minus SWE on its first day, meaned over the upstream basin), which is the feature §3 names. The v1 input is checked against its manifest hash before use; if it is missing the cells are unavailable, never filled.
- **A user's area (app, M8 only).** The flood date is unknown, so (as v2 did for the year) the area uses the last complete year, and the snow-melt feature is taken at that year's main melt: of the 14-day windows ending every 7 days from 15 January, the one with the largest mean loss over the upstream window (`validation/v21/area.py`). This affects only the product check and the app, never a score.
- **Power rule (owner, 5 Dec 2026).** Replaces "on battery, pause below 20% and resume above 30%": heavy work runs on battery until the Mac shuts down and continues at any charge. The memory and disk guards stay. `validation/guard.py` is hashed by the v1 and v2 locks and is unchanged; v2.1's entry points call `validation.v21.protocol.no_battery_pause()`.
- **Split (§4 step 1).** M8: 32 pool floods in 30 clusters; 10 test clusters (10 floods, 2001–2008), 2 skipped by the 1 km rule; 20 training clusters (22 floods, v1's 20 among them). `data/validation/manifests_v21/snowmelt.json`.
- **Training (§4 step 3).** All 22 training floods built (0 failures). Leave-one-cluster-out on the 20 training clusters chose λ = 2 (mean AUC by λ: 0 → 0.799, 0.25 → 0.820, 0.5 → 0.827, 1 → 0.833, 2 → 0.834). GHSL built-up carries 1.4 % of the trees' gain.
- **Product check (§3), before the lock.** The first runs of the area code failed on memory (664 MB, then 407 MB, limit 400): the snow-melt feature's upstream-basin mean runs on an 8° HydroSHEDS window. `validation/v21/area.py` was then rewritten to compute the same numbers with less memory (float32 HydroSHEDS fetched in strips, compact indices, sums only over the cells that drain into the box). Its output is bit-for-bit v1's: `validation.inputs.upstream_mean` on the real window, and v1's stored snow-melt input on all 22 training floods (`swe_loss_on` at each flood's date), plus unit tests. Final check: 81.7 s, 286.9 MB, `ok` (`validation/v21/models/snowmelt.json`). Earlier passing runs of the same code ranged 280–376 MB; the river stage, measured the same way, 206–217 MB.
- **Full job (owner's condition).** A local full analysis job on a 2 km Sindh box, as shipped and with the M8 tab on this model, twice each: peak 637 / 696 MiB without, 624 / 720 MiB with (no rise beyond run-to-run variation; the peak is set by other stages), M8 stage 66 / 32 s. Hosted estimate: 627 s + about 45–95 s, inside 900 s. So adding the model is not expected to push a full job over the limits; the live smoke test after merge confirms it on the hosted server. Recorded in the model metadata (`full_job_check`).

# GeoWatch flood v2: turning the four "validated_baseline" types into "validated"

**Scope:** M1 River, M2 Rain / pluvial, M4 Flash and M8 Snowmelt. Nothing else is touched.

**Approved by the owner on 4 Dec 2026** as the "separate, explicitly approved next-version protocol" that `FLOOD_FINAL_PLAN.md` §6 requires.

The v1 records (`results/*.json`, tag `flood-final-results`) stay exactly as they are. v2 writes new records next to them.

**Goal:** for each of the four types, one locked, one-run test of a trained method that starts from elevation and learns a correction. It becomes `validated` only if it **beats plain elevation on floods it has never seen**. Otherwise the type stays `validated_baseline`, and that's final for v2.

---

## 1. Rules (the same as v1 unless stated)

1. Everything (this file, the manifests, the trained models with their SHA-256, the features code, the evaluator) is committed and tagged **`flood-v2-lock`** before any test score is computed.
2. Each type is scored **once**. A download or code failure may be retried once, unchanged. Nothing changes after a result is seen.
3. **Pass (`validated`):** on the v2 test events, the method's mean per-event AUC is **≥ 0.70** and **strictly higher** than plain elevation's mean on the same events. A tie or a loss means it stays `validated_baseline`.
4. **≥ 2 independent test events**, each with ≥ 50 flooded and ≥ 50 dry cells.
5. Missing or poor input is never a score: the cell or unit is `unavailable`.
6. Local, free, one heavy job at a time, the Earth Engine lock, the memory guard. On battery, pause below 20% and resume above 30%.
7. No new types, no change to v1 records, no second v2 run. A type that fails v2 stays `validated_baseline` for this release.

## 2. Events: training vs test (decided before any model is trained)

For each type, the **pool** is every event that qualified under v1's §3a rules (cause keywords, box, QA, exclusions): the 20 that v1 used plus all those it listed as "not drawn".

1. **Join into clusters across all sources:** any two events within **7 days and 500 km** of each other are one cluster, whatever their source. This fixes v1's "same-source neighbours left separate" note.
2. **Test set:** from the clusters containing **none** of v1's used events, a seeded shuffle (seed `20261204`) takes the first **20 clusters**. Every box in a test cluster must also be **≥ 1 km** from every training box; a cluster that fails this is skipped, and the next one in the shuffle is taken.
3. **Training set:** every other cluster in the pool, including all of v1's used events (they've been seen, so they can only train).
4. **M2 Rain:** the pool is the EMS urban rain activations (box ≥ 30% built-up) plus FloodNet storms meeting 50/50, using v1's rules. If fewer than 2 test clusters remain after training gets v1's 3 events, M2 stays `validated_baseline` with that reason, and no model is trained.
5. The manifests (`data/validation/manifests_v2/<type>.json`) list each event's split, cluster ID and every exclusion reason.

## 3. The method (the same design for all four types)

**Score** = `z(−elevation) + λ · f(x)`, z-scored within the box.
- `f` is a LightGBM correction trained only on training clusters. Target: flooded (1) vs observed dry (0) cells. Each event is weighted equally.
- λ = 0 means plain elevation, so on training data the method can't be worse than elevation.

**Features** (grid: GFD 20 km boxes at 250 m for M1, M4 and M8; EMS 8 km boxes at 30 m for M2). Each one is aggregated from 30 m to the scoring grid by min and mean where stated:
1. Height above the nearest drainage (HAND) from FABDEM 30 m: min and mean per cell.
2. Distance to the nearest river channel (MERIT Hydro, upstream area ≥ 10 km²).
3. log upstream area (MERIT Hydro).
4. Slope (mean) and local relief (max − min within the cell).
5. **Past water before the event:** the fraction of JRC monthly water history months, from 1984 to the year *before* the event, in which the cell held water. Never uses the event year or later, so the flood itself can't leak in.
6. Clay fraction (SoilGrids, 0–30 cm).
7. Built-up share (Dynamic World, the event year).
8. Type-specific:
   - M4: log upstream area × slope (stream power).
   - M8: ERA5-Land snow-water-equivalent loss over the upstream basin in the 14 days before the event.
   - M2: sink depth (filled − DEM) and flow accumulation at 30 m.

**Training settings (fixed):**
- Monotone constraints: HAND ↓, distance ↓, past water ↑.
- Hyperparameters: 300 trees, learning rate 0.05, 31 leaves, min_data_in_leaf 200, feature_fraction 0.8, seed 20261204.
- **λ** is chosen from {0, 0.25, 0.5, 1, 2} by leave-one-cluster-out cross-validation on the **training clusters only**, using the best mean per-event AUC; ties go to the smaller λ.
- **If λ = 0 is chosen,** the method *is* elevation, so the type stays `validated_baseline` (reason recorded) and isn't scored.

**Product check (before the lock):** the frozen model must run on a 4 km² area on the hosted server within the job limits (≤ 400 MB, inside the job timeout). If it can't, that's recorded, and the type stays `validated_baseline` without a test.

## 4. Steps (each starts as soon as the previous one ends)

1. **Pools, clusters and split:** write the manifests_v2.
2. **Features:** build them for the training clusters, cached in `~/.cache/geowatch/validation_v2/`.
3. **Train** the correction and choose λ per type, on training clusters only. Save the models with their SHA-256. Run the product check.
4. **Lock:** commit, annotated tag `flood-v2-lock`, push.
5. **Test:** build the test-cluster features, then score each type **once** (M1, M4, M8, M2). Write `results_v2/<type>.json`: per-event AUC for the method and for elevation, the means, λ, the outcome and the reason. Also report the paired bootstrap 95% CI of the gain, for reporting only (it doesn't decide anything).
6. **Results:** annotated tag `flood-v2-results`, push. Add a v2 section to `FLOOD_RESULTS.md`, generated from the JSON, with the v1 rows unchanged.
7. **Ship:** for every type that passed, the app switches that tab to the v2 model, shows `validated` with a one-line method and a link to its v2 record. The others stay on elevation as `validated_baseline`. Tests, web build and a live smoke test, then merge to master.
8. **Proof pack:** `paper/flood_final/v2/`: maps of method vs elevation vs the real flood for each test event, plus feature importance.

## 5. Not allowed
- Changing a v1 record, the v1 test events, the bar, or anything after `flood-v2-lock`.
- Adding types, features, models or a second v2 attempt.
- Claims of forecasting, depth, safety or building suitability.

## 6. Decisions log (before `flood-v2-lock`, with nothing scored)
Sections 1–5 are unchanged. Every choice the plan leaves open is in `validation/v2/protocol.py`, marked CHOICE.

- **Dynamic World starts in 2015 (feature 7).** "Built-up share, the event year" has no value for a flood before 2015, so by rule 5 such a flood is unavailable. Decided from event dates alone, before any v2 data was read. Effect on the split: M8 has 0 test clusters and M2 has 0, so both stay `validated_baseline` (§2.4, rule 4) and no model is trained for them.
- **HAND** is computed by `validation/v2/hydro.py` (priority-flood D8 on FABDEM, drains ≥ 10 km² upstream, MERIT upstream area added where a river enters the window), with NumPy only, so the evaluator and the hosted app run the same code.
- **M4 Flash:** leave-one-cluster-out chose λ = 0 (mean AUC 0.886 at λ = 0, every other λ lower), so M4 stays `validated_baseline` and is not scored (§3).
- **Product check:** the hosted API deploys only from master and has no shell, so before the lock the check ran locally in the hosted runtime (the pinned versions of `deploy/requirements-api.txt`, one thread, a fresh process, no package outside that file). Limits: ≤ 400 MB and the app's 240 s flood stage, inside the 900 s job. The result is in `validation/v2/models/fluvial.json`. The step-7 live smoke test repeats it on the hosted server.

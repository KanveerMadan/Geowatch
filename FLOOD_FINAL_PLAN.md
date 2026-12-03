# GeoWatch: the final flood plan

**Status:** this is the one and only flood plan. It replaces `FLOOD_VALIDATION_FINISH.md` (979f758) and every round-3 and M6–M8 protocol. Those rounds are closed and their outputs are kept as diagnostics. Nothing else runs.

**Goal:** every flood type gets one final, signed result as soon as possible:
- **`validated`**: the candidate method passes.
- **`validated_baseline`**: the simple terrain baseline passes and ships.
- **`unavailable`**: it fails, or there isn't enough trustworthy evidence. No score is shown.

"Experimental" is removed everywhere. There are no more rounds after this.

---

## 1. Fixed rules (never change after the lock tag)

1. **Lock before scoring.** This file, the event manifests, the method code, the evaluator and the thresholds are committed and tagged `flood-final-lock` before any score is computed.
2. **One run.** Each type is scored once. A download or code failure may be retried once, unchanged. Nothing (event, label, method, baseline or threshold) changes after a result is seen.
3. **One candidate plus one baseline per type.** Both are scored on the same locked events. The higher mean ships if it reaches the bar; an exact tie ships the baseline. If the baseline ships, the outcome is `validated_baseline`.
4. **Missing data is never a score.** If any required input is missing, poor quality or out of range, the result is `unavailable`, never 0, "low" or "safe". This applies in the evaluator and in the product.
5. **Free and local.** One job at a time on the Mac, small cached event chips, the shared Earth Engine lock (`ee_lock.py`) and the memory guard. No simulation campaigns.
6. **Done = all nine types have a signed record and the app reads them.** Passing can't be promised; finishing can.

## 2. The bar

- **Classification types (M1–M5, M8 snowmelt):**
  - the mean of per-event ROC AUCs is **≥ 0.70**;
  - over **≥ 2 independent events**;
  - each event has **≥ 50 flooded and ≥ 50 dry** cells.
- **Scenario types (M6, M7):**
  - mean IoU **≥ 0.30** between the predicted corridor and the reference footprint;
  - **≥ 70%** of the reference corridor samples captured in **each** event;
  - over **≥ 2 independent events**.
  - There's no baseline, so the outcome is `validated` or `unavailable`.
  - This validates a scenario screen only. No forecast or depth claim.
- **One event = one weather system, or one dam or lake failure.** Records from different sources within 7 days of each other and 500 km apart or less are joined into one event. All boxes of one event are pooled before its AUC is computed.

## 3. Evidence (the only sources allowed)

1. **Global Flood Database v1** (Tellman et al., *Nature* 2021). Earth Engine `GLOBAL_FLOOD_DB/MODIS_EVENTS/V1`, 2000–2018, about 900 MODIS-mapped events at 250 m, CC BY-NC 4.0. Each event carries the Dartmouth Flood Observatory cause (`dfo_main_cause`).
2. **Copernicus EMS Rapid Mapping**, public products (2022+, no login).
3. **Existing GeoWatch labels:** the round-3 Sentinel-1 v3 plains labels (M3 only) and FloodNet sensors (M2 only).
4. **M6/M7 reference footprints:** published official or peer-reviewed maps with a public URL and a licence that allows use (EMS, UNOSAT, Sentinel Asia, papers).
   - Vectorising a published map is allowed.
   - Drawing our own footprint is not.

No other label source. No hand-labelling.

### 3a. How events are picked (deterministic, no cherry-picking)
1. **Cause → type.** A case-insensitive keyword match on the DFO cause (GFD) or the EMS event type:
   - coastal: tropical, cyclone, hurricane, typhoon, surge, tidal;
   - dam breach: dam, levee;
   - snowmelt: snow;
   - flash: torrential, flash;
   - river: heavy rain, monsoon.
   An event matching more than one group is **excluded** (ambiguous cause). Ice jam and other causes aren't used.
2. **Rain (M2)** = EMS heavy-rain or urban activations whose box is **≥ 30% built-up** (Dynamic World built class, event year), plus FloodNet storms. Such an event goes to M2 and not to river or flash.
3. **Box.**
   - GFD: a **20 km square** at 250 m, centred on the centroid of the event's largest connected flooded patch.
   - EMS and FloodNet: an **8 km square** at 30 m, centred the same way.
   - Ocean and permanent water (GFD `jrc_perm_water`, JRC permanent water) are excluded.
   - Dry cells = observed (GFD `clear_perc` ≥ 50, or inside the EMS AOI) and not flooded.
4. **QA exclusions, applied before scoring with a written reason:**
   - wrong or unknown date;
   - no usable geometry, or fewer than 50 flooded or 50 dry cells;
   - licence;
   - required pre-event inputs not available;
   - the box overlaps or is within 1 km of any unit in the development registry (all round 1–3 DEV and test units, the MMFlood activations used in DEV, M6–M8 v1/v2 units, and both quarantined reserves).
   Excluded events are never replaced.
5. **Cap:** at most **20 events per type**, chosen by a seeded shuffle (seed `20261203`) after QA and joining. Every qualifying event is listed in the manifest, with "used" or "not drawn" marked.

## 4. The nine types

### M1 River
- **Events:** GFD and EMS river-cause events (§3a).
- **Candidate:** `s = −(z(HAND) + z(elevation)) / 2`, z-scored within the box. No fitting.
- **Baseline:** `−elevation`.

### M2 Rain / pluvial
- **Events:** EMS urban heavy-rain events and FloodNet storms that meet the 50/50 rule.
- **Candidate:** `s = z(sink depth) + z(log upstream area) + z(IMERG 72 h event rain)`, where sink depth = filled DEM − DEM, on FABDEM 30 m. No SFINCS.
- **Baseline:** `−elevation`.
- MODIS can't see street flooding, so GFD isn't used for M2.

### M3 Waterlogging
- **Events:** the round-3 Sentinel-1 v3 plains set (already built and cached).
  - Each plain-year is one event, and its 2 squares are pooled.
  - Squares within 1 km of training (4 known) and squares failing 50/50 are excluded.
- **Candidate:** the frozen round-3 model `anc_elev_lgbm_wl` (`frozen_r3.json`, λ = 1.0, hash unchanged).
  - A failed canal or OSM lookup is "missing" → that unit is `unavailable`, never "no canals".
- **Baseline:** `−elevation`.
- **Scored first:** all inputs are already cached.
- **Before the lock:** copy `frozen_r3.json` and the model files into `validation/frozen/` (or a backup with their SHA-256), so a cache cleanup can't lose them.
- **The record must state:** the round-3 labels for these units were built and their cell counts read before this plan, but no model was ever compared with them.

### M4 Flash
- **Events:** GFD and EMS flash-cause events.
- **Candidate:** `s = z(log upstream area) − z(HAND) + z(IMERG max 3 h intensity over the upstream catchment)`. Global IMERG; MRMS is dropped.
- **Baseline:** `−elevation`.

### M5 Coastal
- **Events:** GFD coastal-cause events whose box touches the coastline (2000–2018).
- **Surge source:** the Copernicus CDS global sea-level time series (GTSM, ERA5-forced total water level), using the event-maximum water level at the nearest output point. Accessed with the existing CDS key.
- **Candidate:** cells **below the event water level that connect to the sea** (8-neighbour flood fill from the ocean) score `water level − elevation`. Cells that don't connect score below every connected cell.
- **Baseline:** `−elevation`.
- If the CDS dataset can't be accessed, M5 is `unavailable`.

### M6 Glacial lake outburst (scenario)
- **Events, in order:** South Lhonak (Sikkim) 2023, Thame (Nepal) 2024, Gongbatongsha (Tibet/Nepal) 2016, Gya (Ladakh) 2014.
  - Chamoli and the quarantined Alaska and Iceland lakes are excluded.
  - Mixed-cause events (e.g. Kedarnath 2013) are excluded.
  - Every event with a public reference footprint is used.
- **Method:** the existing pre-registered LAHARZ-style corridor (M6 v1). Lake volume comes from GLOF v4.2 (or area–volume scaling), and the corridor follows the steepest-descent path from the outlet on FABDEM.
- **Corridor samples:** a point every 250 m along the reference footprint's centreline, plus OSM `place=*` settlements inside the footprint.

### M7 Dam / embankment breach (scenario)
- **Events, in order:** Derna (Libya) 2023, Xe-Pian Xe-Namnoy (Laos) 2018, Sardoba (Uzbekistan) 2020, Brumadinho (Brazil) 2019.
  - Kakhovka, Orsk, Pajaro, Al-Tlul, Gabrielle and Ussuriysk are excluded (locked reserves).
- **Method:** the existing M6–M8 v2 physics (`routing.py`, `forcing.py`, with 11 passing tests).
  - Reservoir volume from GRanD/GDW or the published value.
  - Froehlich peak flow.
  - Rating-curve inversion gives the event water level.
  - Connected cells below that level form the corridor.
- **Corridor samples:** as for M6.

### M8 Snowmelt (ice jam: `unavailable`)
- **Events:** GFD snowmelt-cause events.
- **Candidate:** `s = −z(HAND) + z(ERA5-Land snow-water-equivalent loss over the upstream basin in the 14 days before the event)`.
- **Baseline:** `−elevation`.
- **Ice jam:** recorded as `unavailable`, reason "no qualifying evidence source in this release".

### M9 Compound
- Recorded as `unavailable`: "no combination method in this release".

### M10 Groundwater, M11 Tsunami
- Unchanged: not measurable, and out of scope. They aren't offered.

## 5. Steps (each starts as soon as the previous one ends)

**Step 1: the missing-data safety fix (product, merged to master first)**
- No land-cover, HAND, DEM, rainfall, hydrology or OSM failure may produce a number, a tier or "very low".
- Add regression tests for: empty land cover, out-of-range land cover, missing HAND, missing rainfall, a failed OSM lookup.
- Replace every product status with `validated`, `validated_baseline` or `unavailable`, and remove "experimental" from the API, the UI and the reports.
- Until a type has its record, it shows `unavailable` with the reason "validation in progress", and no score.

**Step 2: manifests, methods and the evaluator, then the lock tag**
- `data/validation/manifests/<type>.json`: every candidate event with its ID, source URL, date, cause, box, QA result and reason, used/not drawn, and the SHA-256 of its reference geometry.
- `validation/methods/`: each candidate and baseline from §4, as code with tests.
- `validation/evaluate.py`: reads the manifests, builds and caches chips (`~/.cache/geowatch/validation/chips/`), computes the §2 metrics, and writes `results/<type>.json`. It refuses to run if a manifest, method or threshold hash differs from the lock.
- Commit, then annotated tag `flood-final-lock`, then push.

**Step 3: score each type once, one at a time**
- Order: M3, M1, M5, M4, M8 snowmelt, M2, M7, M6. Then write the M8 ice jam and M9 `unavailable` records.
- Each record holds: the commit SHA; the SHA-256 of the manifest, labels and result JSON; per-event scores; the candidate and baseline means; the outcome; and the reason.
- After all nine: annotated tag `flood-final-results`, then push.

**Step 4: ship**
- The app reads only `results/*.json`.
- `validated` / `validated_baseline` types:
  - The shipped method runs on the user's area. Rain, snow and surge inputs use the area's 20-year maximum event (IMERG, ERA5-Land, GTSM).
  - The output is a relative flood-prone ranking (the top 10% / top 25% / the rest of the area), with a one-line method and a link to its record.
- M6/M7 `validated`: a scenario mode, "if this lake/dam failed, water would run here", for GLOF v4.2 lakes and GRanD/GDW dams upstream of the area.
- `unavailable` types: no score, just the recorded reason.
- Run all tests, the evaluator tests and the web build, plus a live smoke test (one area per shipped type), then merge to master.
- Generate `FLOOD_RESULTS.md` (the table of all nine) from the JSON. It's the only authority for labels.

**Step 5: paper proof pack**
- For every validated type: the manifest, record, figures (per-event maps of the candidate vs the reference), methods text and data licences, in `paper/flood_final/`.

## 6. Not allowed during this plan
- New types, model families, thresholds, label sources or simulation campaigns.
- Multi-day Mac queues, or parallel heavy jobs.
- Claims of forecasting, flood depth, evacuation safety or construction suitability.
- Changing a record after it's written. A future change needs a new, separately approved protocol.

## 7. Closed work (kept, not run)
- **Round 3** (`exp/flood-round3`): 41/42 reserve units, 63 NYC boxes, 84/672 SFINCS runs, frozen models. The M3 tables and the frozen waterlogging model are reused; nothing else is.
- **M6–M8 v1/v2:** the reserves stay quarantined (their events are in the development registry). `routing.py`/`forcing.py` and the LAHARZ code are reused. The label QA results are diagnostic only.
- **Draft PR #1** (plain elevation for river and waterlogging) is closed, replaced by the records.

## 8. Decisions log
Owner decisions made after this plan was first committed (2e07818). Sections 1–7 are unchanged.

- **2026-12-04, power rule (owner's decision; before the lock tag, with nothing scored).** The run instruction required the Mac to be on mains power; sections 1–7 don't mention power. Running on battery is now allowed. Heavy jobs pause only when the Mac is on battery below 20%, and go on by themselves once it's above 30% or plugged in. The other guards stay: one heavy job at a time, the memory guard, and a pause below 16 GB of free disk. This is only about when the Mac works; no event, label, method, threshold or bar changes. Implemented in `validation/guard.py`.

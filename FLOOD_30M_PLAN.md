# GeoWatch flood at app scale: validating every type at 30 m in 2 km × 2 km areas

**Approved by the owner on 5 Dec 2026** as a separate next-version protocol. It **replaces v2.1 and v2.2** (snowmelt and rain at 250 m): their goals are folded in here.

**Why:** the app ranks **30 m cells inside a user area of at most 4 km² (2 km × 2 km)**. v1–v3 tested most types on **250 m** cells in **20 km** boxes centred on big floods. That is an easier question, at a different scale. This plan tests exactly what users see.

**Records:** v1–v3 records stay unchanged. This plan writes `results_30m/`. **For the app, the 30 m result becomes the authority** (§6).

---

## 1. Rules (same as v1–v3)
1. This file, the manifests, the method code, the trained models (with SHA-256) and the evaluator are committed and tagged **`flood-30m-lock`** before any test data is read.
2. Each type is scored **once**. A download or code failure gets one retry, unchanged. Nothing changes after a result is seen.
3. Missing data is never a score. Local and free, one heavy job at a time, the Earth Engine lock and the memory guard. On battery, pause below 20% and resume above 30%. Disk ≥ 16 GB.
4. No second attempt. Whatever this gives is final for this release.

## 2. The unit of testing: a 2 km × 2 km box at 30 m
- **Box:** 2 km × 2 km on the FABDEM 30 m grid (≈ 4,400 cells), the same size as the largest area a user can draw.
- **Placement, with no flood-centred bias:** the event's mapped area (the reference AOI) is tiled with a fixed 2 km grid, anchored at the AOI's south-west corner. A tile counts if it has **≥ 50 flooded and ≥ 50 observed dry cells**, ≥ 60% observed land, and no more than 50% permanent water. From the counting tiles, a seeded draw (seed `20261205`) keeps **up to 10 per event**.
- **Score per event:** the **mean of the per-box ROC AUCs** (the app's question: ranking inside one small area).
- **Score per type:** the mean of the per-event scores over the test clusters.

## 3. Evidence at 10–30 m (the only sources allowed)
1. **Copernicus EMS Rapid Mapping**: public products (2022+) **and** pre-2022 products through the owner's EMS login (`ems_client.py`, cookie in `~/.config/geowatch/ems.json`; never print, log or commit it).
2. **Sen1Floods11** (CC BY 4.0, hand-labelled Sentinel-1/2 at 10 m).
3. **Kuro Siwo** (MIT, labelled Sentinel-1 flood maps on EMS events).
4. **GFM** (Copernicus Global Flood Monitoring, Sentinel-1 at 20 m), for **river only** (the only type it passed its quality gate for, R38).
5. **GeoWatch's existing Sentinel-1 v3 labeller**, as used for waterlogging (plains route).
6. **FloodNet** sensors (rain), using the existing rules.
7. **M6/M7:** published footprints with a public URL and a usable licence, as in v1/v3.

Labels are resampled to the 30 m grid. A 30 m cell counts as flooded if ≥ 50% of its area is flooded in the label; cells marked unobserved in the label stay unobserved.

**Type assignment:** the EMS event type or the source's cause field, with v1's keyword groups. An event matching more than one group goes to **compound**. Rain = urban events (box ≥ 30% built-up, GHSL).

**Exclusions** (before anything is read):
- every event used in rounds 1–3, v1, v2 or v3, and every unit in the development registry;
- both quarantined M6–M8 reserves;
- anything within 1 km of a training box.

**Clusters:** any sources within 7 days and 500 km of each other count as one event.

## 4. Split and methods
**Split per type:** a seeded shuffle of the clusters (seed `20261205`).
- ≥ 6 clusters: the first half (rounded up) is the **test** set, and the rest is **training**.
- 2–5 clusters: all are test; no training (the fixed method below).
- Fewer than 2: the type is `unavailable` at 30 m (see §6).

Events already used in v1–v3 may be added to **training** only, never to test, and only where a 10–30 m label exists for them.

**Methods (each scored against plain elevation on the same boxes):**

| Type | Method at 30 m |
|---|---|
| River, Rain, Flash, Snowmelt, Ice jam | **Trained correction** (the v2 design): `z(−elevation) + λ·f(x)`, LightGBM trained at **30 m** on training clusters. Features computed natively at 30 m: HAND, distance to river, log upstream area, slope, relief, past water before the event (JRC monthly history up to the year before), clay, GHSL built-up. Type extras: stream power (flash), upstream snow-water-equivalent loss (snowmelt), jam-site score (ice jam), sink depth and flow accumulation (rain). Monotone constraints, hyperparameters and the λ grid {0, 0.25, 0.5, 1, 2} are the same as v2, with λ chosen by leave-one-cluster-out cross-validation on training only. With 2–5 clusters (no training), the fixed v1/v3 method for that type is used instead. |
| Waterlogging | The frozen round-3 model (`frozen_r3`, already built at 30 m), unchanged. |
| Coastal | The v1 sea-connection method, natively at 30 m. |
| Compound | The average of the z-scores of the methods its components ship (as in v3). |
| Glacial lake (scenario) | Already tested at 30 m (FABDEM, 30 m footprints): **keep the v1 result**, no retest. |
| Dam breach (scenario) | The v3 methods (volume-limited spread, tailings corridor), on events from the EMS login plus the v3 candidates. Footprints must have a usable licence. Bar as in v3. |

**Bar (unchanged):** mean AUC **≥ 0.70** over **≥ 2 test clusters**.
- **`validated`:** the method's mean is **strictly higher** than elevation's.
- **`validated_baseline`:** elevation reaches 0.70 and the method doesn't beat it.
- Otherwise **unavailable at 30 m**.
- Report-only, deciding nothing: the paired bootstrap 95% CI of the gain, the per-box AUC spread, and flat vs hilly boxes.

**Product check before the lock:** every trained model must run on a 4 km² area on the hosted server within the limits (≤ 400 MB, inside the job timeout, with the full job still under its 900 s cap). If one can't, that type is recorded "fails product check" and isn't scored.

## 5. Steps (each starts as soon as the previous one ends)
1. Check the EMS login works. If it doesn't, **stop and tell the owner**.
2. Harvest and QA the candidate events from §3 sources; cluster, split and box them; write `data/validation/manifests_30m/`.
3. Build training features at 30 m, train, choose λ, run the product check. Save the models with their SHA-256.
4. Commit, then annotated tag **`flood-30m-lock`**, then push.
5. Build the test features. Score each type **once**, in the order: river, waterlogging, coastal, flash, rain, snowmelt, ice jam, compound, dam breach. Write `results_30m/<type>.json`.
6. Annotated tag **`flood-30m-results`**, then push. Add a "30 m app-scale" section to `FLOOD_RESULTS.md`, generated from the JSON, with earlier sections unchanged.
7. Switch the app (§6). Tests, web build and a live smoke test, then merge to master.
8. Proof pack in `paper/flood_final/30m/`: for every test event, maps of the method, elevation and the real flood, plus per-box AUCs.

## 6. What the app shows afterwards
- **Passed at 30 m (`validated` / `validated_baseline`):** the 30 m map, the 30 m status, and a link to the 30 m record.
- **Failed at 30 m, but passed at 250 m earlier:** the app shows that type **at 250 m only** (cells of 250 m), labelled "neighbourhood-scale ranking (proven at 250 m, not at 30 m)", with links to both records. **No 30 m map for that type.**
- **Failed at both scales:** `unavailable`, with the reason.
- Glacial lake keeps its v1 scenario result.

## 7. Not allowed
- Changing earlier records, test events after the lock, the bar, or adding attempts.
- Drawing our own flood labels (beyond the existing Sentinel-1 v3 labeller for the plains route).
- Claims of forecasting, depth, safety or building suitability.

## 8. Decisions log
Owner decisions made after this plan was first committed (13a7620). Sections 1–7 are unchanged.

- **2026-12-05, EMS data source (owner's decision "B+", a data-source change, not a method change; before any event was harvested or read).** Step 1 found that Copernicus EMS moved: `rapidmapping.emergency.copernicus.eu` now redirects to `mapping.emergency.copernicus.eu`. The activation list (`/activations/api/activations/`) and per-activation summaries (`/activations/api/activations/<code>/`) are public. The AOI/product JSON (`rapidmapping.emergency.copernicus.eu/backend/dashboard-api/public-activations/?code=<code>`) answers 403 for EMSR640 (2022) and EMSR117 (2015) with or without the owner's EU Login cookie: locked activations use a per-activation username and password (`/backend/authenticate/`), which is not the EU Login. So the owner's login gives no access. The products themselves are public: each activation page on `mapping.emergency.copernicus.eu/activations/<code>/` links its vector product zips on S3 (`cems-mapping-website.s3.eu-west-1.amazonaws.com/static/activations/<code>/…_vector.zip`), with no login, for 2022+ and pre-2022 activations alike. EMS evidence (§3 source 1) is therefore read from these public zips; `ems_client.py` reads them instead of the dashboard JSON, and step 1's check is that the public zips are reachable.
  - **2022+ layout:** the zips hold the same layers the dashboard JSON pointed to (`observedEventA`, `areaOfInterestA`, as GeoJSON). They are read with v1's rule unchanged (`notation` in "Flooded area", "Flood trace"). The observed area is the product's `areaOfInterestA` polygon (the dashboard's product `extent` field is not in the zip).
  - **Pre-2022 layout (`crisis_information_poly`), the owner's rule, word for word, fixed before any test event was read:**
    > - A polygon counts as FLOODED if its subtype, interpret or water_type field (case-insensitive) contains "flood" or "inundat", EXCEPT values containing "trace", "potential", "risk", "previous", "normal" or "permanent".
    > - Polygons with "permanent", "normal" or "reference" water are permanent water (excluded, as in v1).
    > - Everything else inside the AOI is dry/observed; outside the AOI is unobserved.
    > - Before locking, you may list the DISTINCT values of those fields on already-used (development) activations only, never on test candidates, to confirm the keywords catch the flood values. If a clearly flood-meaning value is missed, add only that exact value, before the lock, and record it.
- **2026-12-05, a third EMS zip layout (data access; v1's rule unchanged; found during the harvest, before the split).** Public zips come in three layouts, not two: about 2012–2015 `crisis_information_poly` + `area_of_interest` (the owner's pre-2022 rule); about 2016–2018 `observed_event_a` + `area_of_interest_a`; and the `observedEventA` + `areaOfInterestA` layout, which EMS also uses for the re-issued products of many 2019–2021 activations. The 2016–2018 `observed_event_a` layer is the same observed-event layer under its older name and carries v1's `notation` field (checked on one zip by layer and field names only, never values), so it is read with v1's rule unchanged (`notation` in "Flooded area", "Flood trace"; observed area = `area_of_interest_a`). The first harvest pass had not read this layer (those events showed "no product with a flood layer"); the 76 events from before 2022 already harvested were reset in the harvest's own log and read again.
- **2026-12-05, pre-2022 values check (the owner's rule allows it on development activations only).** All 115 activations used before (rounds 1–3, v1–v3: development registry, round 2–3 reference labels, v1–v3 manifests) were checked against the public activation list: every one is from 2022 or later (EMSR644 onward), so no development activation has the pre-2022 `crisis_information_poly` layout. No values could be listed, so the keyword rule stands as written and no exact value was added (`OLD_EXTRA_FLOOD_VALUES` is empty). Test candidates were never listed.
- **2026-12-05, event types (data, not a rule change).** The public EMS records give only the category ("Flood", "Storm") for activations not cached by v1; the subcategory ("Riverine flood", "Flash flood", …) is in the dashboard JSON, which is public only for some activations. v1's keyword groups are applied unchanged to "<category>: <subcategory>" where it is available and to the category alone otherwise. So almost every new EMS flood matches no type group; only v1's rain text rule ("heavy rain", "urban" in the type, name or reason) and v3's ice-jam text assign them. Each type's consequence (clusters, or unavailable at 30 m) is in its manifest.
- **2026-12-05, sources that give no candidate event** (§3, by their own metadata, before any label was read): Sen1Floods11 has no cause field (location, dates and orbit only); Kuro Siwo events that are not public EMS flood/storm activations have no cause field; GFM is allowed for river only and no source names a river event; FloodNet's sensor boxes are all round-3 development boxes. Reasons are in `candidates.json` and `manifests_30m/excluded.json`.
- **2026-12-05, waterlogging (source 5, the plains route).** Round 3's plains screen is run unchanged for the plain-years round 3 did not use and that have Sentinel-1 (2015 and 2026); South Sudan 2026 is refused (its wet season plus the 14-day window ends 15 Dec 2026). The v3 Sentinel-1 label is made on the whole 20 km search square (round 3 placed a flood-centred 8 km box; §2 forbids flood-centred boxes) and tiled like every other AOI. Waterlogging is scored with `frozen_r3` unchanged on each 2 km box, with round 3's own feature pipeline written to a 30 m cache (`validation/v30m/wl.py`).
- **Choices (CHOICE) made while implementing**, each documented where it is used (`validation/v30m/protocol.py`, `features.py`, `split.py`, `labels.py`, `plains.py`, `wl.py`): UTM 30 m grid and 67-cell (2.01 km) box; 5 × 5 sub-cell label rasterising with ≥ 50% cover; JRC ≥ 80% permanent water; observed land on the MERIT land mask; one label per place across sources (an overlapping later AOI's boxes are dropped); seeded walk for the up-to-10 draw; rain boxes = ≥ 30% GHSL built-up boxes of a rain-text event; HAND min = HAND mean at 30 m; relief over 3 × 3 cells; λ cross-validation scores events by the mean of their per-box AUCs; hilly box = FABDEM relief ≥ 30 m (report only).
- **2026-12-05, rain training (an observation; §1 rule 3 applied, nothing changed).** Rain boxes are ≥ 30% built-up by definition, and the clay layer (SoilGrids, v2's source) leaves built-up land unmapped, so clay is missing on most cells of most rain boxes; HAND is missing on some cells. Missing data is never a score, so those cells are unavailable: 8 of the 14 training boxes kept fewer than 50 flooded or 50 dry cells with every input, and λ was chosen on the remaining 6 boxes in 5 training clusters (λ = 0.25, cross-validated mean AUC 0.721 vs 0.708 at λ = 0). The product check's 2 km area scored 383 of its 4,489 cells for the same reason. The test boxes are expected to lose cells the same way; an event with no scored box is unavailable.
- **2026-12-08, power rule (owner change, the same as the 5 Dec v2.1 power rule; made before any affected score: only river's no-score record existed, and no type had been scored).** The battery pause is removed: heavy work runs on battery at any charge until the Mac shuts down, and resumes when it is back on. The memory and disk guards and caffeinate stay. `validation/guard.py` is not edited (its hash is sealed by the v1 and v2 locks); as in v2.1, the pause is bypassed with `validation.v21.protocol.no_battery_pause()`, which every 30 m job calls through a launcher before running the sealed 30 m module unchanged. The plan's §1 rule 3 line "On battery, pause below 20% and resume above 30%" no longer applies. (Committed before any score in `FLOOD_30M_DECISIONS_AFTER_LOCK.md`, commit 7ac9766, because this file was sealed by the lock until the last score; copied here word for word after the last score.)

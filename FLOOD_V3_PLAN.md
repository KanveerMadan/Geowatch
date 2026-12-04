# GeoWatch flood v3: the three "unavailable" types

**Scope:** M8 Ice jam, M9 Compound and M7 Dam / embankment breach. Nothing else is touched.

**Approved by the owner on 4 Dec 2026** as a separate next-version protocol (`FLOOD_FINAL_PLAN.md` §6). The v1 records (`flood-final-results`) and the v2 records (`flood-v2-results`) stay exactly as they are; v3 writes `results_v3/` next to them.

**Starts only after v2 has pushed `flood-v2-results`.** One heavy job at a time on the Mac.

**Possible outcomes per type:** `validated`, `validated_baseline` or `unavailable` (the same meanings as v1). Whatever v3 gives is final for this release.

---

## 1. Rules (the same as v1/v2)

1. This file, the manifests, the method code, any trained models (with their SHA-256) and the evaluator are committed and tagged **`flood-v3-lock`** before any test score.
2. Each type is scored **once**. A download or code failure may be retried once, unchanged. Nothing changes after a result is seen.
3. **Classification types (ice jam, compound):**
   - mean per-event AUC **≥ 0.70** over **≥ 2 independent event clusters** (≥ 50 flooded and ≥ 50 dry cells each);
   - the method must be **strictly higher** than plain elevation to be `validated`;
   - if elevation passes and the method doesn't beat it, the outcome is `validated_baseline`.
4. **Scenario type (dam breach):** mean IoU **≥ 0.30** and **≥ 70%** of corridor samples captured in **each** event, over **≥ 2 independent events**.
5. **Clusters:** events from any source within 7 days and 500 km of each other are one event. Test boxes must be ≥ 1 km from every training or development box.
6. **Exclusions:** v1's development registry, both quarantined M6–M8 reserves, and every event used in v1 or v2.
7. Missing data is never a score. Local and free, the Earth Engine lock, the memory guard. On battery, pause below 20% and resume above 30%. Disk ≥ 16 GB.
8. No other types, no new label sources beyond those listed here, no second attempt.

## 2. Order (each starts as soon as the previous one ends)

1. **M9 Compound:** its data is already downloaded.
2. **M8 Ice jam:** its data is mostly downloaded.
3. **M7 Dam breach:** needs new published maps.

---

## 3. M9 Compound

**Evidence:** the floods that v1 **excluded as "ambiguous cause"**: Global Flood Database / EMS events whose cause matched **two or more** type groups (e.g. tropical storm plus heavy rain), with v1's box, QA and exclusion rules. They're listed in v1's manifests with that exclusion reason.

**Test set:** a seeded shuffle (seed `20261205`) of the qualifying clusters takes **up to 20**. No training: the method below has no fitted parts.

**Method (candidate):** the **average of the z-scores** of the methods each component type ships at the time of `flood-v3-lock`:
- coastal → the M5 sea-connection method;
- river, rain, flash, snowmelt → whatever that type ships (the v2 model if v2 validated it, otherwise elevation).

There's **no max and no OR**. Waterlogging isn't used (its model is trained on 5 plains only).

**Baseline:** plain elevation.

**Shortcut rule:** if every component of an event ships plain elevation, the candidate *is* elevation for that event. If that's true of **all** test events, M9 is scored as elevation only, and its best possible outcome is `validated_baseline`.

**Product (if it passes):** the Compound tab shows the combined ranking where the area has more than one validated driver (e.g. a coast plus rivers), and "unavailable" elsewhere.

---

## 4. M8 Ice jam

**Evidence:** Global Flood Database events whose cause matches **"ice"** (ice jam, ice break-up), plus EMS ice-jam activations from 2022 on, with v1's box, QA and exclusion rules. The quarantined M6–M8 ice-jam groups stay excluded.

**Split:**
- **≥ 6 clusters:** a seeded shuffle (seed `20261205`): the first half (rounded up) is the **test** set and the rest is **training**.
- **2–5 clusters:** all are **test**; no training (use the fixed method below).
- **Fewer than 2:** M8 Ice jam stays `unavailable`, reason "fewer than 2 qualifying ice-jam events", and the type ends there.

**Method (candidate):**
- **Fixed form** (always defined): `s = z(−elevation) + z(jam-site score)`.
  - **jam-site score** = the largest channel bend (curvature) or narrowing (width drop) on the MERIT Hydro river line within **5 km downstream** of the cell, for cells within 2 km of the channel; 0 elsewhere. This is where ice gets stuck, and water backs up behind it.
- **If ≥ 6 clusters:** a learned version replaces the fixed form, the same design as v2.
  - Score = `z(−elevation) + λ·f(x)`.
  - Features: v2's list (HAND 30 m, distance to river, upstream area, slope and relief, past water before the event, clay) plus the jam-site score.
  - λ from {0, 0.25, 0.5, 1, 2} by leave-one-cluster-out cross-validation on training only. If λ = 0, the type stays elevation and isn't scored as `validated`.

**Baseline:** plain elevation.

---

## 5. M7 Dam / embankment breach (scenario)

**Why v1 failed:**
- Sardoba's corridor was too wide: every connected low cell was filled to the water level, as if the water were unlimited.
- Brumadinho was a mine-waste mudflow, not a water flood.

**Two fixed methods, chosen by dam type (no fitting):**
1. **Water reservoirs: volume-limited spread.**
   - Start at the breach cell. Add downstream cells in order of rising height above the breach water path (HAND along the downstream channel, FABDEM 30 m). Each cell holds `cell area × (event water level − ground height)`.
   - **Stop when the cells hold the released volume.**
   - The event water level comes from v1's existing physics (Froehlich peak flow and rating-curve inversion, `routing.py`) and caps the depth.
   - Released volume = the published reservoir volume at failure, or GRanD/GDW storage.
2. **Mine-waste (tailings) dams: the LAHARZ-style corridor** that passed for glacial lakes (M6), using the published released tailings volume.

**Events:**
- Brumadinho and Sardoba are now seen. They're used only as development checks, reported but deciding nothing.
- **Test candidates, in order:**
  - water dams: Swar Chaung (Myanmar) 2018, Patel / Solai (Kenya) 2018, Situ Gintung (Indonesia) 2009;
  - tailings dams: Fundão / Mariana (Brazil) 2015, Mount Polley (Canada) 2014, Jagersfontein (South Africa) 2022.
- **Excluded for good:** Kakhovka, Orsk, Pajaro, Al-Tlul, Gabrielle, Ussuriysk, Derna, Xe-Pian Xe-Namnoy, Midland / Edenville / Sanford, Brumadinho, Sardoba.
- An event is used only if it has **both** a published flood/mudflow footprint (EMS, UNOSAT, Sentinel Asia, a government source or a peer-reviewed paper with a public URL and a usable licence) **and** a published released volume. Vectorising a published map is allowed; drawing our own isn't.
- **Every** listed event that qualifies is used. **Fewer than 2 qualifying → M7 stays `unavailable`** with the reason.

**Corridor samples:** as in v1 (a point every 250 m along the reference footprint's centreline, plus OSM settlements inside it). A failed OSM lookup is retried and never counts as "none".

**Product (if it passes):** a scenario mode, "if this dam failed, water would reach here", for GRanD/GDW dams upstream of the area. Tailings dams use the mudflow version. It's never a forecast or a depth.

---

## 6. Steps

1. **Manifests** (`data/validation/manifests_v3/`): every candidate event with its source URL, date, cause, cluster, split, QA result and exclusion reason. For M7, also the footprint source, licence and volume source.
2. **Methods:** code and tests for the compound average, the jam-site score (and the learned ice-jam model if ≥ 6 clusters), the volume-limited spread and the tailings corridor. Train only on training clusters. Run M7's development check on Brumadinho and Sardoba (report only).
3. **Product check:** each method runs on a 4 km² area on the hosted server within the job limits (≤ 400 MB, inside the timeout). If one can't, that type stays at its current outcome, with the reason recorded.
4. **Lock:** commit, annotated tag `flood-v3-lock`, push.
5. **Test:** score M9, then M8 ice jam, then M7, each **once**. Write `results_v3/<type>.json`: per-event scores, the means, the elevation baseline where relevant, the outcome and the reason.
6. **Results:** annotated tag `flood-v3-results`, push. Add a v3 section to `FLOOD_RESULTS.md`, generated from the JSON, with the v1 and v2 rows unchanged.
7. **Ship:**
   - types that passed switch to `validated` / `validated_baseline` in the app, with a one-line method and a link to the record;
   - the others keep "unavailable" with the v3 reason.
   Tests, web build and a live smoke test, then merge to master.
8. **Proof pack:** `paper/flood_final/v3/`, with maps of method vs reference for every test event.

## 7. Not allowed
- Changing v1 or v2 records, events or code paths the app uses.
- New types, new label sources (beyond the GFD, EMS and published maps listed here), extra methods or a second v3 attempt.
- Claims of forecasting, depth, evacuation safety or building suitability.

## 8. Decisions log (before `flood-v3-lock`, with nothing scored)
Sections 1–7 are unchanged. Every choice the plan leaves open is in `validation/v3/protocol.py`, marked CHOICE.

- **§3 says the compound events are "listed in v1's manifests" with the ambiguous-cause reason; they are not** (v1 dropped them before QA). They were derived from the same GFD/EMS metadata with v1's own rule (`validation/protocol.py` `cause_group`): 21 GFD events, no EMS activation. Their labels were not cached, so they were cut with v1's GFD cutter.
- **M9, dam-breach component:** dam breach ships no classification method (M7 is `unavailable`, a scenario type), so "the average of the z-scores of the methods each component ships" is undefined for an event with that component; such events are excluded (rule 7). Decided from causes alone, before any label was read. It excluded 7 of the 21.
- **M9, river component:** the river ships the v2 model, whose feature 7 (Dynamic World built-up share, the event year) exists only from 2015, so an event with a river component before 2015 has a missing input (v2's own rule). It excluded 10 of the 21.
- **M9 result of step 1:** 1 qualifying cluster (gfd_4580 Albania + gfd_4581 Croatia, March 2018, joined by rule 5); 2 are needed, so M9 stays `unavailable`.
- **M8, EMS:** the EMS event-type list has no ice-jam value; an activation counts when its own type, name or reason says ice jam (v1's M2 text rule). EMSR657 (Daugava 2023) says "melted snow and ice, as well as precipitation" and is listed as not an ice-jam activation.
- **M8 split:** 4 qualifying clusters, so all are test and the fixed form is used (§4). The jam-site score's open details (channel = MERIT upstream area ≥ 10 km², 83 m grid, 1 km bend arms, width drop over 1 km, downstream by rising upstream area) are fixed in the protocol.
- **M7 sources:** a footprint licence is usable only when stated (v1 used only CC BY / CC BY-SA). 0 of the 6 test candidates has an allowed footprint and a published volume (`data/validation/manifests_v3/embankment_dam_breach.json` lists what was found, every failed fetch, and why each fails). Two near misses: Patel/Solai has a CC BY satellite-derived extent, but from the Netherlands Red Cross 510 (an NGO, not a source §5 allows); Fundão has Minas Gerais government maps with no stated licence. M7 stays `unavailable`.
- **Product check:** run only for M8, the one type with a test (11 s, 157 MB, within the limits); M9 and M7 stopped at step 1. M8 has no training events, so the area is the centre of v1's first M8 snowmelt event (a seen box, never a v3 test box).
- **M7 development check** (Brumadinho, Sardoba; decides nothing): `validation/v3/dev_m7.json`.

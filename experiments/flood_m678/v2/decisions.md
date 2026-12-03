# M6–M8 v2 decisions (append-only)

2026-11-27. **Step 0 (protect the evidence).**
- **Branches:**
  - Implementation branch `feat/m678-v2-impl` from `origin/design/m678-v2` at **bfa85d0d207ee6d19619085e21a280b2a52abce7**.
  - The design is based on v1 at f8e0777. v1 has one later commit, a0bfe89, the reserve-labeller defect note. It is reconciled below.
- **Pins** (`registry.py`):
  - v1 seal `fb73a2e` (tag `m678-reserve-seal`);
  - v1 freeze `222c904` (tag `m678-freeze`);
  - round 3 at `5ca318f`, which includes R35 (no baseline exemption).
  v2 imports round 3's code from a detached worktree at that SHA (`~/gw-r3pin-r35`), never from a moving branch.
- **v1 quarantine, forever:**
  - Every v1 reserve cluster (19 type:cluster keys, 70 incidents including the pre-2022 ones withheld from DEV and those refused by the per-cluster cap) is excluded from v2 training and testing.
  - The 18 v1 reserve labels that were built before v1 stopped are moved to `~/.cache/geowatch/flood_m678/QUARANTINE_v1_reserve`, mode 000. Nobody scored or inspected them beyond the label-builder's own count line.
  - The v1 labeller defect (6 incidents) is moot: v1 never runs its one-shot test.
  - v1 scoring is disabled in this workflow: v2 never imports or calls `score_m678.py` or `chain_reserve.sh`.
- **v1 DEV incidents** (14) were inspected. In v2 they are DEV-only, never reserve.
- **Round 3:**
  - Its 449 DEV units (burned and Sentinel-1-route catalogues) are the only round-3 tables that `transfer.py` may read.
  - Its registries, candidate pools and DEV footprints (961 footprints) exclude any v2 reserve candidate that touches them (20 km rule, as v1).
  - Round 3's own reserve is not sealed yet. v2 reserve selection rechecks its metadata at v2 seal time.
- **Storage:**
  - DEV data under `~/.cache/geowatch/m678v2/dev`.
  - Reserve under `~/.cache/geowatch/m678v2/reserve`, created mode 000. Only `score_once` (step 6) may unseal it, after verifying seal, freeze and power receipts.
  - Unit tests use synthetic data only (`test_step0.py`).
- **Owner additions recorded:**
  - **Priority:** M7 first, then M8 sustained melt, then M8 ice jam. M6 ships as a labelled scenario (water release and debris runout separate) unless its own evidence qualifies.
  - **Resources:**
    - the Earth Engine lock is held exclusively for heavy calls;
    - one heavy worker;
    - pause below 20 % free memory;
    - stop downloads below 15 GB free disk;
    - caffeinate, checkpoint and resume.
  - **Reporting:** STATUS.md after each step, a push after each step, and a PR to master only for product changes.

2026-11-27. **Step 2 labels, before any v2 label.**
- v1's labeller reproduces its published DEV counts on two pinned fixtures, from this branch's code into the v2 DEV store:
  - Midland (optical): 3,706 flooded / 5,378 dry;
  - Grand Forks BC (optical with radar fill): 2,191 / 20,610.
- v2 `labels.py` keeps v1's five-state rules unchanged (imported, not copied) and changes three things:
  1. **No union across flood phases.** A cell takes the in-window observation nearest the local crest, optical first; radar fills only cells no optical scene decides. The union is kept as a secondary layer, for the label-QA comparison only.
  2. **Per-cell provenance:** sensor family, scene and offset.
  3. **The 8 km box is labelled on its own grid** when it extends past the search square (v1's defect).
- DEV takes at most two leads per component, earliest first, and builds M8 sustained melt first.

2026-11-27. **Corridor diagnostic (the design's predeclared secondary footprint), fixed before any corridor number exists (owner instruction).**
- **Domain:** a 40 km square centred on the lead's anchor (the gauge).
- **Network:** MERIT upstream area ≥ 10 km², so tributaries are included.
- **Corridor footprint:** cells within 1.5 km of the network with HAND ≤ 30 m. This spans several reaches, tributaries and levee compartments, where stage really varies.
- **Labels:** v2's rules over the whole domain (nearest-to-crest merge, optical first, radar fill), scored on corridor cells, needing ≥ 50 flooded and ≥ 50 dry.
- **Physics:** the same score as the box (`routing.physics_score`), with per-cell discharge Q = Q_gauge × (upa / upa_gauge)^0.8 and HAND rating-curve stage per upstream-area band.
- **Forcing variants:**
  - real (the event peak);
  - seasonal (station median annual maximum, 1984–2021);
  - exchanged (another DEV unit's peak/median ratio, paired in sorted order);
  - ×0.5 and ×2.
- **Reported per unit:**
  - AUC of each variant, plus elevation and HAND on the same corridor cells;
  - Spearman correlation of physics scores, real against seasonal;
  - the share of corridor cells whose predicted wet status (score > 0) changes;
  - whether predicted wet extent increases with Q (direction check).
- **Stop rule for M8 sustained melt:** over ≥ 20 usable corridor units, if the median |AUC(real) − AUC(seasonal)| < 0.005 AND the median Spearman(real, seasonal) > 0.99, forcing changes nothing that matters. The M8 snowmelt bid for spatial skill then stops at experimental (ARCHITECTURE_V2 item 5). Otherwise development continues. The corridor never replaces the 8 km box as the primary footprint.

2026-11-27. **Corridor diagnostic: the forcing must be able to vary between reaches (recorded before any per-reach number exists).**
- **Finding** on the first 3 corridor units: physics AUC is identical under real, seasonal, ×0.5 and ×2 forcing, Spearman(real, seasonal) ≥ 0.9998, and ≤ 0.008 % of corridor cells change predicted wet status.
- **Why:** the forcing scales one gauge discharge to every reach by upstream area, so every stage shifts by nearly the same factor. The order of cells cannot move by construction. The stop rule as written would therefore be met trivially, and that would say nothing about forcing as such.
- **Added variant `reach`:** per-reach GEOGloWS v2 forcing. Each channel cell takes the event peak (in [crest − 3 d, crest + 5 d]) of its nearest GEOGloWS reach, and the seasonal comparator `reach_seasonal` takes each reach's own median annual maximum (1984–2021). This is the "routed discharge per reach" of ARCHITECTURE_V2 (M8 adapter). Tributaries can now carry a different event magnitude from the trunk.
- **The stop rule is evaluated on `reach` against `reach_seasonal`,** with the same thresholds: median |ΔAUC| < 0.005 and median Spearman > 0.99, over ≥ 20 usable corridor units.
- The uniform-scaling result is kept and reported as what it is: a property of that forcing design.
- **Engineering:** terrain is requested one band per call (the 40 km domain exceeded Earth Engine's per-request memory), and a failing unit is logged and skipped, never fatal.

2026-11-28. **Addendum seal 2.2 rules (owner approved both), before any label of an affected lead.**
1. Levee/embankment breach window: [breach, breach + 72 h]. Dam breaches unchanged. Lag per label to the breach.
2. Keyed random split for newly entering components. Key sha256 `742b0d6f05365c71cb4151e28ce7c4a2ef6b9ec65364d6a9771163bd7f5abb8b` (`split_key.txt`), published with SELECTION.md Amendment 4 before assignment. Previously used, labelled or inspected units stay DEV-only. Seal 2.0/2.1 sides are fixed.

## 2026-11-28: Amendment 5 (seal 2.3 rules), written before any ASDSO/NPDP lead is screened
- New M7 sources: ASDSO failures (owner export) and NPDP uncontrolled-release incidents (fetched by the session from the public search page; raw HTML kept under `~/.cache/geowatch/m678v2/sources/npdp/`). Crest = incident day, time zone unknown. No size floor at lead stage, the same as the USGS code-3 leads; the label floor (≥ 50 flooded and ≥ 50 dry cells) decides.
- Round 3 asked (cross-session, 2026-11-28) that EMSR753 stay round-3 territory. Verified in round 3's `r3_ems_candidates.json` and DECISIONS at 30580f9. Excluded by name.
- Gap found and fixed: `seal_v2.py` never applied SELECTION §4's round-3 footprint test itself. Rechecked: 0 of 265 seal-2.2 reserve components touch a footprint (one DEV component does, and DEV is allowed). The test is now in code from seal 2.3, against the pinned set plus round 3's live candidate pools.

## 2026-11-28: M7 DEV labels (code fixed before any M7 label)
- `labels.py dev --seal 2.3 --type M7` labels the M7 DEV components of seal 2.3 (2 leads per component at most, as before).
- M7 scene windows come from the same function the seal screen uses (`screen_v2.screen_lead`), so a DEV label sees exactly the sealed window. A dry run showed the same optical and radar counts as the screen for all 23 leads.
- Each M7 label records its lag to the breach (Amendment 4.1): from the reported breach time, the start of the breach day, or, for dams known only to the day, the start of the crest window.
- Priority M7 > M8: the corridor (an M8 diagnostic) is paused between units for the M7 DEV labels, then resumes. It saves after every unit.

## 2026-11-28: owner decisions recorded as Amendment 6
- Free-tier Earth Engine: no quota raise, wait for resets, batch exports where possible, one heavy job at a time, and pause while round 3 uses EE.
- M7: levees and large reservoirs (≥ 3 million m³) are primary; small dams are scenario-only unless a label survives.
- Power is reported, not a gate.
- **DEV observation behind the M7 split:** the two small-dam DEV labels that passed the floor come from tiny reservoirs (about 37,000 and 61,000 m³). Their flooded cells are more likely the storm's ordinary flooding than breach water. Label QA checks where those cells lie relative to the dam's downstream valley before they count as M7 evidence.
- Batch export: `ee_batch.py` (interactive request → batch export to an asset → read back on the same grid) is written. It stays inactive, because the project has no asset root. A likely fix (not yet tested here) is for the owner to open the Earth Engine Code Editor for this project once and create its home asset folder, which is free.
- The corridor now stops when 20 units are usable (`--until-usable 20`), which is when the stop rule is judged.

## 2026-11-28: label QA protocol (committed before label_qa.py is first run)
- **Part A (`label_qa.py`, local, no Earth Engine):** blind to prediction. It reads only label rasters and lead metadata (no score, HAND or elevation). It reports:
  - phase disagreement (union flooded where the merge says dry);
  - the sensor mix, and the radar-only labels;
  - a flooded share below 0.5 % or above 60 %;
  - for M7, the flooded cells within 5 km of the dam or breach anchor.
  - The DEV funnel by submode, country, crest precision and lag.
  - Flags are reported and never remove a label.
- **One rule with consequences:** a small-dam M7 label is M7 evidence only if at least 50 flooded cells lie within 5 km of the dam. Otherwise it is reported as storm flooding, not breach water.
- **Part B (Earth Engine, after the corridor):**
  - κ between the optical and radar labels where both observe a cell, per event (PREREGISTRATION);
  - a seeded random visual sample of usable labels, 4 per submode, shown as true colour with the label drawn on top and no prediction.

## 2026-11-29: corridor stop rule MET, so the M8 sustained-melt spatial-skill bid stops at experimental
- Over 20 usable corridor units, real against seasonal per-reach forcing gives:
  - median |ΔAUC| 0.000 (rule < 0.005), 90th percentile 0.0009, maximum 0.060;
  - median Spearman 0.998 (rule > 0.99);
  - median share of cells changing predicted wet status 0.0065 %.
- Physics also trails both baselines on the same corridor cells. Median AUC is 0.54 for physics, against 0.68 for elevation and 0.75 for HAND. Physics beats elevation in 2 of 20 units and HAND in 1.
- As pre-registered (2026-11-27): the M8 snowmelt bid for spatial skill stops at experimental (ARCHITECTURE_V2 item 5). No snowmelt reserve unit is opened. Its 254 sealed reserve groups stay sealed and unused. The scenario mode stays scenario.
- Still bidding: M7 (primary and small-dam strata) and M8 ice jam.
- 33 corridor unit attempts failed on Earth Engine memory or timeouts. The worker waited 5 times for the quota to recover. Round 3 was never seen using EE during the run.

## 2026-11-29: first M7 physics and the M7 DEV comparison (method fixed before any M7 table or score)
- `m7_tables.py` covers every usable M7 DEV label. Domain: box + 2 km. Terrain as in `dev_tables`.
- **Levee breach:** river stage from per-reach GEOGloWS discharge on the breach day, spread by connected routing. No levee crest data is used, because none is verified at these sites. So this is river-stage spreading with the barrier open. Ablation: seasonal median discharge.
- **Reservoir breach:** the stored volume is released from the channel cell nearest the dam (within 1 km), at most up to the dam's height above that cell (10 m if the height is unknown). The level is the one at which the connected stored volume equals the storage. Score = that level minus the minimax spill elevation. Ablation: no volume limit.
- Compared against elevation and HAND by AUC on the box. With 1 primary and 1 counting small-dam DEV unit, this is a description, not an estimate of gain.

## 2026-11-29: M8 ice-jam DEV comparison (existing tables, 5 usable units)
- AUC per unit (elev / HAND / physics):
  - 05AC003: 0.56 / 0.86 / 0.60;
  - 07FB001: 0.96 / 0.71 / 0.92;
  - 07HA001: 0.90 / 0.69 / 0.76;
  - 07QD007: 0.91 / 0.88 / 0.83;
  - 10EA003: 0.86 / 0.72 / 0.86.
- Means: elevation 0.835, HAND 0.773, physics 0.792. Physics beats the stronger baseline (elevation) in 1 of 5 units, by 0.002.
- Physics with seasonal forcing is identical in every unit. This physics is open-water routing; the jam backwater mechanism is not built.
- Reading: on DEV, only a baseline survives for ice jams. By BUILD_PLAN step 4 ("if only a baseline survives, stop this type at experimental"), the ice-jam bid stops at experimental, pending a jam-backwater method.

## 2026-12-03: label QA part B, first 9 pictures, and corrections to earlier entries
- **Visual verdicts** (`label_qa_visual.csv`): one reviewer (Claude). No prediction was drawn, but it was not fully blind: the reviewer had already seen the AUCs of the ice-jam units and of 05AB044. 5 not plausible, 3 doubtful, 1 plausible. 3 pictures are still to come (07QD007, 07HA001, Mondego). By protocol, verdicts are reported and remove no label.
- **kappa:** computable for 1 of 9 labels (Georgia, 0.0). The rest have one sensor family, or no cell seen by both.
- **Correction, Georgia 2019:** earlier text says it counts as small-dam M7 evidence. It passes the 5 km rule on paper, but the picture and kappa do not support a flood. Virginia's cells lie on an existing lake, so "the storm's flood" was also an unsupported reading.
- **Correction, ice jam:** "the bid stops at experimental by BUILD_PLAN step 4" was premature and is WITHDRAWN. Step 4 also requires the target-only, river-transfer and flash-transfer residuals and the exchange and barrier ablations. None was run, the jam-backwater mechanism does not exist, and at least 2 of the 5 labels look wrong. Ice jam is unresolved.
- **Correction, corridor:** failures were not random. 22 units failed and were never recovered, 20 of them from 2016 on (Sentinel-2 era). The 20 usable are 13 before 2016 and 7 after. Both groups agree (median |dAUC| 0.0000 and 0.0003; median Spearman 0.9991 and 0.9971), so the registered rule is met, on a sample that under-represents recent events. The AUC half rests on labels this QA now questions. The Spearman half does not use labels, but does depend on which units ran. Earlier STATUS text did not say this.
- **Correction, rule 9 (placeholder days):** committed 15:35:12, after its re-screen finished (15:35:02) and before seal 2.3. "Each rule committed before the step it governs" is wrong for that re-screen. No label or seal existed.
- **Correction, rule 6 of the same Amendment 5** stands; rules 1-5 were committed before screening, as stated.
- **Correction, authorship of Amendment 6:** the owner decided the policy. These numbers and readings are Claude's: 3 million m3 for "large", 50 cells within 5 km for "survives", the 1 h back-off, and the separate small-dam stratum. The 5 km rule and primary-first labelling were set after some DEV labels were seen. The owner has not confirmed them.
- **Correction, 1,538 round-3 boxes:** 796 are distinct. The check itself is unaffected.
- **Round-3 pause:** the earlier check saw only Python workers. From 2026-12-03 it also sees round 3's chain scripts, and runs before the first EE call. "Round 3 was never seen using EE" during the corridor is only as strong as the earlier check.

## 2026-12-03 (later): relayed owner answers, DEV checks of Claude's Amendment 6 proposals
- **Source:** the round-3 session relayed text it says the owner pasted there. Not confirmed by the owner in the v2 session. Acted on only where it makes v2 more careful or is a local write-up. The Google Drive export is NOT acted on.
- **Order:** v2 waits until `test_r3.json` exists (`ee_batch.R3_SCORED`).
- **DEV checks** (proposals set after seeing DEV data):
  - *3 million m³ cut-off:* NOT SUPPORTED. The only two DEV reservoirs above it (5.0 and 6.7 million m³, Matthew) gave no flooded cell. The smaller ones that gave labels are not credible. DEV can neither place nor justify a cut-off.
  - *50 cells within 5 km:* DOES NOT HOLD. It passes Georgia, whose flood is radar specks (87 % in patches under 5 cells).
  - *1 h wait:* DOES NOT HOLD. After each of 5 waits the next unit failed again; in 2 of 5, one of the next three units succeeded or better. "User memory limit exceeded" is a limit on one request and the same units fail again, so "restricted mode probably explains it" was wrong or at least unproven. Smaller tiles or batch exports are the likely remedy.
  - *Separate small-dam scoring:* NOT TESTABLE. No credible small-dam DEV label exists.
- **Proposed replacements, for the owner to accept or refuse before the reserve opens:** no volume cut-off claim (report storage, do not gate on it); the null-date test instead of the 5 km rule; split failing requests instead of waiting; small dams scenario-only, not scored. No rule is changed yet.
- **Pictures:** `label_qa_b.py` drew the scene nearest the crest of a family with any scored cell, not the sensor behind the flooded cells. Fixed; 3 pictures redone later. Verdicts withdrawn. Details and the labeller proposal: LABEL_FAILURES.md.
- **kappa** for Georgia is degenerate (one class) and is not evidence either way.

## 2026-12-03 (later still): owner's text received in the v2 session itself
- The relayed answers are now the owner's own instruction. The DEV checks above are applied as Amendment 7: all four proposals removed. They remain recorded as **Claude's proposals, set after seeing DEV data**. Precisely: the cut-off, the 5 km rule and the small-dam split after DEV labels; the 1 h wait after DEV corridor failures.
- **Drive test:** written (`drive_test.py`, 40 x 40 cells), first in the queue, NOT run: it uses Earth Engine, and v2 may not run beside round 3 even when that looks idle.
- **M7 DEV tables taken off the queue:** they would score labels that LABEL_FAILURES.md calls unreliable. Back on when the labeller is fixed.
- **Power-report input:** the earlier floor odds (13 %, 33 %, 0.1 %) used the present labels and the removed strata. Withdrawn.

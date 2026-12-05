# Flood results

Generated from `results/*.json` by `python -m analysis.flood_results`. Don't edit it by hand. Every type was scored once, under `FLOOD_FINAL_PLAN.md`, against the evidence locked at the tag `flood-final-lock`.

Bars: mean ROC AUC of at least 0.70 over 2 or more events (M1–M5, M8 snowmelt); mean IoU of at least 0.30 and at least 70 % of the corridor samples captured in each event (M6, M7).

| Type | Outcome | Method's score | Elevation baseline | Events | Ships | Reason |
|---|---|---|---|---|---|---|
| M1 River | **`validated_baseline`** | 0.804 | 0.823 | 20 | plain elevation | the elevation baseline's mean AUC 0.823 over 20 events reaches 0.70 and the candidate (0.804) does not beat it |
| M2 Rain / pluvial | **`validated_baseline`** | 0.636 | 0.717 | 3 | plain elevation | the elevation baseline's mean AUC 0.717 over 3 events reaches 0.70 and the candidate (0.636) does not beat it |
| M3 Waterlogging | **`validated`** | 0.714 | 0.674 | 14 | frozen round-3 model | mean AUC 0.714 over 14 events reaches 0.70 |
| M4 Flash | **`validated_baseline`** | 0.587 | 0.884 | 20 | plain elevation | the elevation baseline's mean AUC 0.884 over 20 events reaches 0.70 and the candidate (0.587) does not beat it |
| M5 Coastal | **`validated`** | 0.863 | 0.863 | 20 | connected ground below the event sea level | mean AUC 0.863 over 20 events reaches 0.70 |
| M6 Glacial lake outburst (scenario) | **`validated`** | IoU 0.416 | – | 2 | LAHARZ corridor | mean IoU 0.416 over 2 events and at least 70% of samples captured in each |
| M7 Dam / embankment breach (scenario) | **`unavailable`** | IoU 0.224 | – | 2 | nothing | mean IoU 0.224 is below 0.30; fewer than 70% of corridor samples captured in brumadinho_2019 |
| M8 Snowmelt | **`validated_baseline`** | 0.583 | 0.782 | 20 | plain elevation | the elevation baseline's mean AUC 0.782 over 20 events reaches 0.70 and the candidate (0.583) does not beat it |
| M8 Ice jam | **`unavailable`** | – | – | 0 | nothing | no qualifying evidence source in this release |
| M9 Compound | **`unavailable`** | – | – | 0 | nothing | no combination method in this release |

M10 groundwater and M11 tsunami aren't offered (not measurable; out of scope).

## What these results do and don't say

- A pass means the ranking separates flooded from dry cells **inside the mapped boxes of past events**. It isn't a forecast, a probability, a depth, or a statement that any place is safe or suitable for building.
- M1, M2, M4 and M8 ship the same thing, plain elevation (250 m cells for M1, M4 and M8, 30 m for M2), because it beat the more elaborate method on the same events. On one area their maps are the same or nearly so: they don't tell the causes apart, or say whether such a flood can happen there.
- M1, M4, M5 and M8 were tested in 20 km boxes of 250 m MODIS maps (Global Flood Database), M2 in 8 km EMS boxes. The boxes are centred on the largest mapped flood, where low ground is easy to tell from high ground. A small flat area is harder.
- Same-source events near each other in time and place stay separate (the plan joins only different sources), so not every event is fully independent: see `same_source_near_pairs_left_separate` in each manifest.
- **M2 Rain / pluvial:** Only 3 events, all in Copernicus EMS boxes at least 30 % built-up. The margin above 0.70 is 0.017.
- **M3 Waterlogging:** Scored on 5 plains (Sindh, Punjab, Bangladesh, South Sudan, Nigeria); the model was trained on other squares of the same plains. Three plain-years score below 0.6. The margin above 0.70 is 0.014.
- **M5 Coastal:** The two means differ by 0.0001: the surge step adds nothing that could be told apart from plain elevation.
- **M6 Glacial lake outburst (scenario):** Two events, the least the plan allows. Thame's volume is area-volume scaling. The corridor includes small patches cut off from the path (12 % of Gya's cells, 7 % of Thame's) that the water can't reach; none of them flooded. They are part of the scored method, so they stay in the map and the app says so.

## Records

- [M1 River](results/fluvial.json): `result_sha256` `6f848cdfb435b92472ecf19a7d94c184f8c70900f90f08aa18f84c2549088969`
- [M2 Rain / pluvial](results/pluvial.json): `result_sha256` `e0bc2ab6806a61eca8dbcc72bb7642a9d1036355f3d3243e0b7e50cc082376ad`
- [M3 Waterlogging](results/waterlogging.json): `result_sha256` `33ded656254e1e00d0732fde8a8596495830ebb43fa4bf15e8e63786dd2fc518`
- [M4 Flash](results/flash_flood.json): `result_sha256` `ce1e9ca9cf361863dd5d12a7c8db3e58e538277311adf9ff8ad4ea92bca0e088`
- [M5 Coastal](results/coastal.json): `result_sha256` `ffffe7d649df902c6c4211ed38c6f6fbe699270ff6cb59be9240a853500cd36e`
- [M6 Glacial lake outburst (scenario)](results/debris_flow_glof.json): `result_sha256` `bb593cd4859af15fd8bda962c5833f0a23fc5ed3565b8fc78ad03dac89844770`
- [M7 Dam / embankment breach (scenario)](results/embankment_dam_breach.json): `result_sha256` `ef82b7c87384ef9e6f1352526a3641356a744fef927dcb2e6cd74b1a4e3e9b7f`
- [M8 Snowmelt](results/snowmelt.json): `result_sha256` `03179db3cfc4de15574ab45e6f10fed5a3d40fa6882e536db8452c55d24501e8`
- [M8 Ice jam](results/ice_jam.json): `result_sha256` `76945327bedbe1c19946b54234b680f859d8da60ca6b0f7ba6c029ce2e3ccb7f`
- [M9 Compound](results/compound.json): `result_sha256` `c82b06a9854be5957490480d8b72ecc5a8b64431b66611434634b56f5282358c`

## v2: a trained correction on elevation (M1, M2, M4, M8)

Generated from `results_v2/*.json`. Under `FLOOD_V2_PLAN.md` (approved 4 Dec 2026), each of these four types got one locked test (tag `flood-v2-lock`) of `z(−elevation) + λ · z(f)`, where `f` is a LightGBM correction trained only on other floods. It is `validated` only if its mean AUC on floods it never saw is at least 0.70 and strictly above plain elevation's on the same floods; otherwise the type stays `validated_baseline`. The v1 rows above are unchanged.

| Type | v2 outcome | v2 method | Plain elevation | Test events | λ | Gain, 95 % CI (reporting only) | Reason |
|---|---|---|---|---|---|---|---|
| M1 River | **`validated`** | 0.876 | 0.811 | 18 | 2 | +0.065 [+0.021, +0.113] | the v2 method's mean AUC 0.876 over 18 unseen test events reaches 0.70 and beats plain elevation (0.811) |
| M2 Rain / pluvial | **`validated_baseline`** | – | – | 0 | – | – | 0 test clusters remain after the split, 2 are needed; the type stays validated_baseline and no model is trained |
| M4 Flash | **`validated_baseline`** | – | – | 0 | 0 | – | lambda = 0 was chosen: the method is plain elevation, so M4 Flash stays validated_baseline and is not scored |
| M8 Snowmelt | **`validated_baseline`** | – | – | 0 | – | – | 0 test clusters remain after the split, 2 are needed; the type stays validated_baseline and no model is trained |

- Test floods are whole clusters (any two floods within 7 days and 500 km, whatever their source) that contain none of v1's scored floods and lie at least 1 km from every training box.
- Feature 7 of the plan is Dynamic World built-up share in the flood's year, which exists only from 2015. By the plan's rule 5, a flood before 2015 has a missing input and is unavailable; this was decided from dates alone before anything was trained.
- **M1 River:** 2 test floods unavailable and not replaced: gfd_4258 (71 flooded and 0 dry cells with every input, 50 of each are needed); gfd_4322 (19 flooded and 4126 dry cells with every input, 50 of each are needed).
- The app ships the v2 method for M1 River and links its v2 record; for that type the v1 note above that it ships plain elevation no longer describes the app. The other types stay on plain elevation.

### v2 records

- [M1 River](results_v2/fluvial.json): `result_sha256` `c0fd5b0b0bccd4d22028af67902b2300383b9362a7e2a22b4aea72e882c442e2`
- [M2 Rain / pluvial](results_v2/pluvial.json): `result_sha256` `86b922dc43a0ad14d6991a78f44fabea851afdfba259171b94dea0175fb03973`
- [M4 Flash](results_v2/flash_flood.json): `result_sha256` `b5b9f235f365bf0a73b288a70e401fcea1a4aa04db390ea6a0d868a478d2dbd0`
- [M8 Snowmelt](results_v2/snowmelt.json): `result_sha256` `af939789ca4d1b74935eefb0f7f8a8c0fecc2abfe3ed2a71982d3f66ed346208`

## v3: the three "unavailable" types (M9, M8 ice jam, M7)

Generated from `results_v3/*.json`. Under `FLOOD_V3_PLAN.md` (approved 4 Dec 2026), each type got one locked test (tag `flood-v3-lock`) or stopped before it when fewer than 2 independent events qualified. Classification types need a mean AUC of at least 0.70 over 2 or more event clusters, and the method must be strictly above plain elevation to be `validated`; the dam-breach scenario needs a mean IoU of at least 0.30 and 70 % of samples captured in each event. The v1 and v2 rows above are unchanged.

| Type | v3 outcome | v3 method | Plain elevation | Events | Reason |
|---|---|---|---|---|---|
| M9 Compound | **`unavailable`** | – | – | 0 | 1 qualifying compound event cluster, 2 are needed |
| M8 Ice jam | **`validated_baseline`** | 0.779 | 0.796 | 4 | plain elevation's mean AUC 0.796 over 4 events reaches 0.70 and the method (0.779) does not beat it |
| M7 Dam / embankment breach (scenario) | **`unavailable`** | – | – | 0 | fewer than 2 qualifying events (0 of 6 test candidates has both a published footprint with a usable licence and a published released volume) |

- **M8 Ice jam** per flood (method / plain elevation): gfd_2182 2003 0.655 / 0.707; gfd_3282 2008 0.676 / 0.671; gfd_3298 2008 0.866 / 0.884; gfd_3306 2008 0.917 / 0.920. The method is `z(−elevation) + z(jam-site score)` (largest channel bend or narrowing within 5 km downstream, within 2 km of the channel).
- M8 Ice jam ships plain elevation (250 m cells), the same ranking as M8 snowmelt's.
- **M9 Compound:** of 21 Global Flood Database floods with two or more causes, 7 have a dam-breach cause (which ships no method), 10 have a river cause before 2015 (the v2 river model's built-up input starts in 2015), 2 failed v1's QA; the 2 left are one event (Albania and Croatia, March 2018). See `data/validation/manifests_v3/compound.json`.
- **M7 Dam breach:** no candidate had both a published footprint from an allowed source with a stated licence and a published released volume; what was found for each is in `data/validation/manifests_v3/embankment_dam_breach.json`. Development check on the two seen events (decides nothing): brumadinho_2019 IoU 0.373, 84% captured (LAHARZ corridor (C = 0.05)); sardoba_2020 IoU 0.070, 17% captured (volume-limited spread).

### v3 records

- [M9 Compound](results_v3/compound.json): `result_sha256` `50028b04f349db6534d1c0a9e210e644a0a71a58045e81f5f9382cabe1c71cda`
- [M8 Ice jam](results_v3/ice_jam.json): `result_sha256` `de78f3ea6fda2ed1fbe8c16e6e472ee1f453fa67594fdaf9b77cef67faedd3d6`
- [M7 Dam / embankment breach (scenario)](results_v3/embankment_dam_breach.json): `result_sha256` `01e598855515c00665eab888f5cf7502f14b639c50174e3b767e33d3306bf372`

## v2.1: M8 Snowmelt with a GHSL built-up feature

Generated from `results_v21/*.json`. Under `FLOOD_V21_PLAN.md` (approved 4 Dec 2026; M8 only by the owner's amendment), v2's method and rules were run once more with one change: the built-up feature comes from GHSL (JRC GHS-BUILT-S, the epoch at or just before each flood's year) instead of Dynamic World, which starts in 2015 and left M8 with no test floods in v2. One locked test (tag `flood-v21-lock`); `validated` only if the mean AUC on floods the model never saw is at least 0.70 and strictly above plain elevation's on the same floods. The v1, v2 and v3 sections above are unchanged.

| Type | v2.1 outcome | v2.1 method | Plain elevation | Test events | λ | Gain, 95 % CI (reporting only) | Reason |
|---|---|---|---|---|---|---|---|
| M8 Snowmelt | **`validated`** | 0.898 | 0.811 | 8 | 2 | +0.087 [-0.001, +0.193] | the v2.1 method's mean AUC 0.898 over 8 unseen test events reaches 0.70 and beats plain elevation (0.811) |

- **M8 Snowmelt** per test flood (v2.1 method / plain elevation): gfd_1910 2002 0.942 / 0.956; gfd_2463 2004 0.932 / 0.948; gfd_2640 2005 0.926 / 0.931; gfd_2827 2006 0.978 / 0.587; gfd_3076 2007 0.969 / 0.962; gfd_3092 2007 0.586 / 0.491; gfd_3285 2008 0.874 / 0.626; gfd_3300 2008 0.979 / 0.988.
- **M8 Snowmelt:** the method beats plain elevation on 4 of 8 test floods; the two largest gains (gfd_2827 +0.390, gfd_3285 +0.247) sum to +0.638 of the total +0.697, and the 95 % interval of the gain (-0.001 to +0.193) includes zero (reported only; the bar decides).
- **M8 Snowmelt:** 2 test floods unavailable and not replaced: gfd_1725 (0 flooded and 0 dry cells with every input, 50 of each are needed); gfd_2803 (2 flooded and 4940 dry cells with every input, 50 of each are needed).
- Test floods are whole clusters (7 days and 500 km, whatever their source) with none of v1's scored floods, at least 1 km from every training box; the split is in `data/validation/manifests_v21/snowmelt.json`.
- Under the plan's step 5 the app's tab for M8 Snowmelt switches to the v2.1 method and links its v2.1 record; from then on the v1 and v2 notes above that it ships plain elevation no longer describe the app.

### v2.1 records

- [M8 Snowmelt](results_v21/snowmelt.json): `result_sha256` `696a9712be91913c7003830bd0e4025e9cef19d16f8ed316987717c15b8fec69`

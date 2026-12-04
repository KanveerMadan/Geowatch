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

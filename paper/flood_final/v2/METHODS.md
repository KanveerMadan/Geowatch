# Flood v2: methods (FLOOD_V2_PLAN.md)

**Method.** For each cell of a 20 km box at 250 m: `z(−elevation) + λ · z(f)`, both z-scored over the box's scored cells, where `f` is the raw score of a LightGBM correction (300 trees, learning rate 0.05, 31 leaves, min_data_in_leaf 200, feature_fraction 0.8, seed 20261204; monotone: HAND ↓, channel distance ↓, past water ↑). It is trained only on training clusters, with each flood weighted equally. λ comes from {0, 0.25, 0.5, 1, 2} by leave-one-cluster-out cross-validation on those clusters.

**Features** (FABDEM 30 m aggregated to 250 m unless stated): HAND min and mean (`validation/v2/hydro.py`; drains ≥ 10 km² upstream), distance to a MERIT Hydro channel (≥ 10 km²), log MERIT upstream area, mean slope, local relief, past water (share of JRC monthly observations from 1984 to the year before the flood that were water), SoilGrids clay 0–30 cm, Dynamic World built-up share in the flood's year, and for M4 log upstream area × slope.

**Evidence.** Global Flood Database v1 (Tellman et al. 2021, CC BY-NC 4.0), MODIS flood maps at 250 m. Test floods are whole 7-day / 500 km clusters with none of v1's scored floods, at least 1 km from every training box.

**What the figures show.** `fluvial/figures/<event>.png`: the real flood (blue flooded, tan dry), the v2 method and plain elevation (percentile within the box) for each of the 18 scored test floods. Every AUC is recomputed and checked against `record.json`. `*/feature_importance.png` shows each trained correction's share of split gain. Half of M1's gain is past water, so the correction mostly marks ground that has held water in earlier years.

**Data licences.** FABDEM v1-2 (CC BY-NC-SA 4.0), MERIT Hydro (CC BY-NC 4.0 / ODbL), JRC Global Surface Water (free, attribution), SoilGrids 2.0 (CC BY 4.0), Dynamic World V1 (CC BY 4.0), GFD v1 (CC BY-NC 4.0).

**Limits.** A pass means the ranking separates flooded from dry cells in mapped boxes of past floods. It is not a forecast, a probability, a depth, or a statement that a place is safe or suitable for building. Only floods from 2015–2018 could be used (Dynamic World starts in 2015).

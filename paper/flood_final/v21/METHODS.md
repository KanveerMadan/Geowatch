# Flood v2.1: methods (FLOOD_V21_PLAN.md)

**What changed from v2.** One thing: the built-up feature is GHSL GHS-BUILT-S (JRC, P2023A, built surface ÷ 100 m cell area), at the epoch at or just before each flood's year (2000, 2005, 2010, 2015, 2020), instead of Dynamic World, which starts in 2015. Under v2 that left M8 Snowmelt with no test floods; under v2.1 every M8 pool flood (2001–2017) has the input. Scope: M8 Snowmelt only (owner's amendment, 4 Dec 2026).

**Method** (v2's, unchanged). For each cell of a 20 km box at 250 m: `z(−elevation) + λ · z(f)`, both z-scored over the box's scored cells, where `f` is the raw score of a LightGBM correction (300 trees, learning rate 0.05, 31 leaves, min_data_in_leaf 200, feature_fraction 0.8, seed 20261204; monotone: HAND ↓, channel distance ↓, past water ↑), trained only on training clusters with each flood weighted equally. λ = 2, chosen from {0, 0.25, 0.5, 1, 2} by leave-one-cluster-out cross-validation on the 20 training clusters (mean AUC 0.799 at λ = 0, 0.834 at λ = 2).

**Features** (FABDEM 30 m aggregated to 250 m unless stated): HAND min and mean (`validation/v2/hydro.py`), distance to a MERIT Hydro channel (≥ 10 km²), log MERIT upstream area, mean slope, local relief, past water (share of JRC monthly observations from 1984 to the year before the flood that were water), SoilGrids clay 0–30 cm, GHSL built-up share, and ERA5-Land snow water equivalent lost over the upstream basin in the 14 days before the flood (v1's M8 input).

**Evidence.** Global Flood Database v1 (Tellman et al. 2021, CC BY-NC 4.0), MODIS flood maps at 250 m. 10 test clusters (whole 7-day / 500 km clusters with none of v1's scored floods, at least 1 km from every training box); 8 had enough flooded and dry cells with every input and were scored once, after the tag `flood-v21-lock`.

**Result.** `validated`: mean AUC 0.898 against plain elevation's 0.811 on the same 8 floods. The method beats elevation on 4 of the 8; two floods where elevation ranks poorly (gfd_2827, gfd_3285) give +0.638 of the summed gain of +0.697, and the reported-only 95 % interval of the mean gain (−0.001 to +0.193) includes zero. The plan's bar (mean ≥ 0.70 and strictly above elevation) decides the outcome.

**What the figures show.** `snowmelt/figures/<event>.png`: the real flood (blue flooded, tan dry), the v2.1 method and plain elevation (percentile within the box) for each of the 8 scored test floods; every AUC is recomputed and checked against `record.json`. `snowmelt/feature_importance.png`: the correction's share of split gain. Past water (35 %) and upstream snow loss (24 %) carry most of it; GHSL built-up carries 1.4 %, so the change mattered by letting pre-2015 floods be used, not as a predictor.

**In the app.** For a user's area the flood date is unknown: the built-up epoch is the one at or before last year, past water runs to the year before, and the snow loss is taken at last year's main 14-day melt (the window ending every 7 days from 15 January with the largest mean loss upstream). The upstream-basin snow loss is computed with less memory than v1's code but is bit-for-bit the same (checked on all 22 training floods).

**Data licences.** FABDEM v1-2 (CC BY-NC-SA 4.0), MERIT Hydro (CC BY-NC 4.0 / ODbL), HydroSHEDS (free, attribution), JRC Global Surface Water (free, attribution), SoilGrids 2.0 (CC BY 4.0), GHSL GHS-BUILT-S P2023A (CC BY 4.0), ERA5-Land (Copernicus licence), GFD v1 (CC BY-NC 4.0).

**Limits.** A pass means the ranking separates flooded from dry cells in mapped boxes of past floods. It is not a forecast, a probability, a depth, or a statement that a place is safe or suitable for building. 8 test floods, 2002–2008.

# M3 Waterlogging

**Outcome: `validated`.** mean AUC 0.714 over 14 events reaches 0.70.

## Evidence

- Reference: GeoWatch Sentinel-1 label v3 (contains modified Copernicus Sentinel data).
- 40 candidate records; 14 qualifying events; 14 used (cap 20, seeded shuffle with seed 20261203).
- Locked at `flood-final-lock` (129c86b969c7), before any score; scored once at 129c86b969c7.
- The round-3 labels for these units were built and their cell counts read before this plan, but no model was ever compared with them.
- Excluded, with the number of records:
  - no usable label table in the cache (too few flooded or dry cells, or the label was refused): 7
  - development registry: overlaps or within 1 km: 4
  - within 1 km of training: 4
  - the cached canal layers do not match a successful look-up: 2
  - required pre-event input not available: handmap_glo30, hand_d8_m: 1

## Method

- Method: the frozen round-3 model anc_elev_lgbm_wl (lambda 1.0).
- Baseline: minus elevation.
- Score per event: rank AUC of flooded against dry cells, over the event's pooled boxes, on cells where both the method and the baseline have every input. Permanent water and ocean are left out. Pass: mean AUC of at least 0.70 over at least 2 events with at least 50 flooded and 50 dry cells each. The higher mean ships.
- What ships: the method.

## Results

| event | flooded cells | dry cells | method AUC | baseline AUC |
|---|---|---|---|---|
| pl_bangladesh_2022 | 99882 | 43496 | 0.824 | 0.823 |
| pl_bangladesh_2024 | 62395 | 7693 | 0.862 | 0.746 |
| pl_nigeria_2022 | 55 | 71768 | 0.676 | 0.515 |
| pl_nigeria_2024 | 7745 | 63882 | 0.764 | 0.724 |
| pl_nigeria_2025 | 113 | 143826 | 0.417 | 0.487 |
| pl_punjab_2022 | 25268 | 117425 | 0.550 | 0.621 |
| pl_punjab_2023 | 5663 | 66673 | 0.870 | 0.819 |
| pl_punjab_2024 | 26237 | 119838 | 0.761 | 0.634 |
| pl_punjab_2025 | 33558 | 104279 | 0.746 | 0.536 |
| pl_sindh_2022 | 47450 | 94095 | 0.830 | 0.542 |
| pl_sindh_2023 | 22104 | 50790 | 0.717 | 0.715 |
| pl_sindh_2024 | 43168 | 76079 | 0.765 | 0.760 |
| pl_south_sudan_2022 | 627 | 70662 | 0.749 | 0.730 |
| pl_south_sudan_2023 | 11032 | 133151 | 0.461 | 0.790 |
| **mean** | | | **0.714** | **0.674** |

Spread over events (not a pass criterion): method 0.417 to 0.870, baseline 0.487 to 0.823; the method is ahead in 11 of 14 events.

One figure per box in `figures/`. Grey is not scored.

## Limits

- The result holds for ranking cells inside boxes around past mapped floods. It isn't a probability, a depth, a forecast, or evidence that any place is safe.

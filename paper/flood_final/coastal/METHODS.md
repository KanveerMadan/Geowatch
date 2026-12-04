# M5 Coastal

**Outcome: `validated`.** mean AUC 0.863 over 20 events reaches 0.70.

## Evidence

- Reference: Global Flood Database v1 (Tellman et al. 2021, Nature), MODIS, 250 m, CC BY-NC 4.0.
- 88 candidate records; 25 qualifying events; 20 used (cap 20, seeded shuffle with seed 20261203).
- Locked at `flood-final-lock` (129c86b969c7), before any score; scored once at 129c86b969c7.
- 1 pairs of same-source records lie within 7 days and 500 km of each other. The plan joins only different sources, so they count as separate events.
- Excluded, with the number of records:
  - the box does not touch the coastline: 58
  - development registry: overlaps or within 1 km: 3
  - fewer than 50 flooded or 50 dry cells: 2

## Method

- Method: cells below the event water level (GTSM, event maximum at the nearest point) that connect to the sea score water level - elevation; every other cell scores below every connected cell.
- Baseline: minus elevation.
- Score per event: rank AUC of flooded against dry cells, over the event's pooled boxes, on cells where both the method and the baseline have every input. Permanent water and ocean are left out. Pass: mean AUC of at least 0.70 over at least 2 events with at least 50 flooded and 50 dry cells each. The higher mean ships.
- What ships: the method.

## Results

| event | flooded cells | dry cells | method AUC | baseline AUC |
|---|---|---|---|---|
| gfd_2063 | 1845 | 360 | 0.606 | 0.606 |
| gfd_2356 | 3174 | 3037 | 0.603 | 0.603 |
| gfd_2587 | 1852 | 2478 | 0.882 | 0.882 |
| gfd_2589 | 2353 | 2133 | 0.910 | 0.909 |
| gfd_2959 | 132 | 1279 | 0.911 | 0.911 |
| gfd_3218 | 1535 | 4624 | 0.946 | 0.946 |
| gfd_3305 | 2491 | 2005 | 0.949 | 0.948 |
| gfd_3345 | 4578 | 893 | 0.744 | 0.747 |
| gfd_3413 | 1862 | 4028 | 0.969 | 0.969 |
| gfd_3688 | 455 | 2989 | 0.959 | 0.959 |
| gfd_3861 | 731 | 3112 | 0.607 | 0.607 |
| gfd_3868 | 214 | 733 | 0.829 | 0.828 |
| gfd_3979 | 295 | 3597 | 0.943 | 0.942 |
| gfd_4005 | 1347 | 2662 | 0.825 | 0.826 |
| gfd_4105 | 632 | 4038 | 0.983 | 0.981 |
| gfd_4217 | 2468 | 1949 | 0.942 | 0.942 |
| gfd_4306 | 2906 | 526 | 0.866 | 0.866 |
| gfd_4318 | 3188 | 1398 | 0.920 | 0.918 |
| gfd_4676 | 303 | 2213 | 0.891 | 0.891 |
| gfd_4695 | 1597 | 3852 | 0.968 | 0.968 |
| **mean** | | | **0.863** | **0.863** |

Spread over events (not a pass criterion): method 0.603 to 0.983, baseline 0.603 to 0.981; the method is ahead in 12 of 20 events.

One figure per box in `figures/`. Grey is not scored.

## Limits

- The result holds for ranking cells inside boxes around past mapped floods. It isn't a probability, a depth, a forecast, or evidence that any place is safe.
- MODIS maps miss floods under cloud or trees, short floods and narrow ones, at 250 m.

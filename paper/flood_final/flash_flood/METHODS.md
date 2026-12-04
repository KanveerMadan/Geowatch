# M4 Flash

**Outcome: `validated_baseline`.** the elevation baseline's mean AUC 0.884 over 20 events reaches 0.70 and the candidate (0.587) does not beat it.

## Evidence

- Reference: Copernicus EMS Rapid Mapping public vector products, free with attribution; Global Flood Database v1 (Tellman et al. 2021, Nature), MODIS, 250 m, CC BY-NC 4.0.
- 87 candidate records; 78 qualifying events; 20 used (cap 20, seeded shuffle with seed 20261203).
- Locked at `flood-final-lock` (129c86b969c7), before any score; scored once at 129c86b969c7.
- 3 pairs of same-source records lie within 7 days and 500 km of each other. The plan joins only different sources, so they count as separate events.
- Excluded, with the number of records:
  - fewer than 50 flooded or 50 dry cells: 4
  - development registry: overlaps or within 1 km: 4
  - no observed flood polygon in a public DEL or GRA product: 1

## Method

- Method: s = z(log upstream area) - z(HAND) + z(IMERG maximum 3 h intensity over the upstream catchment).
- Baseline: minus elevation.
- Score per event: rank AUC of flooded against dry cells, over the event's pooled boxes, on cells where both the method and the baseline have every input. Permanent water and ocean are left out. Pass: mean AUC of at least 0.70 over at least 2 events with at least 50 flooded and 50 dry cells each. The higher mean ships.
- What ships: plain elevation.

## Results

| event | flooded cells | dry cells | method AUC | baseline AUC |
|---|---|---|---|---|
| ems_emsr933 | 3575 | 58277 | 0.737 | 0.827 |
| gfd_3101 | 356 | 969 | 0.297 | 0.592 |
| gfd_3496 | 1725 | 4346 | 0.421 | 0.877 |
| gfd_3536 | 751 | 2360 | 0.792 | 0.789 |
| gfd_3659 | 665 | 5536 | 0.754 | 0.994 |
| gfd_3668 | 526 | 2255 | 0.405 | 0.960 |
| gfd_3681 | 3625 | 1347 | 0.583 | 0.876 |
| gfd_3726 | 139 | 4697 | 0.683 | 0.946 |
| gfd_3810 | 3372 | 1049 | 0.480 | 0.990 |
| gfd_3870 | 1239 | 4991 | 0.636 | 0.792 |
| gfd_3872 | 559 | 3406 | 0.679 | 0.964 |
| gfd_3962 | 445 | 3358 | 0.434 | 0.673 |
| gfd_4130 | 708 | 5309 | 0.660 | 0.928 |
| gfd_4137 | 2800 | 3548 | 0.599 | 0.959 |
| gfd_4231 | 2980 | 3219 | 0.694 | 0.939 |
| gfd_4233 | 945 | 4987 | 0.692 | 0.993 |
| gfd_4251 | 765 | 3019 | 0.616 | 0.805 |
| gfd_4305 | 4030 | 2096 | 0.555 | 0.989 |
| gfd_4584 | 104 | 2861 | 0.382 | 0.991 |
| gfd_4603 | 1809 | 4525 | 0.641 | 0.797 |
| **mean** | | | **0.587** | **0.884** |

Spread over events (not a pass criterion): method 0.297 to 0.792, baseline 0.592 to 0.994; the method is ahead in 1 of 20 events.

One figure per box in `figures/`. Grey is not scored.

## Limits

- The result holds for ranking cells inside boxes around past mapped floods. It isn't a probability, a depth, a forecast, or evidence that any place is safe.
- MODIS maps miss floods under cloud or trees, short floods and narrow ones, at 250 m.

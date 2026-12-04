# M8 snowmelt Snowmelt

**Outcome: `validated_baseline`.** the elevation baseline's mean AUC 0.782 over 20 events reaches 0.70 and the candidate (0.583) does not beat it.

## Evidence

- Reference: Global Flood Database v1 (Tellman et al. 2021, Nature), MODIS, 250 m, CC BY-NC 4.0.
- 41 candidate records; 32 qualifying events; 20 used (cap 20, seeded shuffle with seed 20261203).
- Locked at `flood-final-lock` (129c86b969c7), before any score; scored once at 129c86b969c7.
- 2 pairs of same-source records lie within 7 days and 500 km of each other. The plan joins only different sources, so they count as separate events.
- Excluded, with the number of records:
  - required pre-event input not available: swe_loss_m: 4
  - development registry: overlaps or within 1 km: 4
  - fewer than 50 flooded or 50 dry cells: 1

## Method

- Method: s = -z(HAND) + z(ERA5-Land snow-water-equivalent loss upstream in the 14 days before the event).
- Baseline: minus elevation.
- Score per event: rank AUC of flooded against dry cells, over the event's pooled boxes, on cells where both the method and the baseline have every input. Permanent water and ocean are left out. Pass: mean AUC of at least 0.70 over at least 2 events with at least 50 flooded and 50 dry cells each. The higher mean ships.
- What ships: plain elevation.

## Results

| event | flooded cells | dry cells | method AUC | baseline AUC |
|---|---|---|---|---|
| gfd_2007 | 2224 | 3634 | 0.511 | 0.952 |
| gfd_2187 | 1453 | 4855 | 0.539 | 0.847 |
| gfd_2191 | 2271 | 2599 | 0.423 | 0.916 |
| gfd_2193 | 1503 | 4820 | 0.573 | 0.852 |
| gfd_2198 | 340 | 5290 | 0.660 | 0.877 |
| gfd_2209 | 3403 | 2701 | 0.602 | 0.944 |
| gfd_2214 | 3899 | 2498 | 0.668 | 0.638 |
| gfd_2428 | 916 | 5054 | 0.434 | 0.338 |
| gfd_2462 | 5294 | 1105 | 0.598 | 0.348 |
| gfd_2817 | 2080 | 3791 | 0.623 | 0.959 |
| gfd_2832 | 1894 | 3810 | 0.673 | 0.968 |
| gfd_2839 | 4086 | 1183 | 0.455 | 0.650 |
| gfd_2852 | 2988 | 1707 | 0.464 | 0.685 |
| gfd_3075 | 4276 | 786 | 0.713 | 0.936 |
| gfd_3268 | 1097 | 4210 | 0.599 | 0.892 |
| gfd_3630 | 1331 | 3106 | 0.465 | 0.861 |
| gfd_3916 | 2065 | 4230 | 0.769 | 0.994 |
| gfd_4242 | 3045 | 3180 | 0.619 | 0.730 |
| gfd_4358 | 4254 | 1790 | 0.642 | 0.725 |
| gfd_4465 | 4296 | 1986 | 0.636 | 0.534 |
| **mean** | | | **0.583** | **0.782** |

Spread over events (not a pass criterion): method 0.423 to 0.769, baseline 0.338 to 0.994; the method is ahead in 4 of 20 events.

One figure per box in `figures/`. Grey is not scored.

## Limits

- The result holds for ranking cells inside boxes around past mapped floods. It isn't a probability, a depth, a forecast, or evidence that any place is safe.
- MODIS maps miss floods under cloud or trees, short floods and narrow ones, at 250 m.

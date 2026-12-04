# M1 River

**Outcome: `validated_baseline`.** the elevation baseline's mean AUC 0.823 over 20 events reaches 0.70 and the candidate (0.804) does not beat it.

## Evidence

- Reference: Global Flood Database v1 (Tellman et al. 2021, Nature), MODIS, 250 m, CC BY-NC 4.0.
- 662 candidate records; 605 qualifying events; 20 used (cap 20, seeded shuffle with seed 20261203).
- Locked at `flood-final-lock` (129c86b969c7), before any score; scored once at 129c86b969c7.
- 93 pairs of same-source records lie within 7 days and 500 km of each other. The plan joins only different sources, so they count as separate events.
- Excluded, with the number of records:
  - development registry: overlaps or within 1 km: 35
  - fewer than 50 flooded or 50 dry cells: 19
  - fewer than 50 flooded or 50 dry cells with every required input: 2
  - no flooded cell outside permanent water: 1

## Method

- Method: s = -(z(HAND) + z(elevation)) / 2, z-scored within the box.
- Baseline: minus elevation.
- Score per event: rank AUC of flooded against dry cells, over the event's pooled boxes, on cells where both the method and the baseline have every input. Permanent water and ocean are left out. Pass: mean AUC of at least 0.70 over at least 2 events with at least 50 flooded and 50 dry cells each. The higher mean ships.
- What ships: plain elevation.

## Results

| event | flooded cells | dry cells | method AUC | baseline AUC |
|---|---|---|---|---|
| gfd_1586 | 515 | 5883 | 0.851 | 0.903 |
| gfd_1793 | 1648 | 4454 | 0.786 | 0.853 |
| gfd_1885 | 2013 | 2443 | 0.987 | 0.914 |
| gfd_2070 | 5231 | 857 | 0.832 | 0.843 |
| gfd_2090 | 146 | 3025 | 0.947 | 0.991 |
| gfd_2115 | 2722 | 3233 | 0.645 | 0.589 |
| gfd_2148 | 2879 | 3235 | 0.899 | 0.930 |
| gfd_2320 | 4063 | 2020 | 0.810 | 0.914 |
| gfd_2332 | 4263 | 787 | 0.676 | 0.623 |
| gfd_2368 | 3914 | 2485 | 0.643 | 0.621 |
| gfd_2515 | 854 | 2772 | 0.954 | 0.953 |
| gfd_2641 | 77 | 6323 | 0.443 | 0.428 |
| gfd_2689 | 1492 | 4905 | 0.785 | 0.868 |
| gfd_2890 | 359 | 3179 | 0.909 | 0.950 |
| gfd_3122 | 5140 | 969 | 0.601 | 0.667 |
| gfd_3171 | 2049 | 4349 | 0.981 | 0.971 |
| gfd_3212 | 4743 | 1247 | 0.905 | 0.942 |
| gfd_3637 | 845 | 2838 | 0.762 | 0.871 |
| gfd_3673 | 1913 | 3594 | 0.963 | 0.977 |
| gfd_3910 | 3185 | 3084 | 0.708 | 0.659 |
| **mean** | | | **0.804** | **0.823** |

Spread over events (not a pass criterion): method 0.443 to 0.987, baseline 0.428 to 0.991; the method is ahead in 8 of 20 events.

One figure per box in `figures/`. Grey is not scored.

## Limits

- The result holds for ranking cells inside boxes around past mapped floods. It isn't a probability, a depth, a forecast, or evidence that any place is safe.
- MODIS maps miss floods under cloud or trees, short floods and narrow ones, at 250 m.

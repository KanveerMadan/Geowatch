# M2 Rain / pluvial

**Outcome: `validated_baseline`.** the elevation baseline's mean AUC 0.717 over 3 events reaches 0.70 and the candidate (0.636) does not beat it.

## Evidence

- Reference: Copernicus EMS Rapid Mapping public vector products, free with attribution.
- 43 candidate records; 3 qualifying events; 3 used (cap 20, seeded shuffle with seed 20261203).
- Locked at `flood-final-lock` (129c86b969c7), before any score; scored once at 129c86b969c7.
- 0 pairs of same-source records lie within 7 days and 500 km of each other. The plan joins only different sources, so they count as separate events.
- Excluded, with the number of records:
  - box less than 30% built-up: 18
  - development registry: overlaps or within 1 km: 15
  - no observed flood polygon in a public DEL or GRA product: 7

## Method

- Method: s = z(sink depth) + z(log upstream area) + z(IMERG 72 h event rain).
- Baseline: minus elevation.
- Score per event: rank AUC of flooded against dry cells, over the event's pooled boxes, on cells where both the method and the baseline have every input. Permanent water and ocean are left out. Pass: mean AUC of at least 0.70 over at least 2 events with at least 50 flooded and 50 dry cells each. The higher mean ships.
- What ships: plain elevation.

## Results

| event | flooded cells | dry cells | method AUC | baseline AUC |
|---|---|---|---|---|
| ems_emsr721 | 205 | 27579 | 0.849 | 0.801 |
| ems_emsr754 | 13403 | 35587 | 0.556 | 0.634 |
| ems_emsr843 | 111 | 51743 | 0.503 | 0.717 |
| **mean** | | | **0.636** | **0.717** |

Spread over events (not a pass criterion): method 0.503 to 0.849, baseline 0.634 to 0.801; the method is ahead in 1 of 3 events.

One figure per box in `figures/`. Grey is not scored.

## Limits

- The result holds for ranking cells inside boxes around past mapped floods. It isn't a probability, a depth, a forecast, or evidence that any place is safe.

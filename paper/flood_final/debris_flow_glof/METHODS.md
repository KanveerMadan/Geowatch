# M6 Glacial lake outburst (scenario)

**Outcome: `validated`.** mean IoU 0.416 over 2 events and at least 70% of samples captured in each.

## Evidence

- Reference: Schmidt, Nuesser, Baghel & Dame 2020, Natural Hazards 104, Fig. 11; UNITAR-UNOSAT LS20240818NPL, PlanetScope, 17 August 2024.
- 4 candidate records; 2 qualifying events; 2 used (cap 20, seeded shuffle with seed 20261203).
- Locked at `flood-final-lock` (129c86b969c7), before any score; scored once at 129c86b969c7.
- Excluded, with the number of records:
  - no public reference footprint: the mapped extent is in a restricted archive; the open paper prints a flow-path line only: 1
  - no public observed footprint: the open paper maps modelled flow only: 1

## Method

- Method: LAHARZ section A = 0.05 V^(2/3) on the steepest-descent path from the lake outlet (FABDEM, 30 m).
- No baseline. Pass: mean IoU of at least 0.30 and at least 70 % of the corridor samples (every 250 m along the reference's centreline, plus OpenStreetMap settlements inside it) captured in each event.
- This validates a scenario screen only: no forecast or depth.
- Dropped for want of a public observed footprint: South Lhonak 2023, Gongbatongsha 2016.
- Thame's lake volume is area-volume scaling (Huggel et al. 2002); Gya's is GLOF v4.2's published value.
- Corridor cells not connected to the path (8-neighbour): 255 of 2,156 in Gya, 116 of 1,704 in Thame. None flooded. This was found after scoring and the method was not changed.

## Results

| event | IoU | samples captured | samples |
|---|---|---|---|
| gya_2014 | 0.288 | 81% | 37 |
| thame_2024 | 0.544 | 85% | 39 |
| **mean** | **0.416** | | |

One figure per box in `figures/`. Grey is not scored.

## Limits

- The result holds for ranking cells inside boxes around past mapped floods. It isn't a probability, a depth, a forecast, or evidence that any place is safe.

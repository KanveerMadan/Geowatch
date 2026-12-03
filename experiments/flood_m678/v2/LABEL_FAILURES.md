# Why the DEV labels fail, and a proposed fix (2026-12-03; proposal, nothing changed yet)

Evidence: saved label rasters only. No Earth Engine, terrain or model score was used. Six pictures stand (`label_qa_visual.csv`); three others drew the wrong sensor and will be redone, so the earlier "5 of 9 not plausible" is now **4 of 6 not plausible, 2 doubtful** (two of the four are one failure listed twice).

## What goes wrong, over the 184 usable labels (groups overlap)
| symptom | labels | reading |
|---|---:|---|
| most flooded cells come from radar | 112 | part A said 40 "radar-only"; that counted all scored cells and understated it |
| of those, the label also has optical cells | 75 | radar fills wherever optical is not decisive |
| no flooded patch reaches 50 cells | 88 | the 50-cell floor adds up unconnected specks |
| at least half the flood is in patches under 5 cells | 56 | speckle-like |
| median time from crest over 24 h | 89 (all snowmelt) | the peak was not seen |
| at least half within 60 m of permanent water | 67 | shorelines and lakes, or a real river flood: not proof by itself |
| at least half within 60 m of unobserved cells | 19 | cloud, shadow and gap edges |
| flood from a Landsat-7 scene | 24 | striped gaps and cloud edges |

## Causes
1. **Misread radar (largest group by count; not proven per label).** Optical "dry" needs clear, non-green land. Green land that optical sees clearly as not water becomes "ambiguous", and radar may then call it flooded. Georgia: optical gave 0 flooded cells at 16.2 h; radar gave 446 at 23.6 h, 87 % in patches under 5 cells.
   Its kappa of 0.0 is uninformative: optical had no flooded class, so kappa is 0 by construction. "No better than chance" was wrong.
2. **Existing water.** Virginia: the cells lie on arms of a lake. Permanent water needs 80 % JRC occurrence, or a water view in the 60 days before. A seasonal or partly vegetated shore passes both tests.
3. **Cloud and shadow edges.** 05AC003 and 10EA003. Cloud masks are used without a buffer.
4. **Timing.** For M7, no image is provably before the incident day. But Georgia's and Virginia's optical images are late morning on the day itself, and the hour of failure is unknown. A dam's image window can also start up to 36 h before the incident day. Wrong dates are possible, not shown.
5. **The floor is too weak.** 50 cells anywhere in 8 x 8 km is easy to reach by error.

Not a sample of all 184: 6 pictures, one reviewer, not fully blind.

## Proposed labeller fix (to be tested on DEV, then frozen before any reserve access)
1. **Optical veto:** radar may not add flood where a clear optical view in the window saw no water, unless the radar image is later. Store "seen, not water" separately from "ambiguous".
2. **Null-date test (main test):** run the same labeller at the same place and season in years without the event. A label counts only if its flooded area clearly exceeds the null years'. This measures false flood directly and needs no model.
3. **Connected patches:** the floor counts cells in connected patches. The patch size is set from the null dates.
4. **Ordinary water:** mask cells that are water in the same season of other years, not only JRC >= 80 %.
5. **Cloud and shadow buffer,** and no label from one Landsat-7 gap scene alone.
6. **M7 timing:** when only the day is known, use images from the end of that local day, as for levees. This needs an owner-approved amendment, because it changes a sealed window; sealed assignments stay.
7. **Second reviewer** for a seeded picture sample, drawn from the sensor that made the flood.

Thresholds are set on null dates, never on AUC. No label is dropped for disagreeing with a method.
Cost: items 1-5 need the labels rebuilt in Earth Engine, so not before round 3 is scored. All DEV AUCs so far, including the corridor's, rest on the present labels.

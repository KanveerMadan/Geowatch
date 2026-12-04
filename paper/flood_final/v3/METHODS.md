# Flood v3: methods (FLOOD_V3_PLAN.md)

**Outcomes.** M9 Compound `unavailable` (1 qualifying event, 2 needed); M8 Ice jam `validated_baseline` (plain elevation 0.796 vs the jam-site method 0.779, mean AUC over 4 floods); M7 Dam / embankment breach `unavailable` (no candidate had both an allowed published footprint and a published released volume). Each type was scored once against the tag `flood-v3-lock`; the records are `*/record.json` and the event lists `*/manifest.json`.

**M8 Ice jam method.** On the Global Flood Database's 20 km box at 250 m: `z(−elevation) + z(jam-site score)`, both z-scored over the box's scored cells. The jam-site score of a cell within 2 km of a MERIT Hydro channel (upstream area ≥ 10 km²) is the largest value, within 5 km downstream of its nearest channel cell, of max(bend, narrowing): bend = the turning angle between the channel 1 km upstream and 1 km downstream (0–180°, divided by 180); narrowing = 1 − width 1 km downstream / width here (MERIT Hydro width). Cells farther than 2 km score 0. It is computed on an 83 m grid with an 8 km margin (`validation/v3/methods.py`). Nothing is fitted. The baseline is plain elevation (FABDEM).

**Evidence.** Global Flood Database v1 (Tellman et al. 2021, CC BY-NC 4.0), the four events whose Dartmouth Flood Observatory cause says ice jam: USA 2003, China 2008, Canada 2008, Russia 2008, each its own 7-day / 500 km cluster, none near a v1/v2 event or the development registry. No EMS activation is an ice-jam activation by its own text.

**What the figures show.** `ice_jam/figures/<event>.png`: the real flood (blue flooded, tan dry), the jam-site method, plain elevation and the jam-site score (percentile within the box). Every AUC and every jam-site file hash is recomputed and checked against `record.json`. The jam-site score marks whole zones around the channel with the value of their nearest reach, so where a bend or narrowing sits away from the mapped flood it lifts dry ground; the method beat elevation on one flood (China 2008) and lost on three.

**Data licences.** FABDEM v1-2 (CC BY-NC-SA 4.0), MERIT Hydro (CC BY-NC 4.0 / ODbL), JRC Global Surface Water (free, attribution), GFD v1 (CC BY-NC 4.0).

**Limits.** A `validated_baseline` outcome means plain elevation separates flooded from dry cells in mapped boxes of past ice-jam floods (4 floods, 3 from 2008). It is not a forecast, a probability, a depth, or a statement that a place is safe or suitable for building. In the app the ice-jam line shows the same elevation ranking as the snowmelt map.

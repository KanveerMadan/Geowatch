"""
Every fixed number and rule of FLOOD_V3_PLAN.md, in one file.

Hashed by the v3 lock (validation/v3/lock.json). Nothing here changes after the tag `flood-v3-lock`. Where the plan
leaves a detail open, the choice made before the lock (and before any v3 label was read) is written here with the
word CHOICE.
"""
from __future__ import annotations

import os

from validation import protocol as P1
from validation.v2 import protocol as P2

TYPES = ("compound", "ice_jam", "embankment_dam_breach")          # §2 order: M9, M8 ice jam, M7
NAMES = {"compound": "M9 Compound", "ice_jam": "M8 Ice jam", "embankment_dam_breach": "M7 Dam / embankment breach"}

SEED = 20261205
CAP_M9 = 20                    # §3: up to 20 test clusters
MEAN_AUC_MIN = P1.MEAN_AUC_MIN
MIN_EVENTS = P1.MIN_EVENTS     # >= 2 independent clusters
MIN_FLOODED = P1.MIN_FLOODED
MEAN_IOU_MIN = P1.MEAN_IOU_MIN
CAPTURE_MIN = P1.CAPTURE_MIN
JOIN_DAYS, JOIN_KM = 7, 500.0  # rule 5: any source
TEST_GAP_KM = 1.0              # rule 5
ICE_TRAIN_MIN_CLUSTERS = 6     # §4 split
LAMBDAS = P2.LAMBDAS

# ── M9 Compound (§3) ───────────────────────────────────────────────────
# What each component cause group ships at flood-v3-lock, read from the v1 and v2 records (results/, results_v2/).
# CHOICE: the plan's components are the v1 cause groups (validation/protocol.py KEYWORDS); "rain" (heavy rain,
# monsoon) is v1's river group.
SHIPS = {"coastal": "coastal_m5",        # results/coastal.json validated: connected ground below the event sea level
         "fluvial": "river_v2",          # results_v2/fluvial.json validated: the frozen v2 river model
         "flash_flood": "elevation",     # results/flash_flood.json + results_v2: validated_baseline
         "snowmelt": "elevation",        # results/snowmelt.json + results_v2: validated_baseline
         "dam_breach": None}             # results/embankment_dam_breach.json: unavailable (a scenario type)
SHIPS_RECORDS = {"coastal": ["results/coastal.json"], "fluvial": ["results/fluvial.json", "results_v2/fluvial.json"],
                 "flash_flood": ["results/flash_flood.json", "results_v2/flash_flood.json"],
                 "snowmelt": ["results/snowmelt.json", "results_v2/snowmelt.json"],
                 "dam_breach": ["results/embankment_dam_breach.json"]}
# CHOICE: a component that ships no classification method (dam breach: M7 is unavailable and is a scenario) leaves
# "the average of the z-scores of the methods each component ships" undefined, so the event's candidate is missing
# and the event is excluded (rule 7). Averaging only the other components would be a different method.
# CHOICE: the river component is the v2 model as v2 evaluated it: its feature 7 is Dynamic World built-up share in
# the event year, which exists only from 2015 (FLOOD_V2_PLAN.md §6). An event with a river component before 2015 has
# a missing input and is excluded (rule 7). Decided from dates alone.
DW_FIRST_YEAR = P2.DW_FIRST_YEAR

# ── M8 Ice jam (§4) ────────────────────────────────────────────────────
ICE_KEYWORD = "ice"            # GFD dfo_main_cause, case-insensitive
# CHOICE: an EMS activation is an ice-jam activation when its event type, name or reason says "ice jam", "ice-jam",
# "ice break" or "ice blockage" (the EMS event-type list has no ice-jam value; v1's M2 text rule, same fields).
EMS_ICE_TEXT = ("ice jam", "ice-jam", "ice break", "ice blockage", "icejam")
# Jam-site score. CHOICE details the plan leaves open, fixed here:
JAM_DOWNSTREAM_M = 5000.0      # plan: within 5 km downstream
JAM_NEAR_M = 2000.0            # plan: for cells within 2 km of the channel; 0 elsewhere
CHANNEL_KM2 = P2.CHANNEL_KM2   # CHOICE: the river line = MERIT Hydro cells with upstream area >= 10 km2 (v2's channel)
JAM_FINE = 3                   # CHOICE: computed on a fine grid of 250/3 = 83.3 m (MERIT is 3 arc-seconds)
JAM_MARGIN_M = 8000.0          # CHOICE: the box plus 8 km, so 5 km downstream + 2 km to the channel stay inside
BEND_ARM_M = 1000.0            # CHOICE: bend at a channel cell = the turning angle (0-180 deg, /180) between the
                               # path 1 km upstream (largest-inflow branch) and 1 km downstream of it
# CHOICE: narrowing at a channel cell = max(0, 1 - w(1 km downstream) / w(here)) on MERIT Hydro width (wth > 0 at
# both, else 0). Site value = max(bend, narrowing), both in [0, 1]. Downstream = the 8-neighbour with the largest
# upstream area above the cell's own (MERIT upa on the fine grid), so no D8 code is reprojected.
# The cell's value is read at its centre fine cell.

# ── M7 Dam breach (§5) ─────────────────────────────────────────────────
# Water reservoirs: volume-limited spread on FABDEM 30 m along the steepest-descent path from the breach cell; the
# reach water level is v1's (methods/embankment_dam_breach.py: Froehlich peak flow, rating inversion per 1 km reach).
# CHOICE: "height above the breach water path" is height above the nearest path cell (as v1's corridor); cells are
# added in rising order of that height (ties: nearer the breach first) while it is below the reach's stage; each
# holds cell area x (stage - height); adding stops at the first cell that brings the total to the released volume.
# Tailings: v1's M6 LAHARZ corridor (methods/debris_flow_glof.py, C = 0.05) with the published released volume.
SCENARIO_CELL_M = 30.0

# Paths
ROOT = P1.ROOT
CACHE = os.path.expanduser("~/.cache/geowatch/validation_v3")
MANIFESTS = os.path.join(ROOT, "data", "validation", "manifests_v3")
RESULTS = os.path.join(ROOT, "results_v3")
FOOT = os.path.join(ROOT, "data", "validation", "footprints_v3")

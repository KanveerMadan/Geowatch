"""
Every fixed number and rule of FLOOD_FINAL_PLAN.md, in one file.

This file is hashed by the lock (validation/lock.json). Nothing in it changes
after the tag `flood-final-lock`. Where the plan leaves a detail open, the
choice made before the lock is written here with the word CHOICE.
"""
from __future__ import annotations

import os

SEED = 20261203
CAP = 20                        # events per type
MEAN_AUC_MIN = 0.70
MIN_EVENTS = 2
MIN_FLOODED = MIN_DRY = 50      # cells per event
MEAN_IOU_MIN = 0.30             # scenario types
CAPTURE_MIN = 0.70              # of the reference corridor samples, in each event
JOIN_DAYS, JOIN_KM = 7, 500.0   # records from different sources -> one event
REGISTRY_KM = 1.0
BUILT_MIN = 0.30                # M2: Dynamic World built share of the box
GFD_SIDE_M, GFD_CELL_M = 20000, 250
EMS_SIDE_M, EMS_CELL_M = 8000, 30
CLEAR_PERC_MIN = 0.5            # GFD stores the share 0-1
JRC_PERMANENT_PCT = 80.0        # EMS/FloodNet boxes; the repository's permanent-water threshold (susceptibility/)
EMS_FROM = "2022"
SAMPLE_M = 250.0                # corridor sample spacing

# §3a.1: case-insensitive keyword match. More than one group = ambiguous = excluded.
KEYWORDS = {
    "coastal": ("tropical", "cyclone", "hurricane", "typhoon", "surge", "tidal"),
    "dam_breach": ("dam", "levee"),
    "snowmelt": ("snow",),
    "flash_flood": ("torrential", "flash"),
    "fluvial": ("heavy rain", "monsoon"),
}
# §3a.2. CHOICE: the EMS event-type vocabulary has no rain or urban value, so an activation is a
# heavy-rain or urban one when its own event type, name or reason says so.
M2_KEYWORDS = ("heavy rain", "urban")

CLASSIFICATION = ("waterlogging", "fluvial", "coastal", "flash_flood", "snowmelt", "pluvial")
SCENARIO = ("embankment_dam_breach", "debris_flow_glof")
ORDER = ("waterlogging", "fluvial", "coastal", "flash_flood", "snowmelt", "pluvial",
         "embankment_dam_breach", "debris_flow_glof")     # §5 step 3: M3 M1 M5 M4 M8 M2 M7 M6

CACHE = os.path.expanduser("~/.cache/geowatch/validation")
CHIPS = os.path.join(CACHE, "chips")
LABELS = os.path.join(CACHE, "labels")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MANIFESTS = os.path.join(ROOT, "data", "validation", "manifests")
RESULTS = os.path.join(ROOT, "results")

# Datasets (Earth Engine ids unless stated).
GFD = "GLOBAL_FLOOD_DB/MODIS_EVENTS/V1"
GFD_BUCKET = "https://storage.googleapis.com/gfd_v1_4"     # the same release, one zip per event
FABDEM = "projects/sat-io/open-datasets/FABDEM"
MERIT = "MERIT/Hydro/v1_0_1"
HS_DIR, HS_ACC = "WWF/HydroSHEDS/15DIR", "WWF/HydroSHEDS/15ACC"
IMERG = "NASA/GPM_L3/IMERG_V07"
ERA5L = "ECMWF/ERA5_LAND/DAILY_AGGR"
DW = "GOOGLE/DYNAMICWORLD/V1"
JRC = "JRC/GSW1_4/GlobalSurfaceWater"


def groups_of(text: str) -> list:
    t = (text or "").lower()
    return [g for g, kws in KEYWORDS.items() if any(k in t for k in kws)]


def cause_group(text: str):
    """(group, reason). group is None when nothing or more than one group matches."""
    g = groups_of(text)
    if not g:
        return None, "cause matches no group"
    if len(g) > 1:
        return None, f"ambiguous cause: {', '.join(g)}"
    return g[0], None

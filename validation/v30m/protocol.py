"""
Every fixed number and rule of FLOOD_30M_PLAN.md, in one file.

Hashed by the 30 m lock (validation/v30m/lock.json). Nothing here changes after the tag `flood-30m-lock`. Where the
plan leaves a detail open, the choice made before the lock (and before any 30 m label was read) is written here with
the word CHOICE. v1-v3 code is imported, never edited.
"""
from __future__ import annotations

import os

from validation import protocol as P1
from validation.v2 import protocol as P2
from validation.v21 import protocol as P21
from validation.v3 import protocol as P3

# §5 step 5 order. Glacial lake keeps its v1 result (no retest).
TYPES = ("fluvial", "waterlogging", "coastal", "flash_flood", "pluvial", "snowmelt", "ice_jam", "compound",
         "embankment_dam_breach")
NAMES = {"fluvial": "M1 River", "pluvial": "M2 Rain / pluvial", "waterlogging": "M3 Waterlogging",
         "flash_flood": "M4 Flash", "coastal": "M5 Coastal", "snowmelt": "M8 Snowmelt", "ice_jam": "M8 Ice jam",
         "compound": "M9 Compound", "embankment_dam_breach": "M7 Dam / embankment breach (scenario)",
         "debris_flow_glof": "M6 Glacial lake outburst (scenario)"}
TRAINED = ("fluvial", "pluvial", "flash_flood", "snowmelt", "ice_jam")     # §4 table: trained correction

SEED = 20261205
MEAN_AUC_MIN = P1.MEAN_AUC_MIN          # 0.70
MIN_CLUSTERS = 2                        # >= 2 test clusters
TRAIN_MIN_CLUSTERS = 6                  # >= 6 clusters: half test (rounded up), half training
JOIN_DAYS, JOIN_KM = 7, 500.0           # §3 clusters: any sources
TEST_GAP_KM = 1.0                       # §3: nothing within 1 km of a training box
REGISTRY_KM = P1.REGISTRY_KM            # 1 km, as v1 §3a.4

# §2 the box. CHOICE: the 30 m grid is a UTM grid of 30 m cells (FABDEM is read onto it, as v1's 30 m EMS boxes);
# a 2 km box is round(2000 / 30) = 67 cells a side (2.01 km, 4,489 cells), the same rounding as v1's box_grid.
CELL_M = 30.0
BOX_CELLS = 67
BOX_SIDE_M = CELL_M * BOX_CELLS
MIN_FLOODED = MIN_DRY = 50              # cells per box
MIN_OBSERVED_LAND = 0.60                # share of the box's cells
MAX_PERM_WATER = 0.50                   # share of the box's cells
MAX_BOXES = 10                          # per event (cluster)
# CHOICE: labels are rasterised on a 5 x 5 sub-grid (6 m) of each 30 m cell; a cell is flooded (and observed) when
# at least half of its sub-cells are (§3: ">= 50% of its area").
SUB = 5
COVER_MIN = 0.5
# CHOICE: permanent water = JRC Global Surface Water occurrence >= 80 % (v1's rule for 30 m EMS boxes,
# validation/protocol.py JRC_PERMANENT_PCT), plus, for the pre-2022 EMS layout, the owner's permanent-water polygons,
# plus, for Kuro Siwo, its own permanent-water (hydro) layer. A permanent-water cell is neither flooded nor dry.
JRC_PERMANENT_PCT = P1.JRC_PERMANENT_PCT
# CHOICE: "observed land" = observed in the label, on land (MERIT Hydro land mask, as v1's terrain layer) and not
# permanent water. "Observed dry" = observed land and not flooded.

# §3 type assignment: v1's keyword groups (validation/protocol.py KEYWORDS) on the EMS event type
# ("<category>: <subcategory>", as v1 built it) or the source's cause field. More than one group -> compound.
KEYWORDS = P1.KEYWORDS
GROUP_TYPE = {"coastal": "coastal", "dam_breach": "embankment_dam_breach", "snowmelt": "snowmelt",
              "flash_flood": "flash_flood", "fluvial": "fluvial"}
# CHOICE: ice jam (not a v1 group) uses v3's rule for EMS: the event type, name or reason says ice jam
# (validation/v3/protocol.py EMS_ICE_TEXT).
ICE_TEXT = P3.EMS_ICE_TEXT
# Rain = v1's M2 rule: the event type, name or reason says "heavy rain" or "urban" (validation/protocol.py
# M2_KEYWORDS), and the box is >= 30 % built-up (GHSL, the plan). CHOICE: for such an event only its boxes that are
# >= 30 % built-up are rain boxes; if it has at least one, the event is rain (v1: "such an event goes to M2 and not to
# river or flash"); if it has none it keeps its event-type group.
M2_KEYWORDS = P1.M2_KEYWORDS
BUILT_MIN = 0.30
GHSL, GHSL_CELL_M2, ghsl_epoch = P21.GHSL, P21.GHSL_CELL_M2, P21.ghsl_epoch
# CHOICE: the EMS event type is the dashboard record's "<category>: <subCategory>" where that record is public now or
# was cached by v1 (validation/ems.py); otherwise the public page's "Event type" (no subcategory; the public pages
# show none for any activation).

# §3 sources, in the plan's order; CHOICE: where two sources label the same ground in one cluster, a later source's
# box that overlaps an earlier source's counting box is dropped (one label per place).
SOURCES = ("Copernicus EMS", "Sen1Floods11", "Kuro Siwo", "GFM", "Sentinel-1 v3 labeller", "FloodNet",
           "Published footprint")
EMS_FROM_YEAR = 2012                     # the first Rapid Mapping activations in the public list
EMS_CATEGORIES = ("flood", "storm")      # v1: category Flood or Storm; CHOICE: Rapid Mapping (EMSR) only
# 2022+ layout (owner's decision B+): v1's rule unchanged.
EMS_FLOODED_NEW = ("Flooded area", "Flood trace")
# Pre-2022 layout (crisis_information_poly), the owner's rule (FLOOD_30M_PLAN.md §8), fixed before any test event was
# read. EXTRA_FLOOD_VALUES: exact values added after the development-only check (empty unless recorded in §8).
OLD_FIELDS = ("subtype", "interpret", "water_type")
OLD_FLOOD_WORDS = ("flood", "inundat")
OLD_NOT_FLOOD_WORDS = ("trace", "potential", "risk", "previous", "normal", "permanent")
OLD_PERM_WORDS = ("permanent", "normal", "reference")
OLD_EXTRA_FLOOD_VALUES = ()
# v1's product rule: per AOI the first delineation product (lowest monitoring number), a grading product where there
# is no delineation, that has a flood layer. CHOICE (pre-2022): a product's map sheets (Overview, Detail01, ...) are
# one product; their polygons are joined.

# Exclusions (§3). CHOICE: an event is "used" in rounds 1-3 when it is a development-registry unit or a reference
# label was built for it in rounds 2-3 (round-3 reference, table and GFM label caches); in v1-v3 when a manifest gives
# it the status used, train or test.
ROUND3_USED_DIRS = ("~/.cache/geowatch/flood_refs", "~/.cache/geowatch/flood_round3/big",
                    "~/.cache/geowatch/flood_round3/gfm")
USED_STATUSES = ("used", "train", "test")
# Events already used in v1-v3 may join training (§4): CHOICE not taken; training is the 30 m harvest's own clusters.

# §4 methods
LAMBDAS = P2.LAMBDAS
LGBM = dict(P2.LGBM)                    # v2's settings; seed stays v2's (the plan: "the same as v2")
MONOTONE = P2.MONOTONE
FEATURES = {
    "common": ["hand_min", "hand_mean", "chan_dist_m", "log_upa", "slope_mean", "relief_m", "past_water", "clay",
               "built"],
    "flash_flood": ["stream_power"],
    "snowmelt": ["swe_loss_m"],
    "ice_jam": ["jam_site"],
    "pluvial": ["sink_depth_m", "log_flowacc"],
}
CHANNEL_KM2 = P2.CHANNEL_KM2
WINDOW_MARGIN_M = P2.WINDOW_MARGIN_M
JRC_FIRST_YEAR, JRC_MIN_MONTHS = P2.JRC_FIRST_YEAR, P2.JRC_MIN_MONTHS
JRC_LAST_YEAR = 2025                    # CHOICE: JRC/GSW1_4/MonthlyHistory's last year is checked when read
# CHOICE: lambda's cross-validation scores each held-out event as the plan scores events: the mean of its per-box
# AUCs. A box is scored when >= 50 flooded and >= 50 dry cells have every input (else it is unavailable); an event
# with no scored box is unavailable.
BOOTSTRAP_N = P2.BOOTSTRAP_N
# CHOICE (report only): a box is "hilly" when its FABDEM relief (max - min over the box) is at least 30 m.
HILLY_RELIEF_M = 30.0

# Product check
PRODUCT_AREA_KM2 = 4.0
PRODUCT_MAX_MB = 400.0
JOB_CAP_S = 900.0

ROOT = P1.ROOT
CACHE = os.path.expanduser("~/.cache/geowatch/validation_30m")
LABELS = os.path.join(CACHE, "labels")
FEAT_DIR = os.path.join(CACHE, "features")
MANIFESTS = os.path.join(ROOT, "data", "validation", "manifests_30m")
MODELS = os.path.join(ROOT, "validation", "v30m", "models")
RESULTS = os.path.join(ROOT, "results_30m")


def features(ty):
    return FEATURES["common"] + FEATURES.get(ty, [])


def groups_of(text):
    return P1.groups_of(text)

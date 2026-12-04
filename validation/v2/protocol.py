"""
Every fixed number and rule of FLOOD_V2_PLAN.md, in one file.

Hashed by the v2 lock (validation/v2/lock.json). Nothing here changes after the tag `flood-v2-lock`. Where the plan
leaves a detail open, the choice made before the lock is written here with the word CHOICE.
"""
from __future__ import annotations

import os

from validation import protocol as P1

TYPES = ("fluvial", "flash_flood", "snowmelt", "pluvial")          # M1, M4, M8, M2
SCORE_ORDER = ("fluvial", "flash_flood", "snowmelt", "pluvial")    # §4 step 5: M1, M4, M8, M2
NAMES = {"fluvial": "M1 River", "flash_flood": "M4 Flash", "snowmelt": "M8 Snowmelt", "pluvial": "M2 Rain / pluvial"}

SEED = 20261204
N_TEST = 20                    # test clusters per type
JOIN_DAYS, JOIN_KM = 7, 500.0  # §2.1: any two events, whatever their source
TEST_GAP_KM = 1.0              # §2.2: every test box at least this far from every training box
MEAN_AUC_MIN = P1.MEAN_AUC_MIN
MIN_EVENTS = P1.MIN_EVENTS
MIN_FLOODED = P1.MIN_FLOODED
M2_V1_TRAIN = 3                # §2.4

LAMBDAS = (0.0, 0.25, 0.5, 1.0, 2.0)
# §3 fixed settings, in LightGBM's native names (min_data_in_leaf, feature_fraction as the plan writes them)
LGBM = {"objective": "binary", "num_iterations": 300, "learning_rate": 0.05, "num_leaves": 31,
        "min_data_in_leaf": 200, "feature_fraction": 0.8, "seed": SEED,
        # CHOICE: reproducible runs; no bagging (the plan names none)
        "deterministic": True, "force_row_wise": True, "num_threads": 4, "verbose": -1}
BOOTSTRAP_N = 10000            # §4 step 5, reporting only

# Product check (§3)
PRODUCT_AREA_KM2 = 4.0
PRODUCT_MAX_MB = 400.0

# CHOICE (rule 5 applied to feature 7): Dynamic World "the event year" exists only from 2015 (the collection starts
# 2015-06-27). An event whose year is before 2015 has no value for a required feature, so it is unavailable. This is
# decided from the event date alone, before any v2 data is read.
DW_FIRST_YEAR = 2015
JRC_FIRST_YEAR, JRC_LAST_YEAR = 1984, 2021   # JRC/GSW1_4/MonthlyHistory
# CHOICE: the past-water fraction needs at least this many observed months for a cell; fewer = missing.
JRC_MIN_MONTHS = 12

# Features (§3). CHOICE where the plan says no aggregation: the area mean over the scoring cell; upstream area is
# the cell maximum, as v1's terrain layer reads it.
CHANNEL_KM2 = 10.0             # MERIT channel: upstream area >= 10 km2 (feature 2); also the HAND drainage (feature 1)
WINDOW_MARGIN_M = 3000         # CHOICE: HAND and channels are computed on the box plus this margin, then cut to the box
FEATURES = {
    "common": ["hand_min", "hand_mean", "chan_dist_m", "log_upa", "slope_mean", "relief_m", "past_water",
               "clay", "built"],
    "flash_flood": ["stream_power"],
    "snowmelt": ["swe_loss_m"],
    "pluvial": ["sink_depth_m", "log_flowacc"],
}
# §3 monotone constraints: HAND down, distance down, past water up
MONOTONE = {"hand_min": -1, "hand_mean": -1, "chan_dist_m": -1, "past_water": 1}

ROOT = P1.ROOT
CACHE = os.path.expanduser("~/.cache/geowatch/validation_v2")
FEAT_DIR = os.path.join(CACHE, "features")
MANIFESTS = os.path.join(ROOT, "data", "validation", "manifests_v2")
MODELS = os.path.join(ROOT, "validation", "v2", "models")
RESULTS = os.path.join(ROOT, "results_v2")

# Datasets (Earth Engine ids)
JRC_MONTHLY = "JRC/GSW1_4/MonthlyHistory"
SOILGRIDS_CLAY = "projects/soilgrids-isric/clay_mean"
CLAY_BANDS = ("clay_0-5cm_mean", "clay_5-15cm_mean", "clay_15-30cm_mean")   # CHOICE: depth-weighted 0-30 cm
CLAY_WEIGHTS = (5.0, 10.0, 15.0)


def features(ty):
    return FEATURES["common"] + FEATURES.get(ty, [])

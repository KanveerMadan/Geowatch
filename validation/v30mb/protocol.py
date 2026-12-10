"""
Every fixed number and rule of FLOOD_30M_B_PLAN.md with amendments 1, 2 and 3, in one file.

Hashed by the part B lock (validation/v30mb/lock.json). Nothing here changes after the tag `flood-30m-b-lock`. Where
the plan leaves a detail open, the choice made before the lock (and before any label was read for typing) is written
here with the word CHOICE. Part A (validation/v30m) and earlier code is imported, never edited.

Precedence: amendment 2, then amendment 1, then the plan.
"""
from __future__ import annotations

import os

from validation.v2 import protocol as P2
from validation.v30m import protocol as PA

# Amendment 2 §1: scope and scoring order.
TYPES = ("fluvial", "coastal", "flash_flood")
NAMES = {"fluvial": "M1 River", "coastal": "M5 Coastal", "flash_flood": "M4 Flash"}
SEED = 20261206

# Plan §3 step 1 keyword groups (title and description, case-insensitive). Two or more groups -> compound.
STEP1 = {
    "flash_flood": ("flash flood", "flash-flood", "torrential"),
    "embankment_dam_breach": ("dam failure", "dam break", "dam burst", "dam collapse", "levee", "embankment breach",
                              "dike breach", "dyke breach", "tailings"),
    "coastal": ("storm surge", "coastal flood", "tidal flood", "surge"),
    "snowmelt": ("snowmelt", "snow melt", "snow-melt"),
    "ice_jam": ("ice jam", "ice-jam", "ice blockage", "break-up"),
    "fluvial": ("river flood", "riverine", "fluvial", "overflow of the river", "river overflow"),
}
NO_FLOOD_TITLE = ("risk of", "threat of", "potential", "preparedness")
# Amendment 1 A2: GLIDE hazard codes that state a cause. FL, TC (and every other code) alone type nothing.
GLIDE_TYPE = {"FF": "flash_flood", "SS": "coastal"}
# CHOICE: a GLIDE record belongs to an event when it shares a country (ISO 3166 alpha-3) with the event and its date
# is within 7 days of the event's dates (the plan's cluster rule), and, where both have coordinates, lies within
# 500 km. ReliefWeb's API needs an approved application name, so the GLIDE codes are read from the GLIDE database's
# public JSON (glidenumber.net), the register ReliefWeb's codes come from.
GLIDE_DAYS, GLIDE_KM = 7, 500.0

# Plan §3 step 3: the physical rule (reads only where the mapped flooding is).
COAST_KM = 5.0
COAST_SHARE = 0.25
STORM_WORDS = ("cyclone", "hurricane", "typhoon", "storm")
RIVER_KM = 2.0
RIVER_UPA_KM2 = 1000.0
RIVER_SHARE = 0.50
# CHOICE: the coastline is Natural Earth's 1:10m coastline (public domain); channels are MERIT Hydro cells with upa
# >= 1,000 km2 read at MERIT's 3 arc-second grid; the event's flooded cells are the flooded cells of all its label
# boxes (part A's tiling); distances are measured in the event's UTM zone.
NE_COAST = "ne_10m_coastline"
NE_COUNTRIES = "ne_10m_admin_0_countries"

# Amendment 1 A1: one label per event, in this order.
LABEL_ORDER = ("Copernicus EMS", "UNOSAT", "Sentinel Asia", "International Charter", "Government / paper",
               "Kuro Siwo", "Sen1Floods11", "GFM")
# Amendment 2 §2: which sources give test labels and which give training labels.
TEST_SOURCES = {
    "fluvial": ("Copernicus EMS", "UNOSAT", "Sen1Floods11 hand-labelled", "Sentinel Asia", "International Charter",
                "Government / paper"),
    "coastal": ("Copernicus EMS", "UNOSAT", "Sentinel Asia", "International Charter", "Government / paper"),
    "flash_flood": ("Copernicus EMS", "UNOSAT", "Government / paper"),
}
TRAIN_SOURCES = {
    "fluvial": ("Sentinel-1 labeller (GFD)", "GFM", "Kuro Siwo", "Sen1Floods11 automatic"),   # + moved test-source
    "coastal": ("Sentinel-1 labeller (IBTrACS)",),                                            # clusters (amendment 3)
    "flash_flood": ("Sentinel-1 labeller (GFD)", "Copernicus EMS", "UNOSAT"),
}
AUTOMATIC = ("Sentinel-1 labeller (GFD)", "Sentinel-1 labeller (IBTrACS)", "GFM", "Sen1Floods11 automatic")
# Amendment 3 §1 (as amendment 2 §2 for flash): every type's test-source clusters are split by the plan's §5 rule
# (>= 6 clusters: the first half of the seeded shuffle, rounded up, is test; the rest are training). The automatic
# clusters are training.
FLASH_POOL_BELOW = 6                     # fewer flash training clusters -> pool with river training rows + type flag

# Amendment 1 A1: allowed licences (stated, allowing reuse) and imagery.
REUSE_LICENCES = ("CC BY", "CC BY-SA", "CC BY-IGO", "CC BY-NC-SA", "CC BY-NC", "Creative Commons Attribution",
                  "Open Government Licence", "public domain")
FINE_SENSORS = {"S1": "Sentinel-1", "ST1": "Sentinel-1", "SENTINEL1": "Sentinel-1", "S2": "Sentinel-2",
                "ST2": "Sentinel-2", "SENTINEL2": "Sentinel-2", "LS7": "Landsat 7", "LS8": "Landsat 8",
                "LS9": "Landsat 9", "L8": "Landsat 8", "L9": "Landsat 9", "LANDSAT": "Landsat", "RS2": "RADARSAT-2",
                "RCM": "RADARSAT Constellation", "TSX": "TerraSAR-X", "TDX": "TanDEM-X", "CSK": "COSMO-SkyMed",
                "COSMO": "COSMO-SkyMed", "PAZ": "PAZ", "ICEYE": "ICEYE", "ALOS2": "ALOS-2", "PHR": "Pleiades",
                "PL": "PlanetScope", "PS": "PlanetScope", "WV2": "WorldView-2", "WV3": "WorldView-3",
                "SPOT": "SPOT", "SP6": "SPOT-6", "SP7": "SPOT-7", "KOMPSAT5": "KOMPSAT-5", "K5": "KOMPSAT-5",
                "KOMPSAT3": "KOMPSAT-3", "SAOCOM1": "SAOCOM", "SAOCOM": "SAOCOM", "CAPELLA": "Capella",
                "GF3": "Gaofen-3", "NOVASAR": "NovaSAR",
                # UNOSAT's older two-letter codes: each candidate meaning is a <= 30 m sensor
                "TX": "TerraSAR-X", "LS": "Landsat", "RS": "RADARSAT-2", "ST": "Sentinel-1 or SPOT",
                "PL": "Pleiades or PlanetScope"}
COARSE_SENSORS = ("VIIRS", "MODIS", "NOAA", "PROBAV", "S3", "GOES")
# CHOICE: a UNOSAT layer is <sensor>_<yyyymmdd>[_...]_FloodExtent_<area>; its analysis extent is the layer with the
# same sensor, date and area named AnalysisExtent. A FloodExtent layer without its AnalysisExtent is excluded (no
# stated extent). WaterExtent layers (all water, permanent included) are never flood labels.
UNOSAT_FLOOD, UNOSAT_AOI = "floodextent", "analysisextent"
# CHOICE: the UNOSAT product of an event is its earliest acquisition with a usable flood + extent pair (the first
# delineation, as for EMS); further acquisitions of the same event are other products of the same label source.

# Sources that give no candidate event, with the reason (amendment 1 A1: a stated reuse licence is required).
NO_CANDIDATES = {
    "Sentinel Asia": "no licence or data-policy text stated (sentinel-asia.org home page and emergency observation "
                     "pages read 9 Dec 2026); amendment 1 A1 requires a stated licence that allows reuse",
    "International Charter": "no open licence; the terms (disasterscharter.org/en/web/guest/terms-and-conditions, "
                             "29.01.2025) say users may not reproduce or distribute members' content without the "
                             "owners' explicit permission; amendment 1 A1 requires a stated licence allowing reuse",
    "Government / paper": "no catalogue of published event footprints exists to harvest from; picking papers or "
                          "agency maps one by one after seeing which events lack labels would choose test events by "
                          "hand, so none were added",
    "GFM": "one automatic label per event: every Global Flood Database event is labelled by the Sentinel-1 labeller "
           "(part A's v3 labeller), so all automatic training labels come from one method",
    "Sen1Floods11 automatic": "its automatic (Otsu) masks cover the same 11 events as its hand-labelled chips, which "
                              "are test labels; one label per event",
}

# Training-only automatic sources (amendment 2 §2). CHOICE: candidate training events are taken in a seeded shuffle
# (SEED, the source name mixed in) and labelled until TRAIN_EVENTS events of that source have been labelled
# (labelled = the labeller returned a label, whatever its type turns out to be); a bound fixed before any label.
TRAIN_EVENTS = 40
S1_FROM = "2014-10-03"                   # first Sentinel-1A IW data
# GFD: the 20 km squares labelled per event: CHOICE up to 3, drawn (seeded) from the 0.18 degree lattice cells of the
# event's footprint whose GFD MODIS flooded share (permanent water excluded) is >= 1 %; window [began, ended].
GFD = "GLOBAL_FLOOD_DB/MODIS_EVENTS/V1"
GFD_SQUARES = 3
GFD_LATTICE_DEG = 0.18
GFD_MIN_SHARE = 0.01
SQUARE_M = 20_000.0
# IBTrACS: CHOICE one 20 km square centred on each landfall (the first 3-hourly point with DIST2LAND = 0 after one
# with DIST2LAND > 0) of a storm with WMO or USA wind >= 34 kt at that point, 2015-2025; window [landfall, +6 days].
IBTRACS = "https://www.ncei.noaa.gov/data/international-best-track-archive-for-climate-stewardship-ibtracs/v04r01/access/csv/ibtracs.since1980.list.v04r01.csv"
IBTRACS_YEARS = (2015, 2025)
IBTRACS_MIN_KT = 34.0
IBTRACS_DAYS = 6

# Plan §2 exclusions and part A's box rules, unchanged.
JOIN_DAYS, JOIN_KM = PA.JOIN_DAYS, PA.JOIN_KM
TEST_GAP_KM = PA.TEST_GAP_KM
CELL_M, BOX_CELLS, BOX_SIDE_M = PA.CELL_M, PA.BOX_CELLS, PA.BOX_SIDE_M
MIN_FLOODED = MIN_DRY = PA.MIN_FLOODED
MIN_OBSERVED_LAND, MAX_PERM_WATER, MAX_BOXES = PA.MIN_OBSERVED_LAND, PA.MAX_PERM_WATER, PA.MAX_BOXES
SUB, COVER_MIN = PA.SUB, PA.COVER_MIN
JRC_PERMANENT_PCT = PA.JRC_PERMANENT_PCT
TRAIN_MIN_CLUSTERS, MIN_CLUSTERS = PA.TRAIN_MIN_CLUSTERS, PA.MIN_CLUSTERS
EMS_FLOODED_NEW = PA.EMS_FLOODED_NEW
OLD_FLOOD_WORDS, OLD_NOT_FLOOD_WORDS, OLD_PERM_WORDS = PA.OLD_FLOOD_WORDS, PA.OLD_NOT_FLOOD_WORDS, PA.OLD_PERM_WORDS
# CHOICE: a non-EMS event is the same event as another source's event when they share a country and are within
# 7 days and 500 km (the cluster rule). Same as an event used earlier -> excluded; same as an event with a label from
# an earlier source in LABEL_ORDER -> that source labels it.

# Amendment 2 §3 features (30 m, no clay).
COMMON = ["hand_min", "hand_mean", "chan_dist_m", "log_upa", "slope_mean", "relief_m", "past_water", "built",
          "sink_depth_m", "log_flowacc"]
EXTRA = {
    "fluvial": ["log_upa_channel"],
    "coastal": ["coast_dist_m", "gtsm_max_minus_elev_m", "sea_connected"],
    "flash_flood": ["stream_power", "upstream_slope_mean", "imerg_max3h_mm"],
}
# CHOICE: log upstream area of the nearest channel = log10 of MERIT upa (km2) at the nearest channel cell (upa >= 10
# km2, v2's channel) in the window. Distance to the coast = distance to Natural Earth's coastline. Sea-connected = the
# cell is linked to the sea (MERIT no-data cells touching the window edge or Natural Earth's ocean) through land
# cells at or below the GTSM highest level (8-neighbour), in the window. Mean upstream slope = D8 upstream mean of
# slope within the window (v2's hydro routing). IMERG maximum 3-hour rain on record = the largest fixed 3-hour block
# (00, 03, ... UTC) mean intensity x 3 at the box centre's IMERG cell, 2001-2024 (IMERG V07 half-hourly).
# GTSM highest sea level = the highest daily maximum total water level 2005-2024 (GTSM reanalysis, Copernicus CDS)
# at the nearest GTSM output point; years the dataset does not provide are recorded, never filled.
GTSM_YEARS = (2005, 2024)
IMERG_YEARS = (2001, 2024)
POOL_FLAG = "type_is_flash"
MONOTONE = dict(P2.MONOTONE)
MONOTONE.update({"coast_dist_m": -1, "gtsm_max_minus_elev_m": 1, "sea_connected": 1})
LAMBDAS = P2.LAMBDAS
LGBM = dict(P2.LGBM)
CHANNEL_KM2 = P2.CHANNEL_KM2
WINDOW_MARGIN_M = P2.WINDOW_MARGIN_M
BOOTSTRAP_N = P2.BOOTSTRAP_N
MEAN_AUC_MIN = PA.MEAN_AUC_MIN


def features(ty):
    return COMMON + EXTRA[ty]


def pooled_features():
    return COMMON + [f for t in TYPES for f in EXTRA[t]] + ["type_is_coastal", "type_is_flash"]


# Amendment 2 §5: strength label and shipping rule (wording and app choice only; the bar is part A's).
def strength(n_test_clusters):
    if n_test_clusters >= 5:
        return "validated"
    if n_test_clusters >= 2:
        return f"validated, few events (n = {n_test_clusters})"
    return "trained and published, not validated at 30 m"


def ships_model(method, baseline):
    """Per-event scores (same events, same order): the model ships only if it beats the baseline on the mean and on a
    strict majority of events."""
    import numpy as np
    wins = sum(m > b for m, b in zip(method, baseline))
    return bool(np.mean(method) > np.mean(baseline) and wins * 2 > len(method)), wins


# Product check (part A's).
PRODUCT_AREA_KM2, PRODUCT_MAX_MB, JOB_CAP_S = PA.PRODUCT_AREA_KM2, PA.PRODUCT_MAX_MB, PA.JOB_CAP_S

ROOT = PA.ROOT
CACHE = os.path.expanduser("~/.cache/geowatch/validation_30m_b")
SRC = os.path.join(CACHE, "src")
LABELS = os.path.join(CACHE, "labels")
FEAT_DIR = os.path.join(CACHE, "features")
MANIFESTS = os.path.join(ROOT, "data", "validation", "manifests_30m_b")
MODELS = os.path.join(ROOT, "validation", "v30mb", "models")
RESULTS = os.path.join(ROOT, "results_30m_b")

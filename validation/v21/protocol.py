"""
Every fixed number and rule of FLOOD_V21_PLAN.md: v2's (validation/v2/protocol.py, imported unchanged) with the one
change, the built-up feature from GHSL, and v2.1's own paths.

Hashed by the v2.1 lock (validation/v21/lock.json). Nothing here changes after the tag `flood-v21-lock`.
"""
from __future__ import annotations

import os

from validation import protocol as P1
from validation.v2.protocol import *  # noqa: F401,F403  (every v2 number: seed, N_TEST, 7 d / 500 km, 1 km, LGBM, ...)
from validation.v2.protocol import FEATURES, MONOTONE, NAMES, ROOT  # noqa: F401
from validation.v2.protocol import features  # noqa: F401

# Owner's amendment, 4 Dec 2026: v2.1 covers M8 Snowmelt only (M2 Rain moves to v2.2).
TYPES = ("snowmelt",)
SCORE_ORDER = ("snowmelt",)

# THE ONLY CHANGE: feature 7, built-up share, from GHSL (JRC GHS-BUILT-S), the epoch at or just before the flood's year.
GHSL = "JRC/GHSL/P2023A/GHS_BUILT_S"
GHSL_EPOCHS = (2000, 2005, 2010, 2015, 2020)
GHSL_CELL_M2 = 10000.0         # built_surface is m2 of built surface per 100 m x 100 m cell; share = value / 10000


def ghsl_epoch(year):
    """The GHSL epoch at or just before `year`; None before 2000 (rule 5: the input is missing)."""
    ok = [e for e in GHSL_EPOCHS if e <= int(year)]
    return ok[-1] if ok else None


# v2.1's own records and caches (v2's are read, never written)
CACHE = os.path.expanduser("~/.cache/geowatch/validation_v21")
FEAT_DIR = os.path.join(CACHE, "features")
MANIFESTS = os.path.join(ROOT, "data", "validation", "manifests_v21")
MODELS = os.path.join(ROOT, "validation", "v21", "models")
RESULTS = os.path.join(ROOT, "results_v21")

# Owner, 5 Dec 2026: no battery pause. Heavy work runs until the Mac shuts down and continues at any charge (memory
# and disk guards unchanged). validation/guard.py is hashed by the v1 and v2 locks, so it stays as it is; v2.1's entry
# points call no_battery_pause() instead.
def no_battery_pause():
    from validation import guard
    guard.BATTERY_PAUSE_BELOW_PCT = 0      # pct < 0 never holds, so the battery never pauses a job

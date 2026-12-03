"""
Flood outputs for the analysis pipeline.

No flood module runs here any more: the earlier methods either failed their
tests or were withdrawn. Each type shows what its signed record says
(analysis/flood_records.py) and nothing else. Until a record exists the type
is `unavailable`, "validation in progress", with no score, tier or map.
"""
from __future__ import annotations

from analysis import contract as C
from analysis import flood_records

HAZARDS = tuple(t["module"] for t in C.FLOOD_TAXONOMY.values())


def hazard_outputs(mv: dict, root: str | None = None) -> dict:
    return flood_records.outputs(mv, root)

"""
Flood outputs for the analysis pipeline: each type from its signed record
(analysis/flood_records.py) and, where the record passed, the method that
passed run on the area (analysis/flood_area.py). Nothing else.
"""
from __future__ import annotations

from analysis import contract as C
from analysis import flood_records

HAZARDS = tuple(t["module"] for t in C.FLOOD_TAXONOMY.values())


def hazard_outputs(mv: dict, root: str | None = None) -> dict:
    return flood_records.outputs(mv, root)

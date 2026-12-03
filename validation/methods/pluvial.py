"""M2 rain. Candidate: z(sink depth) + z(log upstream area) + z(IMERG 72 h event rain). Baseline: -elevation."""
from validation.methods.common import baseline, log_area, sink_depth, z

INPUTS = ("elevation_m", "upa_km2", "rain72_mm")


def candidate(i):
    return z(sink_depth(i["elevation_m"])) + z(log_area(i["upa_km2"])) + z(i["rain72_mm"])


__all__ = ["INPUTS", "baseline", "candidate"]

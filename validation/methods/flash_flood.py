"""M4 flash. Candidate: z(log upstream area) - z(HAND) + z(IMERG max 3 h intensity over the upstream catchment)."""
from validation.methods.common import baseline, log_area, z

INPUTS = ("upa_km2", "hand_m", "rain3h_mm_h", "elevation_m")


def candidate(i):
    return z(log_area(i["upa_km2"])) - z(i["hand_m"]) + z(i["rain3h_mm_h"])


__all__ = ["INPUTS", "baseline", "candidate"]

"""M8 snowmelt. Candidate: -z(HAND) + z(snow-water-equivalent loss over the upstream basin, 14 days)."""
from validation.methods.common import baseline, z

INPUTS = ("hand_m", "swe_loss_m", "elevation_m")


def candidate(i):
    return -z(i["hand_m"]) + z(i["swe_loss_m"])


__all__ = ["INPUTS", "baseline", "candidate"]

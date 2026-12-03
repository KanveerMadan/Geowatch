"""M1 river. Candidate: -(z(HAND) + z(elevation)) / 2. Baseline: -elevation."""
from validation.methods.common import baseline, z

INPUTS = ("hand_m", "elevation_m")


def candidate(i):
    return -(z(i["hand_m"]) + z(i["elevation_m"])) / 2


__all__ = ["INPUTS", "baseline", "candidate"]

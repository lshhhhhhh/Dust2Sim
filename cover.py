"""Standing-player sightlines in continuous radar coordinates, including height."""
import math
from functools import lru_cache
from pathlib import Path

try:
    from _awpy import VisibilityChecker
except ModuleNotFoundError:
    from awpy._awpy import VisibilityChecker


SCALE = 4.4
EYE = 60 / SCALE
MESH = VisibilityChecker(Path(__file__).with_name("dust2") / "de_dust2.mesh")
SAMPLES = ((0, 60), (-12, 45), (12, 45), (0, 27))


def world(p):
    return (-2476 + SCALE*p[0], 3239 - SCALE*p[1], SCALE*p[2])


def eye(p):
    return (p[0], p[1], p[2] + EYE)


@lru_cache(maxsize=65536)
def clear(a, b):
    return a == b or MESH.is_visible(world(a), world(b))


@lru_cache(maxsize=65536)
def silhouette(start, target):
    dx, dy = target[0]-start[0], target[1]-start[1]
    width = math.hypot(dx, dy) or 1.
    source = eye(start)
    points = []
    for lateral, height in SAMPLES:
        offset = lateral / (SCALE * width)
        p = (target[0]+dy*offset, target[1]-dx*offset, target[2]+height/SCALE)
        if clear(source, p):
            points.append(p)
    return tuple(points)


def crosses_smoke(start, end, center, radius):
    direction = tuple(b-a for a,b in zip(start,end))
    length = sum(d*d for d in direction)
    at = max(0.,min(1.,sum((c-a)*d for c,a,d in zip(center,start,direction))/length)) if length else 0.
    return sum((a+at*d-c)**2 for a,d,c in zip(start,direction,center)) <= radius*radius


def exposed(start, target, smoke_centers, radius):
    # The league's optical envelope is calibrated in feet-to-feet coordinates.
    # Sample map surfaces separately, at the heights of actual body parts.
    if any(crosses_smoke(start,target,c,radius) for c in smoke_centers):
        return ()
    return silhouette(start,target)

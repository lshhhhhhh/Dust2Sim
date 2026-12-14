"""Standing-player sightlines in continuous radar coordinates, including height."""
import math
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

from map_dust2 import SMOKE_RADIUS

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


# Fit to the standing eye at the long crossing and the raised A-site boxes.
# The visible plume can be wider than its opaque interior.
SMOKE_CENTER_Z = 8.
SMOKE_HALF_HEIGHT = 21.
_Z_SCALE = SMOKE_RADIUS / SMOKE_HALF_HEIGHT


class Smoke(NamedTuple):
    """An immutable optical snapshot. The origin is the recorded ground landing."""
    origin: tuple
    radius: float

    def eye_radius(self, floor_z):
        dz = (floor_z + EYE - self.origin[2] - SMOKE_CENTER_Z) * _Z_SCALE
        return math.sqrt(max(0., self.radius**2 - dz*dz))

    def contains(self, feet):
        dx, dy = feet[0]-self.origin[0], feet[1]-self.origin[1]
        dz = (feet[2]+EYE-self.origin[2]-SMOKE_CENTER_Z)*_Z_SCALE
        return self.radius > 0 and dx*dx + dy*dy + dz*dz <= self.radius**2

    def blocks(self, start, end):
        # Scale the vertical axis once, then test a finite 3D segment.
        if self.radius <= 0:
            return False
        x, y, z = self.origin
        a, b, c = start[0]-x, start[1]-y, (start[2]-z-SMOKE_CENTER_Z)*_Z_SCALE
        dx, dy, dz = end[0]-start[0], end[1]-start[1], (end[2]-start[2])*_Z_SCALE
        length = dx*dx + dy*dy + dz*dz
        t = max(0., min(1., -(a*dx+b*dy+c*dz)/length)) if length else 0.
        return (a+t*dx)**2 + (b+t*dy)**2 + (c+t*dz)**2 <= self.radius**2


def crosses_smoke(start, end, center, radius):
    """Compatibility helper for callers passing two floor positions."""
    return Smoke(center, radius).blocks(eye(start), eye(end))


def exposed(start, target, clouds, radius=None):
    points = silhouette(start, target)
    if not clouds or not points:
        return points
    if radius is not None:  # Pre-1.1.4 callers supply uniform ground centers.
        clouds = tuple(Smoke(c, radius) for c in clouds)
    origin = eye(start)
    return tuple(p for p in points if not any(c.blocks(origin, p) for c in clouds))

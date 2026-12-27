"""Map-specific release sets and referee-only, world-space utility tracks."""
import math
from collections import defaultdict
from functools import lru_cache
from typing import NamedTuple

import cover
from cs2_map import PACK, SCALE, XYZ


class Lineup(NamedTuple):
    label: str
    kind: str
    target: int                 # suggested aim node
    travel_ticks: int           # release to detonation, excludes windup and smoke bloom
    sources: frozenset[int]
    targets: frozenset[int]


_RECORDS = PACK.lineups()
LINEUPS = {key: Lineup(r["label"], r["kind"], r["target"], r["travel_ticks"],
                       frozenset(r["sources"]), frozenset([r["target"]]))
           for key, r in _RECORDS.items()}


@lru_cache(maxsize=256)
def burn_pattern(name, ct):
    """Measured point births on the 64 Hz server clock, in map coordinates."""
    data = _RECORDS[name]["burn"]["CT" if ct else "T"]
    ox, oy = PACK.origin
    return tuple((tick, ((x-ox)/SCALE, (oy-y)/SCALE, z/SCALE)) for tick, x, y, z in data)


@lru_cache(maxsize=512)
def world_track(name):
    return tuple(tuple(p) for p in _RECORDS[name]["track"])


@lru_cache(maxsize=512)
def sampled_track(name):
    """Interpolate the saved bounce segments onto the referee clock."""
    track = world_track(name)
    ox, oy = PACK.origin
    length = LINEUPS[name].travel_ticks
    points = []
    j = 0
    for i in range(length+1):
        t = track[-1][0]*i/length
        while track[j+1][0] < t:
            j += 1
        a,b = track[j],track[j+1]
        u = (t-a[0])/(b[0]-a[0])
        x,y,z = (p+(q-p)*u for p,q in zip(a[1:],b[1:]))
        points.append(((x-ox)/SCALE, (oy-y)/SCALE, z/SCALE))
    return tuple(points)


def _origin_index():
    index = defaultdict(list)
    for name, row in LINEUPS.items():
        for node in row.sources:
            index[node].append(name)
    return {node: tuple(names) for node, names in index.items()}


_BY_ORIGIN = _origin_index()


def _at_release(name, node, feet):
    # Exact nodes were checked offline. During a strafe or on a rail the
    # nearest node can be on a different side of a corner or a ledge.
    if feet is None or tuple(feet) == tuple(XYZ[node]):
        return True
    stance = XYZ[_RECORDS[name]["anchor"]]
    if (math.dist(feet, stance)*SCALE > 60 or abs(feet[2]-stance[2])*SCALE > 12
            or math.dist(feet, XYZ[node])*SCALE > 52):
        return False
    for h in (18,48,60):
        if not cover.clear((feet[0],feet[1],feet[2]+h/SCALE),
                           (stance[0],stance[1],stance[2]+h/SCALE)):
            return False
    return cover.MESH.is_visible(PACK.world(cover.eye(feet)), world_track(name)[0][1:])


def lineups_from(node, feet=None):
    """Available setups by position only. Equipment and readiness are separate."""
    names = _BY_ORIGIN.get(node, ())
    if not names or feet is None:
        return names
    return tuple(n for n in names if _at_release(n, node, feet))


def find_lineup(kind, source, target, feet=None):
    """The three components of a recorded throw cannot be mixed and matched."""
    for name in _BY_ORIGIN.get(source, ()):
        row = LINEUPS[name]
        if row.kind == kind and target == row.target and _at_release(name, source, feet):
            return name
    return None


def lineup_table():
    """First-tick JSON for scripts that do not import referee modules."""
    return {name: dict(label=row.label, kind=row.kind, target=row.target,
                       travel_ticks=row.travel_ticks, sources=sorted(row.sources),
                       targets=sorted(row.targets)) for name, row in LINEUPS.items()}

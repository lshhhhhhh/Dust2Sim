"""Map-defined standard throws shared by the referee and seat scripts.

Areas approximate playable setups, not physical trajectories. Boxes use map
world coordinates (feet, including height). Target patches keep the requested
node, so a lineup never redirects utility to an occupant or a different floor.
"""
import math
from collections import defaultdict
from typing import NamedTuple

from game import ticks
from cs2_map import PACK, PLACES, world, AIR_NEXT, MID_DOORS, WALK_GOAL, XYZ, static_visible


class Lineup(NamedTuple):
    label: str
    kind: str
    target: int                 # suggested aim node
    travel_ticks: int           # release to detonation, excludes windup and smoke bloom
    sources: frozenset[int]
    targets: frozenset[int]


def _world(x, y, z):
    return world((x, y, z))


_ground = {n: _world(*xyz) for n, xyz in enumerate(XYZ)
           if n == WALK_GOAL[n] and n not in AIR_NEXT}


def _zone(*boxes):
    nodes = set()
    for left, right, bottom, top, low, high in boxes:
        nodes.update(n for n, (x, y, z) in _ground.items()
                     if left <= x <= right and bottom <= y <= top and low <= z <= high)
    return frozenset(nodes)


def _patch(center, radius, height=48):
    origin = _ground[center]
    return frozenset(n for n, pos in _ground.items()
                     if abs(pos[2]-origin[2]) <= height and math.dist(origin, pos) <= radius
                     and static_visible(n, center))


LINEUPS = PACK.lineups(_ground, _zone, _patch, Lineup, ticks, PLACES)


def _origin_index():
    index = defaultdict(list)
    for name, row in LINEUPS.items():
        for node in row.sources:
            index[node].append(name)
    return {node: tuple(names) for node, names in index.items()}


_BY_ORIGIN = _origin_index()


def lineups_from(node):
    """Available setups by position only. Equipment and readiness are separate."""
    return _BY_ORIGIN.get(node, ())


def find_lineup(kind, source, target):
    """Return a matching name, or None to use ordinary throw rules."""
    for name in lineups_from(source):
        row = LINEUPS[name]
        if row.kind == kind and target in row.targets:
            return name
    return None


def lineup_table():
    """First-tick JSON for scripts that do not import referee modules."""
    return {name: dict(label=row.label, kind=row.kind, target=row.target,
                       travel_ticks=row.travel_ticks, sources=sorted(row.sources),
                       targets=sorted(row.targets)) for name, row in LINEUPS.items()}

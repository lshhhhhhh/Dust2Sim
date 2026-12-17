"""Dust II standard throws shared by the referee and seat scripts.

Areas approximate playable setups, not physical trajectories. Boxes use map
world coordinates (feet, including height). Target patches keep the requested
node, so a lineup never redirects utility to an occupant or a different floor.
"""
import math
from collections import defaultdict
from typing import NamedTuple

from game import ticks
from map_dust2 import AIR_NEXT, MID_DOORS, WALK_GOAL, XYZ, static_visible


class Lineup(NamedTuple):
    label: str
    kind: str
    target: int                 # suggested aim node
    travel_ticks: int           # release to detonation, excludes windup and smoke bloom
    sources: frozenset[int]
    targets: frozenset[int]


def _world(x, y, z):
    return -2476 + 4.4*x, 3239 - 4.4*y, 4.4*z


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


# Setups on either side of the doors are distinct. Long includes the sheltered
# approach, blue, the corner, pit and the run up Long, but not Short or CT.
_long = _zone((520, 920, 350, 980, -40, 90),
              (620, 1420, 740, 1240, -50, 90),
              (1170, 1770, 840, 1930, -60, 90),
              (1250, 1850, 120, 1080, -210, 90))
_outside_long = _zone((50, 900, -680, 350, -50, 105))
_upper = _zone((-2150, -1600, 880, 1510, 0, 110),
               (-2160, -1820, 1460, 1830, 0, 90))
_outside_b = _zone((-1950, -1120, 40, 880, -40, 120))
_xbox = _zone((-590, -170, 1010, 1510, -170, -30))

_car = _patch(4854, 120, 72)
_cross = _patch(9031, 145) | _patch(1420, 130)
_mid_doors = _patch(MID_DOORS, 105)

# Times are representative of each family of setups, rounded to decision
# ticks. The close Xbox smoke uses the usual 2 s flight. See docs/protocol.md.
LINEUPS = {
    "A_CAR_FIRE":     Lineup("A 大 → 车位火",    "fire", 4854, ticks(2),   _long, _car),
    "A_CROSS_SMOKE":  Lineup("A 大 → 过点烟",    "smoke",9031, ticks(5),   _long, _cross),
    "A_CAR_SMOKE":    Lineup("A 门外 → 车位烟",  "smoke",4854, ticks(6),   _outside_long, _car),
    "A_LONG_FLASH":   Lineup("A 门外 → 抢大闪",  "flash",7317, ticks(1.6), _outside_long, _patch(7317, 105)),
    "B_BACK_FIRE":    Lineup("B 洞 → 后平台火",  "fire", 2203, ticks(2),   _upper, _patch(2203, 120)),
    "B_SITE_FLASH":   Lineup("B 洞 → 包点闪",    "flash",5202, ticks(1.6), _upper, _patch(5202, 150)),
    "B_DOORS_SMOKE":  Lineup("B 洞外 → B 门烟",  "smoke",1687, ticks(8.3), _outside_b, _patch(1687, 120)),
    "B_WINDOW_SMOKE": Lineup("B 洞外 → B 窗烟",  "smoke",9984, ticks(8.4), _outside_b, _patch(9984, 100)),
    "CT_SMOKE":       Lineup("Xbox → 警家烟",    "smoke",8566, ticks(5.6), _xbox, _patch(8566, 130)),
    "MID_DOORS_SMOKE":Lineup("Xbox → 中门烟",    "smoke",MID_DOORS, ticks(2), _xbox, _mid_doors),
    "MID_DOORS_FLASH":Lineup("Xbox → 中门闪",    "flash",MID_DOORS, ticks(1.6), _xbox, _mid_doors),
}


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

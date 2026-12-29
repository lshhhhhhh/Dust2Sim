"""Map-specific release sets and referee-only, world-space utility tracks."""
import math
from collections import defaultdict
from functools import lru_cache
from typing import NamedTuple

import cover
from cs2_map import PACK, SCALE, XYZ, WALK_GOAL, directions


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

# Groups are for discovery only. Never combine their launch sites or targets.
RECOMMENDED = {k:v for k,v in LINEUPS.items() if "variant_of" not in _RECORDS[k]}


def _group_index():
    groups = {key:[key] for key in RECOMMENDED}
    for key, r in _RECORDS.items():
        if "variant_of" in r:
            leader = r["variant_of"]
            if leader not in groups or RECOMMENDED[leader].kind != LINEUPS[key].kind:
                raise ValueError(f"Invalid lineup group for {key}")
            groups[leader].append(key)
    return {k:tuple(group) for k,group in groups.items()}


_GROUPS = _group_index()


_DESTINATIONS = frozenset((r.kind, r.target) for r in LINEUPS.values())


def upcoming_lineup(kind, source, target, goal):
    """Preview only the route the player is already taking. Never redirect them."""
    if (kind, target) not in _DESTINATIONS:
        return None
    goal = WALK_GOAL[goal]
    # Two lineups may land at the same node. An explicitly chosen launch
    # site takes precedence over any setup passed on the way there.
    at_goal = find_lineup(kind, goal, target)
    if at_goal:
        return at_goal
    path = directions(goal)
    while source != goal:
        node = path.get(source)
        if node is None or node == source:
            break
        name = find_lineup(kind, node, target)
        if name:
            return name
        source = node
    return None


def lineup_options(name):
    """Related routes, recommendation first. Each needs its own source and target."""
    return _GROUPS[_RECORDS[name].get("variant_of",name)]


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


@lru_cache(maxsize=8192)
def _at_position(node, feet):
    # Only static geometry enters this key. Do not round coordinates: two
    # positions on the same node can be on opposite sides of a throw limit.
    names = _BY_ORIGIN[node]
    if feet == tuple(XYZ[node]):
        return names
    return tuple(n for n in names if _at_release(n, node, feet))


def lineups_from(node, feet=None):
    """Available setups by position only. Equipment and readiness are separate."""
    names = _BY_ORIGIN.get(node, ())
    if not names or feet is None:
        return names
    return _at_position(node, tuple(feet))


@lru_cache(maxsize=4096)
def _menu(names):
    # Cache only immutable data. A seat may edit its copy of any message.
    featured = tuple(n for n in names if n in RECOMMENDED)
    variants = tuple((n, LINEUPS[n].kind, LINEUPS[n].target, LINEUPS[n].travel_ticks)
                     for n in names if n not in RECOMMENDED)
    return featured, variants


def add_lineups(own, node, feet):
    names = lineups_from(node, feet)
    if not names:
        own["lineups"] = []
        return
    featured, variants = _menu(names)
    own["lineups"] = list(featured)
    if variants:
        own["lineup_variants"] = {n:[k,t,d] for n,k,t,d in variants}


def find_lineup(kind, source, target, feet=None):
    """The three components of a recorded throw cannot be mixed and matched."""
    for name in _BY_ORIGIN.get(source, ()):
        row = LINEUPS[name]
        if row.kind == kind and target == row.target and _at_release(name, source, feet):
            return name
    return None


def lineup_table(*, recommended=False):
    """The seat header requests the shortlist. Offline tools can read all routes."""
    book = RECOMMENDED if recommended else LINEUPS
    return {name: dict(label=row.label, kind=row.kind, target=row.target,
                       travel_ticks=row.travel_ticks, sources=sorted(row.sources),
                       targets=sorted(row.targets)) for name, row in book.items()}

"""Shared navigation, sightlines and route caches for the active CS2Sim map."""
import gzip
import math
import sys
from array import array
from itertools import accumulate
from functools import lru_cache
from pathlib import Path

import _dust2sim_physics as physics
from map_catalog import SCALE, STEP_MS, select_map


PACK = select_map()
MAP, MAP_NAME, ASSETS = PACK.key, PACK.name, PACK.assets
NAV, TRACKS, NEW_NODES = PACK.load_graph(ASSETS)
if (NAV.get("map", MAP_NAME) != MAP_NAME or NAV["version"] != PACK.build
        or NAV["hull_build"] != PACK.hull_build):
    raise ValueError(f"Wrong navigation build for {MAP_NAME}")
if "transform" in NAV:
    transform = NAV["transform"]
    if (transform["pos_x"], transform["pos_y"], transform["scale"]) != (*PACK.origin, SCALE):
        raise ValueError(f"Wrong simulation transform for {MAP_NAME}")
world = PACK.world


@lru_cache(maxsize=1)
def navigation_path():
    return MAP + "/" + PACK.export_graph(ASSETS, NAV)


XYZ = NAV["nodes"]  # Normalized simulation coordinates, including floor height.
WALK_GOAL = NAV["walk_goal"]
XY = [p[:2] for p in XYZ]
EDGES = NAV["links"]
STEP = 14.0
JUMP_ROUTES = tuple(tuple(route) for route in NAV["jumps"])
JUMP_TAKEOFF = {route[:2]:route for route in JUMP_ROUTES}
AIR_NEXT = {a:b for route in JUMP_ROUTES for a,b in zip(route[1:-1],route[2:])}
JUMP_STEPS = {edge for route in JUMP_ROUTES for edge in zip(route,route[1:])}
# Only legacy jump routes have a node every 200 ms. The new edges carry
# their own 25 ms trajectories, including ledge steps and drops.
JUMP_TAKEOFF.update({edge:edge for edge in TRACKS})
JUMP_STEPS.update(TRACKS)
# A group can spend a full climb waiting in line. Reserve one traversal
# when choosing a route through the bottleneck. Charge its exit only once,
# even if different approaches reach the same stack of crates. This never
# adds a delay to the movement samples or changes the replay timeline.
_climb_reserve = {
    chain[-2:]: sum(len(TRACKS[a, b]) - 1 for a, b in zip(chain, chain[1:]))
    for chain in PACK.narrow_climbs
}
REVERSE = [[] for _ in XYZ]
for src, links in enumerate(EDGES):
    for dst in links:
        cost = STEP if (src,dst) in JUMP_STEPS else math.dist(XYZ[src], XYZ[dst])
        if (src,dst) in TRACKS:
            steps = len(TRACKS[src,dst]) - 1 + _climb_reserve.get((src, dst), 0)
            seconds = steps * STEP_MS / 1000
            cost = 200*seconds/SCALE  # equivalent radar distance at nominal run speed
        REVERSE[dst].append((src, cost))
VIS = gzip.decompress((ASSETS / "visibility.bin.gz").read_bytes())
STRIDE = (len(XYZ)+7)//8
EXPOSURE = gzip.decompress((ASSETS / "exposure.bin.gz").read_bytes())
EXPOSURE_STRIDE = (len(XYZ)+3)//4
if len(VIS) != len(XYZ)*STRIDE or len(EXPOSURE) != len(XYZ)*EXPOSURE_STRIDE:
    raise ValueError(f"Visibility tables do not match {MAP_NAME}")
_ROW_MASKS = [int.from_bytes(VIS[i:i+STRIDE],"little") for i in range(0,len(VIS),STRIDE)]
_CLEAR_OFFSETS = list(accumulate((r.bit_count() for r in _ROW_MASKS),initial=0))
_CLEAR = array("H")
_CLEAR.frombytes(gzip.decompress((ASSETS/"shot_clearance.bin.gz").read_bytes()))
if sys.byteorder != "little":
    _CLEAR.byteswap()
if len(_CLEAR) != _CLEAR_OFFSETS[-1]:
    raise ValueError(f"{MAP_NAME} shot clearance and visibility data do not match")


@lru_cache(maxsize=32768)
def shot_clearance(start, aim):
    """Distance past a visible aim node to the first wall on that ray, rounded down."""
    if start in NEW_NODES or aim in NEW_NODES:
        import cover
        a, b = cover.eye(XYZ[start]), cover.eye(XYZ[aim])
        length = math.dist(a,b)
        if not length or not cover.clear(a,b):
            return 0
        direction = tuple((y-x)/length for x,y in zip(a,b))
        reach = 0
        for bit in reversed(range(11)):
            probe = reach + (1 << bit)
            if cover.clear(a, tuple(p + d*probe for p,d in zip(b,direction))):
                reach = probe
        return reach
    mask = _ROW_MASKS[start]
    if not mask & (1 << aim):
        return 0
    return _CLEAR[_CLEAR_OFFSETS[start] + (mask & ((1 << aim)-1)).bit_count()]


def landmark(x, y, z):
    # Landmarks are picked on the 600px review copy of the stock 1024px radar.
    # Include floor height (Hammer units) so an overpass never snaps to its underpass.
    hint = (x*1024/600, y*1024/600, z/SCALE)
    return min((i for i,n in enumerate(WALK_GOAL) if i==n), key=lambda i: math.dist(XYZ[i], hint))


PLACES = PACK.locations(XYZ, WALK_GOAL, landmark)
SITES, SPAWNS, GUARDS = PLACES.sites, PLACES.spawns, PLACES.guards
ENTRANCES, MID_DOORS = PLACES.entrances, PLACES.mid_doors
if (set(SITES) != {"A", "B"} or len(SPAWNS) != 2 or
        any(len(side) != 5 or len(set(side)) != 5 for side in SPAWNS)):
    raise ValueError(f"Invalid sites or spawn groups for {MAP_NAME}")
for _node in (*SITES.values(), *ENTRANCES.values(), *SPAWNS[0], *SPAWNS[1],
              *(p for group in GUARDS.values() for p in group), *PLACES.smoke_targets.values()):
    if not 0 <= _node < len(XYZ):
        raise ValueError(f"Invalid {MAP_NAME} node {_node}")
_SHORT_SMOKE_GROUND = {int(k):v for k,v in NAV.get("short_smoke_landings", {}).items()}


def smoke_landing(target):
    """Ground landing of a normal directed smoke, as sent to the native replay."""
    return _SHORT_SMOKE_GROUND.get(target,target)


SMOKE_SPOTS = {name: smoke_landing(node) for name, node in PLACES.smoke_targets.items()}


@lru_cache(maxsize=48)
def routing(goal):
    # Reverse Dijkstra gives one consistent, length-weighted route from every source.
    goal = WALK_GOAL[goal]
    return physics.routing(REVERSE, goal)


def directions(goal):
    return routing(goal)[0]


@lru_cache(maxsize=32768)
def stride_path(start, goal):
    if not 0 <= goal < len(XYZ) or start == goal:
        return (start,)
    goal = WALK_GOAL[goal]
    route = directions(goal)
    node, remaining = start, STEP
    nodes = [start]
    while node != goal:
        other = route.get(node)
        if other is None:
            break
        if (node,other) in JUMP_STEPS:
            if len(nodes) == 1:
                nodes.append(other)
            break
        distance = math.dist(XYZ[node], XYZ[other])
        if distance > remaining:
            break
        remaining -= distance
        node = other
        nodes.append(node)
    return tuple(nodes)


def advance(start, goal):
    return stride_path(start,goal)[-1]


def static_visible(a,b):
    if a in NEW_NODES or b in NEW_NODES:
        import cover
        return a == b or bool(cover.silhouette(tuple(XYZ[a]), tuple(XYZ[b])))
    return a == b or bool(VIS[a*STRIDE + b//8] & (1 << b%8))


def exposure_percent(observer, target):
    if observer==target:
        return 100
    if observer in NEW_NODES or target in NEW_NODES:
        import cover
        return 25*len(cover.silhouette(tuple(XYZ[observer]), tuple(XYZ[target])))
    if not static_visible(observer,target):
        return 0
    byte=EXPOSURE[observer*EXPOSURE_STRIDE+target//4]
    return 25*(1+((byte >> (2*(target%4))) & 3))


# Widest horizontal semi-axis in radar units. Fire suppression is independent.
SMOKE_RADIUS = 34


def smoke_blocks(a,b,center):
    """Node-to-node sightline through one fully developed cloud."""
    import cover
    return cover.landed_smoke(center, 15, SMOKE_RADIUS).blocks(cover.eye(XYZ[a]), cover.eye(XYZ[b]))

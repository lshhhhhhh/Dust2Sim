"""Portable directed navigation and static visibility on the extracted Dust II map."""
import gzip
import heapq
import json
import math
import sys
from array import array
from itertools import accumulate
from functools import lru_cache
from pathlib import Path


ASSETS = Path(__file__).with_name("dust2")
NAV = json.loads((ASSETS / "navigation.json").read_bytes())
XYZ = NAV["nodes"]  # Radar pixels, including height divided by the radar scale.
WALK_GOAL = NAV["walk_goal"]
XY = [p[:2] for p in XYZ]
EDGES = NAV["links"]
STEP = 14.0
JUMP_ROUTES = tuple(tuple(route) for route in NAV["jumps"])
JUMP_TAKEOFF = {route[:2]:route for route in JUMP_ROUTES}
AIR_NEXT = {a:b for route in JUMP_ROUTES for a,b in zip(route[1:-1],route[2:])}
JUMP_STEPS = {edge for route in JUMP_ROUTES for edge in zip(route,route[1:])}
REVERSE = [[] for _ in XYZ]
for src, links in enumerate(EDGES):
    for dst in links:
        cost = STEP if (src,dst) in JUMP_STEPS else math.dist(XYZ[src], XYZ[dst])
        REVERSE[dst].append((src, cost))
VIS = gzip.decompress((ASSETS / "visibility.bin.gz").read_bytes())
STRIDE = (len(XYZ)+7)//8
EXPOSURE = gzip.decompress((ASSETS / "exposure.bin.gz").read_bytes())
EXPOSURE_STRIDE = (len(XYZ)+3)//4
_ROW_MASKS = [int.from_bytes(VIS[i:i+STRIDE],"little") for i in range(0,len(VIS),STRIDE)]
_CLEAR_OFFSETS = list(accumulate((r.bit_count() for r in _ROW_MASKS),initial=0))
_CLEAR = array("H")
_CLEAR.frombytes(gzip.decompress((ASSETS/"shot_clearance.bin.gz").read_bytes()))
if sys.byteorder != "little":
    _CLEAR.byteswap()
if len(_CLEAR) != _CLEAR_OFFSETS[-1]:
    raise ValueError("Dust II shot clearance and visibility data do not match")


@lru_cache(maxsize=32768)
def shot_clearance(start, aim):
    """Distance past a visible aim node to the first wall on that ray, rounded down."""
    mask = _ROW_MASKS[start]
    if not mask & (1 << aim):
        return 0
    return _CLEAR[_CLEAR_OFFSETS[start] + (mask & ((1 << aim)-1)).bit_count()]


def landmark(x, y, z):
    # Landmarks are picked on the 600px review copy of the stock 1024px radar.
    # Include floor height (Hammer units) so an overpass never snaps to its underpass.
    hint = (x*1024/600, y*1024/600, z/4.4)
    return min((i for i,n in enumerate(WALK_GOAL) if i==n), key=lambda i: math.dist(XYZ[i], hint))


SITES = {"A": landmark(479,100,98), "B": landmark(125,74,10)}
SPAWNS = [[landmark(x,539,123) for x in (192,208,224,240,256)],
          [landmark(x,111,-118) for x in (340,350,360,370,380)]]
GUARDS = {"A": [landmark(x,y,98) for x,y in [(458,83),(478,73),(483,109),(429,91),(500,88)]],
          "B": [landmark(x,y,10) for x,y in [(107,81),(140,91),(120,58),(86,95),(128,100)]]}
ENTRANCES = {"long": landmark(514,240,0), "short": landmark(380,222,6),
             "tunnels": landmark(103,269,36)}
MID_DOORS = landmark(271,211,0)
_SHORT_SMOKE_GROUND = {int(k):v for k,v in NAV["short_smoke_landings"].items()}


def smoke_landing(target):
    """Ground landing of a normal directed smoke, as sent to the native replay."""
    return _SHORT_SMOKE_GROUND.get(target,target)


SMOKE_SPOTS = {"A_SHORT": smoke_landing(1587)}


@lru_cache(maxsize=48)
def routing(goal):
    # Reverse Dijkstra gives one consistent, length-weighted route from every source.
    goal = WALK_GOAL[goal]
    distance = {goal: 0.0}
    toward = {goal: goal}
    queue = [(0.0, goal)]
    while queue:
        cost, node = heapq.heappop(queue)
        if cost != distance[node]:
            continue
        for src, length in REVERSE[node]:
            total = cost+length
            if total < distance.get(src, math.inf):
                distance[src], toward[src] = total, node
                heapq.heappush(queue,(total,src))
    return toward,distance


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
    return a == b or bool(VIS[a*STRIDE + b//8] & (1 << b%8))


def exposure_percent(observer, target):
    if observer==target:
        return 100
    if not static_visible(observer,target):
        return 0
    byte=EXPOSURE[observer*EXPOSURE_STRIDE+target//4]
    return 25*(1+((byte >> (2*(target%4))) & 3))


# Optical envelope in radar units. Fire suppression is calibrated separately.
SMOKE_RADIUS = 28


def smoke_blocks(a,b,center):
    p,q,c = XYZ[a], XYZ[b], XYZ[center]
    delta = [v-u for u,v in zip(p,q)]
    length = sum(v*v for v in delta)
    f = max(0,min(1,sum((v-u)*d for u,v,d in zip(p,c,delta))/length)) if length else 0
    return sum((u+f*d-v)**2 for u,d,v in zip(p,delta,c)) <= SMOKE_RADIUS**2

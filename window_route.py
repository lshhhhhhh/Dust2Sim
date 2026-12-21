"""Dust II B window, Xbox and CT spawn climb on CS2 build 2000952.

The original ground scan dropped islands not reachable by walking alone.
Keep its node numbers and the hashes used by the floor and lateral tables.
"""
import hashlib
import json
import math
from pathlib import Path
from tempfile import NamedTemporaryFile


BASE_SHA256 = "c6378056ecf13d76c6d1b0437897945d0e66e4b1e7f86e6c463d281b0b4b5f35"
WINDOW_GRAPH_FILE = "navigation-1.1.1.json"
XBOX_GRAPH_FILE = "navigation-1.1.7.json"
GRAPH_FILE = "navigation-2.0.2.json"
STEP_MS = 25
# Feet in world coordinates. Each straight sweep between adjacent 25 ms
# samples, including both sides of a step, was checked with TracePlayer.
FEET = {
    9905: (-1200.0, 2679.98, 85.55),
    9985: (-1279.992, 2679.98, 130.156),
    9984: (-1319.988, 2679.98, 130.156),
    10021: (-1359.984, 2679.98, 130.156),
    2022: (-1377.012, 2679.012, 125.156),
    9979: (-1399.98, 2639.984, 125.156),
    5163: (-1410.98, 2614.508, 119.156),
    5033: (-1369.004, 2497.644, 5.146),
    2044: (-1468.356, 2684.248, 12.342),
    5170: (-1431.244, 2674.632, 60.156),
    5165: (-1432.012, 2646.012, 108.156),
    # Looking from lower Mid, the narrow south lip is a separate support.
    # The wall on the east side of Xbox is higher than the box itself.
    6927: (-320.0, 1319.984, -123.965),
    3122: (-320.0, 1354.5, -68.844),
    7112: (-320.0, 1400.016, -27.844),
    7113: (-320.0, 1440.016, -27.844),
    6749: (-240.0, 1440.016, 32.156),
    7000: (-160.016, 1440.016, -0.126),
    7177: (-439.988, 1440.016, -126.338),
    # Existing walkable nodes from CT spawn up the crates to A Short.
    4261: (656.008, 2253.752, -78.053),
    4263: (704.012, 2293.484, -26.844),
    4461: (635.02, 2341.488, 29.156),
    9236: (599.996, 2360.012, 67.156),
    9286: (599.996, 2400.008, 127.156),
}
CT_SHORT = (4261, 4263, 4461, 9236, 9286)
CT_LINKS = frozenset(zip(CT_SHORT, CT_SHORT[1:]))
NEW_NODES = frozenset(FEET).difference(CT_SHORT) - {9905, 5033, 2044, 6927, 7000, 7177}
XBOX_NODES = frozenset({3122, 7112, 7113, 6749})
WALK = ((9985, 9984), (9984, 10021), (2022, 9979), (7112, 7113))
# (intervals, intervals before moving horizontally)
JUMPS = {(9905, 9985): (22, 2), (2044, 5170): (21, 4), (5170, 5165): (21, 4),
         (6927, 3122): (22, 0), (3122, 7112): (23, 8), (7113, 6749): (20, 3),
         (7000, 6749): (27, 0), (4261, 4263): (23, 5), (4263, 4461): (21, 2),
         (4461, 9236): (24, 10), (9236, 9286): (20, 8)}
DUCK_JUMPS = {(6927, 3122), (7113, 6749),
              (4261, 4263), (4263, 4461), (9236, 9286)}
# Finish the landing before a second launch. Count the pause in path costs,
# but end the native jump command at ground contact.
SETTLE = {(6927, 3122): 6, (3122, 7112): 6, (4261, 4263): 6, (4263, 4461): 6, (4461, 9236): 6}
# (intervals on top of the ledge, intervals falling)
DROPS = {(5163, 5033): (16, 21), (9985, 9905): (13, 13), (6749, 7000): (7, 12),
         (6749, 7113): (13, 16), (7113, 7177): (12, 20), (3122, 6927): (3, 15)}
STEPS = ((10021, 2022), (9979, 5163), (5165, 9979), (5163, 9979), (2022, 10021))


def radar(p):
    x, y, z = p
    return (round((x + 2476) / 4.4, 5), round((3239 - y) / 4.4, 5), round(z / 4.4, 5))


def samples(edge):
    a, b = (FEET[n] for n in edge)
    def point(xy, height):
        return radar((a[0] + (b[0] - a[0]) * xy, a[1] + (b[1] - a[1]) * xy, height))
    if edge in JUMPS:
        count, delay = JUMPS[edge]
        tuck = 9 if edge in DUCK_JUMPS else 0
        for i in range(count + 1):
            f = i / count
            z = a[2] + (b[2]-a[2]-tuck)*f + 400*f*(1-f)*(count*STEP_MS/1000)**2
            z += tuck * min(1, max(0, (i-5)/4))
            # The crouch releases before touchdown. Get over the small lip
            # before extending the legs, then finish vertically.
            reach = 15 if edge == (6927, 3122) else count
            yield point(min(1, max(0, i-delay)/(reach-delay)), z)
        for _ in range(SETTLE.get(edge, 0)):
            yield radar(b)
    elif edge in DROPS:
        start, fall = DROPS[edge]
        for i in range(start + fall + 1):
            yield point(i/(start+fall), a[2] + (b[2]-a[2])*(max(0, i-start)/fall)**2)
    else:
        # Step up before crossing the face, step down after clearing the lip.
        n = math.ceil(math.dist(a[:2], b[:2]) / 4.5)
        if b[2] > a[2]:
            yield radar(a)
        for i in range(n+1):
            yield point(i/n, max(a[2], b[2]))
        if b[2] < a[2]:
            yield radar(b)


TRACKS = {edge: tuple(samples(edge)) for edge in (*JUMPS, *DROPS, *STEPS)}


def graph(raw, *, include_xbox=True, include_ct_short=True):
    if hashlib.sha256(raw).hexdigest() != BASE_SHA256:
        raise ValueError("Expected the pinned Dust II navigation. Run tools/import_map.py --check.")
    nav = json.loads(raw)
    nodes, links, goals = nav["nodes"], nav["links"], nav["walk_goal"]
    # Archived rounds recorded before Xbox was restored still use the
    # original node positions, even when those nodes were only aim points.
    skip = frozenset() if include_xbox else XBOX_NODES
    for n in NEW_NODES - skip:
        nodes[n] = list(radar(FEET[n]))
        goals[n] = n
    # The diagonal across the open CT ramp keeps teammates from queuing
    # against the corner at 1452 on the way to the first crate.
    with_ct_climb = include_xbox and include_ct_short
    walk = WALK + ((4321, 8880),) if with_ct_climb else WALK
    for a, b in walk:
        if a in skip or b in skip:
            continue
        links[a].append(b)
        links[b].append(a)
    nav["sampled_edges"] = []
    for (a, b), points in TRACKS.items():
        if (a, b) in CT_LINKS and not with_ct_climb:
            continue
        if a in skip or b in skip:
            continue
        links[a].append(b)
        edge = a, b
        kind = "jump" if edge in JUMPS else "drop" if edge in DROPS else "step"
        row = dict(start=a, end=b, kind=kind, duration_ms=(len(points)-1)*STEP_MS)
        if edge in SETTLE:
            row["flight_ms"] = JUMPS[edge][0] * STEP_MS
        if edge in DUCK_JUMPS:
            row["duck"] = True
        nav["sampled_edges"].append(row)
    return nav


def export_graph(folder, nav, *, filename=GRAPH_FILE):
    """Write only a derived, versioned file. Concurrent workers see complete JSON."""
    destination = Path(folder) / filename
    payload = json.dumps(nav, separators=(",", ":")).encode()
    if destination.exists():
        if destination.read_bytes() != payload:
            raise ValueError(f"Stale or modified generated graph: {destination}")
        return
    with NamedTemporaryFile(dir=folder, prefix="nav-", delete=False) as f:
        temp = Path(f.name)
        f.write(payload)
    try:
        temp.replace(destination)
    finally:
        temp.unlink(missing_ok=True)

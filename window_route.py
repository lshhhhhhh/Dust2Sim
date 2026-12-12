"""Dust II window links measured with the standing hull on CS2 build 2000952.

The original ground scan dropped an island not reachable by walking alone.
Keep its node numbers and the hashes used by the floor and lateral tables.
"""
import hashlib
import json
import math
from pathlib import Path
from tempfile import NamedTemporaryFile


BASE_SHA256 = "c6378056ecf13d76c6d1b0437897945d0e66e4b1e7f86e6c463d281b0b4b5f35"
GRAPH_FILE = "navigation-1.1.1.json"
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
}
NEW_NODES = frozenset(FEET) - {9905, 5033, 2044}
WALK = ((9985, 9984), (9984, 10021), (2022, 9979))
# (intervals, intervals before moving horizontally)
JUMPS = {(9905, 9985): (22, 2), (2044, 5170): (21, 4), (5170, 5165): (21, 4)}
# (intervals on top of the ledge, intervals falling)
DROPS = {(5163, 5033): (16, 21), (9985, 9905): (13, 13)}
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
        for i in range(count + 1):
            f = i / count
            z = a[2] + (b[2]-a[2])*f + 400*f*(1-f)*(count*STEP_MS/1000)**2
            yield point(max(0, i-delay)/(count-delay), z)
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


def graph(raw):
    if hashlib.sha256(raw).hexdigest() != BASE_SHA256:
        raise ValueError("Expected the pinned Dust II navigation. Run tools/import_map.py --check.")
    nav = json.loads(raw)
    nodes, links, goals = nav["nodes"], nav["links"], nav["walk_goal"]
    for n in NEW_NODES:
        nodes[n] = list(radar(FEET[n]))
        goals[n] = n
    for a, b in WALK:
        links[a].append(b)
        links[b].append(a)
    for a, b in TRACKS:
        links[a].append(b)
    nav["sampled_edges"] = [
        dict(start=a, end=b, kind="jump" if (a,b) in JUMPS else "drop" if (a,b) in DROPS else "step",
             duration_ms=(len(points)-1)*STEP_MS)
        for (a,b), points in TRACKS.items()]
    return nav


def export_graph(folder, nav):
    """Write only a derived, versioned file. Concurrent workers see complete JSON."""
    destination = Path(folder) / GRAPH_FILE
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

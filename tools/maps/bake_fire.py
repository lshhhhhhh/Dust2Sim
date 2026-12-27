"""Attach measured 64 Hz fire cells to a throw catalogue. Offline only.

Run after building the base catalogue. --demos contains JSON files named by
the first 16 SHA-256 digits of each original DEM. --server is the JSON from
the Inferno probe. No source DEMs or player IDs are packaged with the game.
"""
import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
import statistics


def read(p):
    return json.loads(p.read_bytes())


def timings(paths):
    """Median first appearance by cell rank for the opposite grenade type."""
    by_side = defaultdict(list)
    for path in sorted(paths):
        for f in read(path)["Fires"]:
            if f["Side"] not in (2, 3):
                continue
            if max(len(s["Points"]) for s in f["Data"]) != 16:
                continue
            by_side[f["Side"]].append([next(s["T"] for s in f["Data"]
                                            if len(s["Points"]) > i) for i in range(16)])
    return {side: list(map(statistics.median_low, zip(*rows))) for side, rows in by_side.items()}


def spread(states):
    # Keep cell births. Extinguishes in a demo may have been caused by smoke
    # or round cleanup. Each new match supplies its own smoke and expiry.
    points = {}
    for state in states:
        for p in state["Points"]:
            points.setdefault(tuple(p), state["T"])
    out = [[t, *p] for p, t in points.items()]
    if not out or out[0][0] or len(out) > 16:
        raise ValueError("Incomplete fire or multiple entities")
    return out


def recorded(row, demo, clocks):
    track = row["track"]
    release = row["release"]
    ignition = release + track[-1][0]
    shot, = [s for s in demo["Flights"] if s["Start"] == release and s["End"] == ignition
             and math.dist(s["From"], track[0][1:]) < 1]
    f, = [f for f in demo["Fires"] if f["Start"] == ignition and f["Owner"] == shot["Owner"]]
    if f["Side"] != shot["Side"] or f["Side"] not in (2, 3):
        raise ValueError("Invalid shooter")
    side = "T" if shot["Kind"] == "Molotov" else "CT"
    other = "CT" if side == "T" else "T"
    times = clocks[3 if other == "CT" else 2]
    cells = spread(f["Data"])
    if math.dist(cells[0][1:], f["Origin"]) > 1:
        raise ValueError("Inconsistent ignition")
    return {"source": side, side: cells,
            other: [[times[i], *v[1:]] for i, v in enumerate(cells)]}


def bake(catalog, demos, server):
    clocks = timings(demos.glob("*.json"))
    for name, row in catalog.items():
        if row["kind"] != "fire":
            continue
        if "demo" in row:
            row["burn"] = recorded(row, read(demos / (row["demo"] + ".json")), clocks)
        else:
            entry = server[name]
            if [row["anchor"], row["target"]] != entry["nodes"]:
                raise ValueError("Outdated server survey for " + name)
            row["burn"] = {"source": "server", "build": entry["build"],
                           **{side: spread(entry[side]) for side in ("T", "CT")}}
            row["track"] = entry["track"]
            row["model"] = "server"
            row["travel_ticks"] = math.floor(row["track"][-1][0]*5/64 + .5)
    return catalog


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--demos", required=True, type=Path)
    p.add_argument("--server", type=Path)
    opts = p.parse_args()
    book = bake(read(opts.source), opts.demos, read(opts.server) if opts.server else {})
    if "B_FIRST_FIRE" in book:
        text = json.dumps(book, ensure_ascii=False, separators=(",", ":"))
    else:
        text = "{\n" + ",\n".join(json.dumps(k)+":"+json.dumps(v, ensure_ascii=False, separators=(",", ":"))
                                  for k, v in book.items()) + "\n}"
    opts.output.write_text(text + "\n", encoding="utf8")

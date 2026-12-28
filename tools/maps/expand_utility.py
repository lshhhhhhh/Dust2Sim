"""Extend a released catalogue from paired throws, without replacing old setups.

Run once per map, offline. Stage the resulting catalogue until all missing
smoke volumes are measured and the seat and replay suites have passed.
"""
import argparse
from collections import Counter, defaultdict
from functools import lru_cache
import json
import math
import os
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("map", choices=("dust2","inferno"))
    parser.add_argument("inputs", type=Path)
    parser.add_argument("fires", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    os.environ["CS2SIM_MAP"] = os.environ["DUST2SIM_MAP"] = args.map
    import build_utility as g
    from bake_fire import read, recorded, timings
    from cs2_map import WALK_GOAL, PACK, SCALE
    from league import cell_touches, HE_RADIUS, EFFECT_RADIUS, BODY_CENTRE, he_damage, flash_seconds
    from utility_lineups import LINEUPS
    from cover import baked_nodes, EYE, clear
    if args.map == "inferno":
        from build_inferno_utility import label
    else:
        label = g.label
    old = read(g.ROOT / (args.map+"_throws.json"))
    assert set(old) == set(LINEUPS)
    stats = defaultdict(Counter)
    rows = g.collect(args.inputs, audit=stats)
    clocks = timings(args.fires / (f.name[:16]+".json") for f in args.inputs.glob("*.json.gz"))
    def radar(x,y,z):
        return ((x-PACK.origin[0])/SCALE,(PACK.origin[1]-y)/SCALE,z/SCALE)

    # The target ID is only an aim reference for a real airborne burst.
    # Reject shots that cannot affect even one standing player on this map.
    def useful_burst(kind, point):
        flash = kind == 'flash'
        radius = EFFECT_RADIUS if flash else HE_RADIUS
        offset = EYE if flash else BODY_CENTRE
        for i in g.TREE.query_ball_point(PACK.world(point)[:2],radius*SCALE):
            x,y,z = g.XYZ[g.GROUND[i]]
            body = (x,y,z+offset)
            dist = math.dist(point,body)
            if (dist <= radius and clear(point,body) and
                    (flash_seconds(dist,0) if flash else he_damage(dist)) > 0):
                return True
        return False
    @lru_cache(maxsize=16)
    def demo(key):
        return read(args.fires / (key+".json"))

    def check(entry):
        if entry["kind"] in ("he","flash"):
            return useful_burst(entry["kind"],radar(*entry["track"][-1][1:]))
        if entry["kind"] != "fire":
            return True
        try:
            burn = recorded(entry, demo(entry["demo"]), clocks)
        except (ValueError, IndexError):
            # No unique complete cross-parser match. Try a different replay.
            return False
        cells = [radar(*xyz) for _,*xyz in burn["T"]]
        # Verify that at least one player position can actually be damaged.
        if not any(cell_touches(cell,tuple(g.XYZ[g.GROUND[i]]))
                   for cell in cells
                   for i in g.TREE.query_ball_point(PACK.world(cell)[:2], 120)):
            return False
        entry["burn"] = burn
        if args.map == "dust2" and entry["target"] == 1182 and entry["anchor"] in (3440,7026):
            entry["label"] = "猫道 → A 小箱顶火"
        return True

    book = g.catalogue(rows, calls=(), labels=label, initial=old, check=check, audit=stats)
    assert all(book[k] == v for k,v in old.items())
    missing = set()
    for name, row in book.items():
        counts = stats[row["kind"]]
        counts["total"] += 1
        counts["sources"] += len(row["sources"])
        counts["retained"] += int(name in old)
        target = row["target"]
        if WALK_GOAL[target] != target:
            counts["non_walk_target"] += 1
        if row["kind"] == "smoke" and target not in baked_nodes():
            missing.add(target)
    def compact(v):
        return json.dumps(v,ensure_ascii=False,separators=(",",":"))
    text = compact(book) if args.map=="inferno" else (
        "{\n"+",\n".join(compact(k)+":"+compact(v) for k,v in book.items())+"\n}")
    args.output.write_text(text+"\n",encoding="utf8")
    report = dict(map=args.map, demos=len(list(args.inputs.glob("*.json.gz"))),
                  counts=stats, missing_smoke=sorted(missing))
    args.output.with_suffix(".audit.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf8")
    print(dict(stats), len(missing), "new smoke volumes required")


if __name__ == "__main__":
    main()

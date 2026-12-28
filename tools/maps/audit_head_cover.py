"""Offline exhaustive audit of head-only sightlines. Use a fresh process per map."""
from pathlib import Path
import argparse
import hashlib
import math
import sys
import time
import json

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import map_catalog


def candidate_pairs(m, cover, cache, threads):
    # Discard packed visibility as a prefilter. Trace both directions directly
    # on the current mesh, including newly added climb and jump nodes.
    xyz = np.asarray(m.XYZ, dtype=np.float64)
    eyes = np.array([m.world(cover.eye(p)) for p in m.XYZ], dtype="<f4")
    mesh = m.ASSETS / (m.MAP_NAME + ".mesh")
    stamp = hashlib.sha256(mesh.read_bytes() + xyz.tobytes() +
                           repr((m.PACK.origin, m.SCALE, cover._DAMAGE_SAMPLES, cover.EYE)).encode()).hexdigest()
    if cache.exists():
        with np.load(cache) as f:
            if str(f["stamp"]) == stamp:
                return f["pairs"], int(f["visible"])
    def clear(a, b):
        flags = cover.MESH.is_visible_many(a, b, threads=threads).to_numpy().copy()
        hits = np.flatnonzero(flags)
        if len(hits):
            flags[hits] = cover.MESH.is_visible_many(b[hits], a[hits], threads=threads).to_numpy()
        return flags

    n = len(xyz)
    blocks = []
    count = 0
    for lo in range(0, n, 64):
        hi = min(n, lo+64)
        # Eye rays are symmetric, but torso coverage is directional.
        i, j = np.nonzero(np.arange(lo, hi)[:, None] < np.arange(n)[None, :])
        i += lo
        ok = clear(eyes[i], eyes[j])
        a, b = i[ok], j[ok]
        count += 2*len(a)
        src = np.concatenate((a, b))
        dst = np.concatenate((b, a))
        for _, lateral, height in cover._DAMAGE_SAMPLES[1:]:
            if not len(src):
                break
            dx, dy, _ = (xyz[dst]-xyz[src]).T
            width = np.hypot(dx, dy)
            factor = lateral/(m.SCALE * np.where(width > 0, width, 1.))
            x, y, z = xyz[dst].T
            aim = np.column_stack((m.PACK.origin[0] + (x+dy*factor)*m.SCALE,
                                   m.PACK.origin[1] - (y-dx*factor)*m.SCALE,
                                   (z+height/m.SCALE)*m.SCALE)).astype("<f4")
            keep = ~clear(eyes[src], aim)
            src, dst = src[keep], dst[keep]
        blocks.append(np.column_stack((src, dst)).astype(np.int32))
        if lo % 1024 == 0:
            print(m.MAP, hi, '/', n, count, sum(map(len, blocks)), flush=True)
    pairs = np.vstack(blocks)
    np.savez_compressed(cache, stamp=stamp, visible=count, pairs=pairs)
    return pairs, count

def verify(task):
    key, chunk = task
    map_catalog.select_map(key)
    import cs2_map as m
    import cover
    from league import high_cover_target, _ray
    from bodies import bullet_entry
    xyz = tuple(map(tuple, m.XYZ))
    result = np.empty((len(chunk), 4), dtype=np.int32)
    for k, (a, b) in enumerate(chunk.tolist()):
        start, feet = xyz[a], xyz[b]
        eye = cover.eye(start)
        extra = high_cover_target(start, feet)
        if extra is None:
            raise ValueError(("batched and scalar collision disagree", a, b))
        def trace(p):
            axis = _ray(eye, p)
            entry = bullet_entry(eye, axis, feet) if axis else None
            if entry is None:
                return 0
            surface = tuple(x+y*(entry[0]+1e-6) for x,y in zip(eye, axis))
            return entry[1] if cover.clear(eye, surface) else 0
        group, point = extra
        first = trace(cover.eye(feet))
        use = trace(point) if group != 1 else first
        if not first or not use or (group != 1 and use != group):
            raise ValueError(("unreachable impact", a, b, group, use, first))
        result[k] = a, b, group, first
    return result


def probe(m, cover, observer, target):
    """Count clear first impacts for a pair of positions, not screen area or hit chance."""
    from league import _ray, high_cover_target
    from bodies import bullet_entry
    start = cover.eye(observer)
    dx, dy = target[0]-start[0], target[1]-start[1]
    scale = (math.hypot(dx, dy) or 1.) * m.SCALE
    def impact(offset, height):
        point = (target[0]+dy*offset/scale, target[1]-dx*offset/scale,
                 target[2]+height/m.SCALE)
        axis = _ray(start, point)
        entry = bullet_entry(start, axis, target) if axis else None
        if entry is None:
            return 0
        surface = tuple(x+y*(entry[0]+1e-6) for x,y in zip(start,axis))
        return entry[1] if cover.clear(start,surface) else 0
    head = [impact(x, z) for z in (57.6,60.8,64,67.2,70.4) for x in (0,-2.4,2.4,-4.8,4.8)]
    upper = [impact(x, z) for z in (47,49,51,53,55) for x in (0,-3,3,-6,6,-9,9,-12,12)]
    extra = high_cover_target(tuple(observer),tuple(target))
    def summary(count, total):
        return dict(clear=count, samples=total, pct=round(100*count/total,2))
    return dict(map=m.MAP, high_cover_group=extra[0] if extra else None,
                head=summary(head.count(1),len(head)),
                upper=summary(sum(k in (2,4,5) for k in upper),len(upper)),
                chest=upper.count(2), shoulders=upper.count(4)+upper.count(5))


def main():
    from concurrent.futures import ProcessPoolExecutor
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("map", choices=map_catalog.MAPS)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path)
    mode.add_argument("--probe", type=int, nargs=2, metavar=("FROM", "TO"))
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("--jobs must be positive")
    map_catalog.select_map(args.map)
    import cs2_map as m
    import cover
    if args.probe:
        a,b = args.probe
        if a == b or not all(0 <= n < len(m.XYZ) for n in (a,b)):
            parser.error("choose two different valid node IDs")
        print(json.dumps(probe(m,cover,m.XYZ[a],m.XYZ[b]), indent=2))
        return
    start = time.perf_counter()
    args.out.mkdir(exist_ok=True, parents=True)
    pairs, visible = candidate_pairs(m, cover, args.out/(args.map+".npz"), args.jobs)
    tasks = [(args.map, pairs[i:i+4096]) for i in range(0, len(pairs), 4096)]
    results = []
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        for i, x in enumerate(pool.map(verify, tasks)):
            results.append(x)
            if i%10 == 0:
                print(m.MAP, i+1, "/", len(tasks), "chunks verified", flush=True)
    rows = np.vstack(results)
    n = len(m.XYZ)
    hdr = dict(map=m.MAP, nodes=n, ordered=n*(n-1), eye_visible=visible,
               head_sample_only=len(rows), upper=int(np.sum(rows[:,2]!=1)),
               head_only=int(np.sum(rows[:,2]==1)),
               uphill_body_first=int(np.sum(rows[:,3]!=1)),
               targets=int(len(np.unique(rows[:,1]))),
               targets_with_upper=int(len(np.unique(rows[rows[:,2]!=1,1]))))
    np.savez_compressed(args.out/(args.map+"-rays.npz"), rows=rows)
    (args.out/(args.map+"-audit.json")).write_text(json.dumps(hdr, indent=2)+"\n", encoding="utf8")
    print(hdr, round(time.perf_counter()-start, 2), flush=True)


if __name__ == "__main__":
    main()

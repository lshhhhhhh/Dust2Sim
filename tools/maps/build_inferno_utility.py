"""Compile Inferno setup hints and anonymous GOTV samples into the shared format.

A named setup must have a complete, unobstructed flight. Prefer an actual
GOTV sample at the requested landing. Otherwise search direct ballistic arcs
offline, never grant a throw for an origin/target pair alone. Keep the source
of every trajectory explicit. No geometry search is performed during play.
"""
import argparse
from collections import Counter
import json
import math
import os
from pathlib import Path

os.environ["CS2SIM_MAP"] = "inferno"
import build_utility as g
from cs2_map import ENTRANCES, SITES

POINTS = {i: tuple(g.XYZ_CS[i]) for i in g.GROUND}
HINTS = json.loads(Path(__file__).with_name("inferno_setups.json").read_bytes())


def clear(a, b):
    return a == b or g.clear(a, b) and g.clear(b, a)


def flight(a, b, frames):
    """Sample a 320 units/s² parabola with a sweep around the grenade."""
    seconds = frames / 64
    dx, dy, dz = (v-u for u, v in zip(a, b))
    length = math.hypot(dx, dy)
    h = 160 * seconds**2
    speed = math.hypot(dx, dy, dz+h) / seconds
    if not 150 <= speed <= 995 or length < 20:
        return
    scale = 2 / length
    track = []
    for tick in [*range(0, frames, 3), frames]:
        u = tick / frames
        point = (a[0]+dx*u, a[1]+dy*u, a[2]+dz*u+h*u*(1-u))
        point = tuple(round(x, 3) for x in point)
        if track and not clear(track[-1][1:], point):
            return
        track.append((tick,*point))
    for x,y,z in ((0,0,2),(0,0,-2),(-dy*scale,dx*scale,0),(dy*scale,-dx*scale,0)):
        last = None
        for _,px,py,pz in track:
            p = (px+x,py+y,pz+z)
            if last and not clear(last, p):
                return
            last = p
    return track


def solve(spec, goal, anchors):
    kind = spec["kind"]
    times = {"he":[104], "flash":[104], "fire":range(34,134,4),
             "smoke":range(40,365,6)}[kind]
    duration = spec["seconds"]*64
    times = sorted(times,key=lambda t:abs(t-duration))
    heights = {"smoke":[7], "fire":[4], "he":[18,36,6,60,95,118], "flash":[48,76,100,16,144,196]}[kind]
    for node in anchors:
        src = POINTS[node]
        for start in (60, 99):
            a = g.lift(src,start)
            if not clear(g.lift(src,60), a):
                continue
            for end in heights:
                b = g.lift(POINTS[goal], end)
                if not clear(g.lift(POINTS[goal], 5), b):
                    continue
                for t in times:
                    track = flight(a,b,t)
                    if track:
                        return dict(source=node,src=src,track=track)


def valid(row):
    return all(0 < b[0]-a[0] and math.dist(a[1:],b[1:])*64 <= 1100*(b[0]-a[0])
               and clear(a[1:],b[1:]) for a,b in zip(row["track"],row["track"][1:]))


def pop_flash(spec):
    """One ground impact in front of the half wall; positions are in CS units."""
    a = g.lift(POINTS[spec["source"]],60)
    b = POINTS[spec["target"]]
    tick = spec["bounce_tick"]
    z = spec["bounce_height"]
    t, after = tick/64, (104-tick)/64
    vx,vy = ((b[i]-a[i])/(t+.45*after) for i in (0,1))
    vz = (z-a[2])/t+160*t
    x,y = a[0]+vx*t,a[1]+vy*t
    if not 150 < math.hypot(vx,vy,vz) < 995 or clear((x,y,z),(x,y,z-2.3)):
        raise ValueError("Check flash velocity or missing floor at the bounce")
    track = []
    for frame in range(105):
        u = min(t,frame/64)
        r = frame/64-u
        track.append([frame, a[0]+vx*(u+.45*r), a[1]+vy*(u+.45*r),
                      a[2]+vz*u-160*u*u+.45*(320*t-vz)*r-160*r*r])
    for dx,dy,dz in ((2,0,0),(-2,0,0),(0,2,0),(0,-2,0),(0,0,2),(0,0,-2)):
        path = [(x+dx,y+dy,z+dz) for _,x,y,z in track]
        if not all(clear(a,b) for a,b in zip(path,path[1:])):
            raise ValueError("Blocked flash")
    # The replay has 102 server ticks for an eight-turn fuse. Keep the
    # exact impact and both endpoints without needing 105 output frames.
    return [track[i] for i in sorted(set(range(0,105,3)) | set(range(0,105,13)) | {tick})]


def snapped_track(row,goal):
    track = row["track"]
    if row["target"] == goal and valid(row):
        return track
    # As for the Dust II catalogue, a snapped endpoint can turn the last
    # segment into a single-tick spike. Recheck speed and geometry together.
    if row["kind"] not in ("smoke","fire") or math.dist(POINTS[row["target"]],POINTS[goal])>48:
        raise ValueError("New landing requires a reviewed trajectory")
    end = g.lift(POINTS[goal], 7 if row["kind"]=="smoke" else 4)
    for i in range(len(track)-2,0,-1):
        if track[-1][0]-track[i][0] > 12:
            break
        candidate = track[:i+1]+[[track[-1][0],*end]]
        if valid(dict(track=candidate)):
            return candidate
    raise ValueError("Invalid last segment")


def compile_named(rows):
    names,used = {},set()
    index = {(r["demo"],r["demo_tick"]): r for r in rows}
    for name,spec in HINTS.items():
        kind,src,target = spec["kind"],spec["source"],spec["target"]
        if kind == "smoke" and target not in g.BAKED:
            raise ValueError(f"Missing smoke for {name} at {target}")
        if "demo" in spec:
            row = index[spec["demo"],spec["release"]]
            if (row["source"],row["kind"]) != (src,kind):
                raise ValueError("Mismatched demo release for "+name)
            track = snapped_track(row,target)
            origin = dict(demo=row["demo"],release=row["demo_tick"])
        elif "bounce_tick" in spec:
            track = pop_flash(spec)
            row = dict(source=src,src=POINTS[src],track=track)
            origin = dict(model="bounce")
        else:
            row = solve(spec,target,[src])
            if not row:
                raise ValueError("Blocked arc for "+name)
            track = row["track"]
            origin = dict(model="ballistic")
        sources = [n for n in g.setup(row) if (kind,n,target) not in used]
        if not valid(dict(track=track)) or src not in sources or target in sources:
            raise ValueError("Invalid flight for "+name)
        used.update((kind,n,target) for n in sources)
        names[name] = dict(label=spec["label"],kind=kind,target=target,
                           travel_ticks=math.floor(track[-1][0]*5/64+.5),
                           sources=sources,anchor=src,track=track,**origin)
    return names


def label(node):
    places = {"香蕉道":"banana","中路":"mid","中路顶":"top_mid","侧道":"alt_mid",
              "公寓":"apartments","阳台":"balcony","A 小":"short","拱门":"arch",
              "锅炉房":"boiler","书房":"library","大坑":"pit","棺材":"coffins","教堂":"ruins"}
    loc = {k: ENTRANCES[v] for k,v in places.items()}
    loc.update({"A 包点": SITES["A"], "B 包点": SITES["B"]})
    return min(loc,key=lambda k: math.dist(g.XYZ_CS[node],g.XYZ_CS[loc[k]]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    parser.add_argument("output",type=Path)
    args = parser.parse_args()
    rows = g.collect(args.folder)
    named = compile_named(rows)
    print("Presets",len(named), "named", sum("demo" in v for v in named.values()), "from demos")
    data = g.catalogue([r for r in rows if valid(r)], calls=(), labels=label, initial=named,
                       limits=[("fire",28),("flash",28),("he",20)])
    print(Counter(r["kind"] for r in data.values()))
    args.output.write_text(json.dumps(data,ensure_ascii=False,separators=(",",":"))+"\n",encoding="utf8")

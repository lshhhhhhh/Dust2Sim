"""Bake Dust II's ranked throw catalogue from anonymous release/detonation pairs.

Run offline with extract_utility.py's directory. The game reads only the
resulting table; no numpy, scipy, DEM parser or network is used in a match.
"""
import argparse
from collections import Counter
import gzip
import json
import math
from pathlib import Path
import sys

import numpy as np
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import cover
from cs2_map import MAP, XYZ, world, WALK_GOAL, AIR_NEXT, EDGES

XYZ_CS = np.asarray([world(p) for p in XYZ])
GROUND = [i for i, goal in enumerate(WALK_GOAL) if i == goal and i not in AIR_NEXT]
TREE = cKDTree(XYZ_CS[GROUND, :2])
# A thrower needs somewhere to stand. A projectile does not. Exclude
# synthetic in-flight samples, but keep ledges and otherwise isolated props.
LANDINGS = [i for i in range(len(XYZ)) if i not in AIR_NEXT]
LANDING_TREE = cKDTree(XYZ_CS[LANDINGS, :2])
BURST_TREE = cKDTree(XYZ_CS[LANDINGS])
BAKED = (set(json.loads(Path(__file__).with_name('dust2_smoke_anchors.json').read_bytes()))
         if MAP == "dust2" else set(cover.baked_nodes()))
clear = cover.MESH.is_visible


def lift(p, h):
    return (float(p[0]), float(p[1]), float(p[2]+h))


def compact(path):
    """Retain bounce corners and at least one sample every 8 server ticks."""
    keep = [0]
    while keep[-1] < len(path)-1:
        a = keep[-1]
        b = min(a+8, len(path)-1)
        while b > a+1:
            if all(math.dist(path[j], tuple(s+(e-s)*(j-a)/(b-a) for s,e in zip(path[a],path[b]))) < 1.6
                   for j in range(a+1,b)):
                break
            b -= 1
        keep.append(b)
    return [[i,*path[i]] for i in keep]


def candidate(row, skips):
    kind, src, path = row['kind'], row['src'], row['path']
    dst = path[-1]
    if math.dist(src[:2], dst[:2]) < 180 or abs(len(path)-1-row['flight'])>1:
        skips['distance/time'] += 1
        return
    if not 26 <= path[0][2]-src[2] <= 103:
        skips['release'] += 1
        return
    # Map a jumping release to the floor under the player, never to the
    # other side of a door. Check both stance and the hand-to-flight link.
    possible = []
    for i in TREE.query_ball_point(src[:2], 50):
        node = GROUND[i]
        a = XYZ_CS[node]
        if not -12 <= src[2]-a[2] <= 71:
            continue
        if not clear(lift(a,40), lift(src,40)) or not clear(lift(a,60),path[0]):
            continue
        possible.append((math.dist(a[:2],src[:2]) + abs(src[2]-a[2])*.32,node))
    if not possible:
        skips['origin'] += 1
        return
    od, source = min(possible)
    possible = []
    for i in LANDING_TREE.query_ball_point(dst[:2], 40):
        node = LANDINGS[i]
        b=XYZ_CS[node]
        dz=dst[2]-b[2]
        # HE and flash keep the actual XYZ in the tape. The target ID is
        # just a nearby aiming reference, not a floor under the burst.
        if kind in ('fire','smoke') and not -6 <= dz <= (24 if kind=='smoke' else 32):
            continue
        end=lift(b,7 if kind=='smoke' else 4)
        goal=lift(dst,5 if kind=='fire' else 1)
        if not clear(goal,end):
            continue
        d=math.dist(dst[:2],b[:2])
        possible.append((d+(.4 if kind in ('smoke','fire') else .01)*abs(dz-6)
                         -(12 if kind=='smoke' and node in BAKED else 0),node))
    if not possible and kind in ('he','flash'):
        # A pop over a wall or roof may have no navigation point directly
        # below it. Pick a visible aim reference, never move the explosion.
        from league import HE_RADIUS, EFFECT_RADIUS, SCALE
        radius = (HE_RADIUS if kind == "he" else EFFECT_RADIUS)*SCALE
        checked = 0
        while checked < len(LANDINGS) and not possible:
            size = min(len(LANDINGS), max(8, checked*4))
            distances, indices = BURST_TREE.query(dst,k=size,distance_upper_bound=radius)
            for distance,i in zip(distances[checked:],indices[checked:]):
                if not math.isfinite(distance):
                    break
                node = LANDINGS[i]
                if clear(dst,lift(XYZ_CS[node],4)):
                    possible.append((float(distance),node))
                    break
            if not math.isfinite(distances[-1]):
                break
            checked = size
    if not possible:
        skips['target'] += 1
        return
    td,target=min(possible)
    track=compact(path)
    if kind in ('smoke','fire'):
        # Land on the exact advertised node. The final short connection must
        # clear the mesh as well, even around a crate or at a stair.
        last=lift(XYZ_CS[target],7 if kind=='smoke' else 4)
        if not clear(track[-2][1:],last):
            skips['last']+=1
            return
        track[-1][1:]=[round(v,2) for v in last]
    if not all(clear(a[1:],b[1:]) for a,b in zip(track,track[1:])):
        skips['flight'] += 1
        return
    return dict(kind=kind,source=source,target=target,src=src,side=row['side'],
                dest=dst,demo_tick=row['t'],ticks=math.floor(row['flight']*5/64+.5),quality=round(od+td,2),track=track)


def collect(folder, *, audit=None):
    skips=Counter()
    result=[]
    for f in sorted(folder.glob('*.json.gz')):
        for row in json.loads(gzip.decompress(f.read_bytes())):
            skips[row['kind']] += 1
            reasons=Counter()
            sample=candidate(row,reasons)
            skips.update(reasons)
            if audit is not None:
                audit[row['kind']].update(reasons or ['mapped'])
            if sample:
                result.append(dict(sample,demo=f.name[:16]))
    print('Input and rejected:',skips,flush=True)
    print('Mapped',Counter(p['kind'] for p in result),flush=True)
    return result

# Familiar calls remain searchable. Coordinates are selection hints only.
# Every selected pair and flight (including flight time) comes from one demo.
CALLS = [
    ("A_CAR_FIRE","A 大 → 车位火", (1110,1040,0), (1749,2054,3)),
    ("A_CROSS_SMOKE","A 大 → 过点烟", (960,1100,0), (1200,2160,2)),
    ("A_CAR_SMOKE","A 平台 → 车位烟", (680,2680,96), (1750,2090,3)),
    ("A_LONG_FLASH","A 门外 → 抢大闪", (620,-210,0), (640,840,1)),
    ("B_BACK_FIRE","B 洞 → 后平台火", (-2000,1330,32), (-1929,2882,32)),
    ("B_SITE_FLASH","B 洞 → 包点闪", (-2080,1160,32), (-1668,2601,6)),
    ("B_DOORS_SMOKE","B 洞 → B 门烟", (-1788,1024,39), (-1300,2249,4)),
    ("B_WINDOW_SMOKE","B 洞 → B 窗烟", (-1720,1080,32), (-1280,2680,130)),
    ("CT_SMOKE","Xbox → 警家烟", (-300,1320,-50), (-200,2120,-127)),
    ("MID_DOORS_SMOKE","Xbox → 中门烟", (-400,1300,-115), (-438,1670,-125)),
    ("MID_DOORS_FLASH","Xbox → 中门闪", (-400,1300,-115), (-438,1670,-125)),
    ("XBOX_SMOKE","匪家 → Xbox 烟", (-300,-1160,71), (-320,1440,-27)),
    ("T_MID_SMOKE","中路远点 → 中门烟", (-413,-113,0), (-439,1639,-125)),
    ("A_DOORS_FIRE","A 大 → A 门火", (1360,1280,-9), (600,640,1)),
    ("A_DOORS_HE","A 大 → A 门雷", (1360,1280,-9), (640,560,1)),
    ("B_TUNNEL_FIRE","B 门 → B 洞火", (-1072,2368,0), (-2000,1640,31)),
    ("B_ENTRY_SMOKE","B 洞 → 洞口烟", (-1788,1024,39), (-1920,1920,0)),
    ("B_ENTRY_HE","B 洞 → 洞口雷", (-1707,985,34), (-1880,1920,0)),
    ("CT_MID_HE","警家 → 中门雷", (-160,2160,-126), (-430,1640,-125)),
    ("A_SHORT_SMOKE","A 平台 → A 小烟", (1360,2520,62), (412,1930,96)),
]

# Coordinates also give each variant a short, approximate radar callout.
AREAS = [
    ("匪家",-720,-850,115), ("匪家",-240,-950,85), ("匪家",200,-650,20),
    ("A 门外",540,30,0), ("A 门",620,580,0), ("蓝箱",690,970,0),
    ("A 大",1140,1020,0), ("A 大",1390,1410,-8), ("大坑",1630,650,-100),
    ("A 大",1410,1800,0), ("车位",1690,2040,5), ("过点",1180,2180,0),
    ("A 坡",1310,2460,55), ("A 平台",920,2640,96), ("A 包点",1090,2480,98),
    ("A 小",570,2300,98), ("A 小",373,1920,96), ("A 小楼梯",268,1625,24),
    ("A 小",30,1440,1), ("A 小",0,1000,2), ("中路远点",-410,-125,0),
    ("中路",-290,510,0), ("中路",-480,950,-90), ("Xbox",-411,1370,-100),
    ("中门",-430,1660,-125), ("中门外",-490,2000,-125), ("警家",147,2310,-120),
    ("警家",-156,2140,-125), ("警家",535,2270,-118),
    ("B 区外",-863,2277,-61), ("B 门",-1270,2250,5), ("B 窗",-1322,2680,124),
    ("B 包点",-1710,2570,7), ("B 后平台",-1920,2840,32), ("B 车",-1570,2000,0),
    ("B 洞口",-1913,1930,1), ("B 洞",-1970,1480,32), ("B 洞",-1780,1080,32),
    ("B 洞外",-1760,458,27), ("B 一层",-1060,1390,-111),
    ("B 洞外",-1620,-350,64), ("B 区外",-1050,2580,21),
]


def label(node):
    return min(AREAS, key=lambda a:math.dist(a[1:],XYZ_CS[node]))[0]


def setup(r):
    # A small connected set, never a rectangle through a wall or across a ledge.
    anchor=r['source']
    valid={anchor}
    for i in TREE.query_ball_point(r['src'][:2], 52):
        n=GROUND[i]
        if abs(XYZ_CS[n,2]-XYZ_CS[anchor,2]) > 12:
            continue
        if math.dist(XYZ_CS[n],XYZ_CS[anchor])>60:
            continue
        if all(clear(lift(XYZ_CS[n],h),lift(XYZ_CS[anchor],h)) for h in (18,48,60)) and clear(lift(XYZ_CS[n],60),r['track'][0][1:]):
            valid.add(n)
    reached={anchor}
    todo=[anchor]
    while todo:
        a=todo.pop()
        for b in EDGES[a]:
            if b in valid and b not in reached and a in EDGES[b]:
                reached.add(b)
                todo.append(b)
    return sorted(reached)


def catalogue(rows, *, calls=CALLS, labels=label, initial=None, check=None, audit=None):
    names=dict(initial or {})
    used={(r["kind"],n,r["target"]) for r in names.values() for n in r["sources"]}
    def add(r, name, desc, count):
        # Count all real attempts for popularity, but only export smooth
        # tracks that clear the map after final node snapping.
        if name in names:
            return False
        track=r["track"]
        # Engine detonation coordinates and a snapped landing can differ
        # from the last projectile tick. Avoid a one-frame lateral jump.
        for i in range(len(track)-1):
            if math.dist(track[i][1:],track[i+1][1:])*64 > 1100*(track[i+1][0]-track[i][0]):
                while i>0 and math.dist(track[i][1:],track[-1][1:])*64 > 1100*(track[-1][0]-track[i][0]):
                    i -= 1
                if track[-1][0]-track[i][0]<=8 and clear(track[i][1:],track[-1][1:]):
                    track=track[:i+1]+[track[-1]]
                break
        if any(math.dist(a[1:],b[1:])*64>1100*(b[0]-a[0]) for a,b in zip(track,track[1:])):
            return False
        if not all(clear(b[1:],a[1:]) for a,b in zip(track,track[1:])):
            return False
        nodes=setup(r)
        keys={(r['kind'],n,r['target']) for n in nodes}
        if used & keys or r['target'] in nodes:
            return False
        entry=dict(label=desc,kind=r['kind'],target=r['target'],travel_ticks=r['ticks'],
                         sources=nodes,anchor=r['source'],demo=r['demo'],release=r['demo_tick'],
                         support=count,track=track)
        if check is not None and not check(entry):
            return False
        used.update(keys)
        names[name]=entry
        return True
    for kind in ('smoke','fire','flash','he'):
        subset=[r for r in rows if r['kind']==kind and r['ticks']>=3]
        if not subset:
            continue
        stats = audit[kind] if audit is not None else Counter()
        stats["short_flight"] += sum(r["kind"] == kind and r["ticks"] < 3 for r in rows)
        scales=np.array([100,100,42,76,76,45])
        def point(source, r):
            end = r['track'][-1][1:] if kind in ('he','flash') else XYZ_CS[r['target']]
            return np.r_[XYZ_CS[source],end]
        points=np.array([point(r['source'], r) for r in subset])
        tree=cKDTree(points/scales)
        support=tree.query_ball_point(points/scales,1.20,return_length=True)
        selected=set()
        for entry in names.values():
            if entry["kind"] == kind:
                selected.update(tree.query_ball_point(point(entry["anchor"], entry)/scales,2.1))
        for name,desc,origin,target in calls:
            if name in names or not name.endswith('_'+kind.upper()):
                continue
            d1=np.linalg.norm(points[:,:3]-origin,axis=1)
            d2=np.linalg.norm(points[:,3:]-target,axis=1)
            candidates=np.where((d1<=185)&(d2<=155)&(np.abs(points[:,5]-target[2])<46))[0]
            if not len(candidates):
                raise ValueError('No matching release for '+name)
            best=min(candidates,key=lambda i:d1[i]+1.5*d2[i]+subset[i]['quality']-.45*min(100,support[i]))
            if not add(subset[best], name, desc, int(support[best])):
                raise ValueError('Duplicate '+name)
            selected.update(tree.query_ball_point(points[best]/scales,2.1))
        rank=sorted(range(len(subset)),key=lambda i:-(support[i]**.8)/(1+max(0,subset[i]['quality'])/110))
        for i in rank:
            if i in selected:
                stats['represented'] += 1
                continue
            if support[i]<3:
                stats['low_support'] += 1
                continue
            r=subset[i]
            desc=labels(r['source'])+' → '+labels(r['target'])+dict(he='雷',smoke='烟',fire='火',flash='闪')[kind]
            if add(r,f"{kind.upper()}_{r['source']}_{r['target']}",desc,int(support[i])):
                stats['added'] += 1
                selected.update(tree.query_ball_point(points[i]/scales,2.1))
            else:
                stats['rejected_setup'] += 1
    return names


if __name__=='__main__':
    if MAP != "dust2":
        raise SystemExit("For Inferno, run build_inferno_utility.py instead.")
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('output',type=Path)
    options=parser.parse_args()
    catalog=catalogue(collect(options.folder),initial=json.loads((ROOT/'dust2_throws.json').read_bytes()))
    options.output.write_text('{\n'+',\n'.join(json.dumps(k)+':'+json.dumps(v,ensure_ascii=False,separators=(',',':'))
        for k,v in catalog.items())+'\n}\n', encoding='utf8')
    print('Presets', Counter(r['kind'] for r in catalog.values()))

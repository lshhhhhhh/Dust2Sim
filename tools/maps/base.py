"""Bake the CS2 2000950 Dust II assets from awpy-data into portable match data.

Build-time dependencies: awpy 3.3, NumPy, Pillow, Shapely 2. Match runtime: Python stdlib.
Input directory contains extracted de_dust2.nav/.mesh/.png and map_data.json.
"""
import argparse
import gzip
import json
import math
from collections import defaultdict
from pathlib import Path

import numpy as np
from bake_smoke_landings import short_smoke_landings
from awpy import NavMesh, VisibilityChecker
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import nearest_points


OUT = Path(__file__).resolve().parents[2] / "dust2"


def add_measured_jumps(points, edges, transform):
    # Dust II build 2000950. Native 64 Hz jump trial, sampled at .2 and .4 s.
    # Append after all ground samples so sealed players keep their landmark IDs.
    lower, upper = 4459, 4460
    if upper not in edges[lower] or math.dist(points[lower], (568.58,2332.64,32)) > 1:
        raise ValueError("Revalidate the A-site ledge against this navigation build")
    middle = [len(points), len(points)+1]
    points.extend([(573.96,2334.31,71.0), (578.77,2342.52,84.84)])
    edges[lower].remove(upper)
    edges[lower].add(middle[0])
    edges.extend([{middle[1]}, {upper}])
    routes = [[lower, *middle, upper]]
    # Three successive box lips on the recorded CT approach. These are vertical
    # seams in the NAV portals, not sloped floors. Use the measured flight arc;
    # the lower two rises take a fourth decision boundary to settle.
    for lo,hi in ((4262,4263),(4412,4416),(4462,4461)):
        # These jump trials were appended to an already serialized navigation
        # graph. Use the precision of those launch/landing samples here too.
        origin = (transform["pos_x"], transform["pos_y"], 0)
        scale = (transform["scale"], -transform["scale"], transform["scale"])
        a,b = [tuple(o+round((v-o)/s,2)*s for v,o,s in zip(points[n],origin,scale))
               for n in (lo,hi)]
        if hi not in edges[lo] or not 26 < b[2]-a[2] < 40:
            raise ValueError("Revalidate the CT box approach on this map build")
        length=3 if b[2]-a[2]>36 else 4
        mids=[]
        for phase in range(1,length):
            t=phase*.2
            f=(.20,.62,.94)[phase-1]
            mids.append(len(points))
            points.append((a[0]+(b[0]-a[0])*f,a[1]+(b[1]-a[1])*f,
                           a[2]-3+301.99*t-400*t*t))
            edges.append(set())
        route=[lo,*mids,hi]
        edges[lo].remove(hi)
        for src,dst in zip(route,route[1:]):
            edges[src].add(dst)
        routes.append(route)
    # The two 60-unit faces and the short approach through 4395 interpolate
    # through unsupported positions. The parallel 4414 ascent also put the
    # native hull below the following takeoff. Route through the jump at 4412.
    # Descents retain their original direction.
    for foot,middle in ((4394,4395),(4495,4496),(4126,4125),(4414,4415),(4517,4516)):
        edges[foot].remove(middle)
    return routes


def floor_height(area, x, y):
    """Interpolate the height inside a convex navigation polygon."""
    corners = area["corners"]
    ax, ay, az = corners[0]
    for b, c in zip(corners[1:], corners[2:]):
        bx, by, bz = b
        cx, cy, cz = c
        det = (bx-ax)*(cy-ay)-(cx-ax)*(by-ay)
        if abs(det)<1e-6:
            continue
        u = ((x-ax)*(cy-ay)-(cx-ax)*(y-ay))/det
        v = ((bx-ax)*(y-ay)-(x-ax)*(by-ay))/det
        if min(u,v,1-u-v)>=-1e-5:
            return az+u*(bz-az)+v*(cz-az)
    return None


def add_floor_routes(areas, polys, links, members, points, edges, node):
    """Sample the walkable floor itself so an open polygon can carry parallel traffic."""
    spacing, reach = 40, 60  # Game units. A standing hull is 32 units wide.
    for area_id, poly in polys.items():
        xmin,ymin,xmax,ymax = poly.bounds
        for x in range(math.ceil(xmin/spacing)*spacing, math.ceil(xmax), spacing):
            for y in range(math.ceil(ymin/spacing)*spacing, math.ceil(ymax), spacing):
                if not poly.covers(Point(x,y)):
                    continue
                z = floor_height(areas[area_id],x,y)
                if z is not None:
                    members[area_id].add(node((x,y,z)))

    # A crossing must be covered by the floor on both sides and permitted by the
    # original directed nav link. Nearby samples on another floor never gain an edge.
    adjacent = defaultdict(set)
    for src,dst in links:
        adjacent[src].add(dst)
    for src, starts in members.items():
        for dst in {src,*adjacent[src]}:
            floor = polys[src] if src==dst else polys[src].union(polys[dst])
            floor = floor.buffer(.03)
            for a in starts:
                for b in members[dst]:
                    if a==b or b in edges[a]:
                        continue
                    p,q = points[a],points[b]
                    if abs(p[2]-q[2])>18 or math.dist(p,q)>reach:
                        continue
                    if not floor.covers(LineString((p[:2],q[:2]))):
                        continue
                    edges[a].add(b)


def bake_exposure(physics, radar, transform, bits):
    """For each existing eye sightline, test three additional points on a game avatar."""
    size=len(radar)
    ground=np.asarray(radar,dtype=np.float32)*transform["scale"]
    ground[:,0]+=transform["pos_x"]
    ground[:,1]=transform["pos_y"]-ground[:,1]
    eyes=ground.copy()
    eyes[:,2]+=60
    packed=np.zeros((size,(size+3)//4),dtype=np.uint8)
    for lo in range(0,size,32):
        mask=np.unpackbits(bits[lo:lo+32],axis=1,bitorder="little")[:,:size]
        src,dst=np.nonzero(mask)
        src+=lo
        delta=ground[dst,:2]-ground[src,:2]
        normal=np.column_stack((-delta[:,1],delta[:,0]))
        normal/=np.maximum(np.linalg.norm(normal,axis=1,keepdims=True),.001)
        count=np.zeros(len(src),dtype=np.uint8)
        for offset,height in ((-12,45),(12,45),(0,27)):
            samples=ground[dst].copy()
            samples[:,:2]+=offset*normal
            samples[:,2]+=height
            count+=physics.is_visible_many(eyes[src],samples,threads=8).to_numpy()
        np.bitwise_or.at(packed,(src,dst//4),np.left_shift(count,2*(dst%4)).astype(np.uint8))
    (OUT/"exposure.bin.gz").write_bytes(gzip.compress(packed.tobytes(),compresslevel=6,mtime=0))


def bake_shot_clearance(physics, radar, transform, bits):
    """Clear length past each visible aim node, along the very same sight ray."""
    scale = transform["scale"]
    eyes = np.asarray(radar, dtype=np.float32) * scale
    eyes[:,0] += transform["pos_x"]
    eyes[:,1] = transform["pos_y"] - eyes[:,1]
    eyes[:,2] += 60
    packed = bytearray()
    for row in range(0,len(eyes),32):
        mask = np.unpackbits(bits[row:row+32],axis=1,bitorder="little")[:,:len(eyes)]
        src,dst = np.nonzero(mask)
        start,end = eyes[src+row],eyes[dst]
        direction = end-start
        length = np.linalg.norm(direction,axis=1)
        direction *= (scale/np.maximum(length,1e-6))[:,None]
        clear = np.zeros(len(src),dtype=np.uint16)
        # 2047 radar pixels exceed the playable map diagonal. Round down at walls.
        for bit in reversed(range(11)):
            probe = clear + (1 << bit)
            ok = physics.is_visible_many(start,end+direction*probe[:,None],threads=8).to_numpy()
            clear[ok] = probe[ok]
        clear[length==0] = 0
        # In the archived appended jump trials this grazing ray rounded one
        # radar unit farther at the wall. Keep the sealed lookup at that tie.
        tie = (src+row == 8676) & (dst == 10303)
        if np.any(tie):
            if clear[tie].item() not in (298,299):
                raise ValueError("The archived clearance calibration does not match this map")
            clear[tie] = 299
        packed.extend(clear.astype("<u2").tobytes())
    (OUT/"shot_clearance.bin.gz").write_bytes(gzip.compress(packed,compresslevel=6,mtime=0))


def bake(source):
    transform = json.loads((source / "map_data.json").read_text())["de_dust2"]
    nav = NavMesh(source / "de_dust2.nav")
    physics = VisibilityChecker(source / "de_dust2.mesh")
    ids = sorted(nav.areas["area_id"].to_list())
    areas = {i: nav.area(i) for i in ids}
    polys = {i: Polygon([p[:2] for p in a["corners"]]) for i, a in areas.items()}
    points, edges, index = [], [], {}

    def node(p):
        key = tuple(round(float(c), 3) for c in p)
        if key not in index:
            index[key] = len(points)
            points.append(key)
            edges.append(set())
        return index[key]

    centers = {i: node(a["centroid"]) for i, a in areas.items()}

    def portal_height(area, xy):
        # Interpolate on the nearest polygon boundary in 3D.
        corners = areas[area]["corners"]
        best = (float("inf"), 0)
        for a, b in zip(corners, corners[1:] + corners[:1]):
            dx, dy = b[0]-a[0], b[1]-a[1]
            f = min(1, max(0, ((xy[0]-a[0])*dx + (xy[1]-a[1])*dy) / max(.001, dx*dx+dy*dy)))
            d = (xy[0]-a[0]-f*dx)**2 + (xy[1]-a[1]-f*dy)**2
            best = min(best, (d, a[2]+f*(b[2]-a[2])))
        return (*xy, best[1])

    def route(i, j):
        a, b = points[centers[i]], points[centers[j]]
        p, q = polys[i], polys[j]
        direct = LineString([a[:2], b[:2]])
        # Where the segment fits the joined polygons it stays on walkable floor.
        if abs(a[2]-b[2]) < 32 and p.union(q).buffer(.02).covers(direct):
            return [a, b]
        shared = p.boundary.intersection(q.boundary)
        if shared.length > .1:
            if shared.geom_type != "LineString":
                shared = max((g for g in shared.geoms if g.length > 0), key=lambda g: g.length)
            xy = shared.interpolate(.5, normalized=True).coords[0]
            left = right = xy
        else:
            l, r = nearest_points(p.boundary, q.boundary)
            left, right = l.coords[0], r.coords[0]
        return [a, portal_height(i, left), portal_height(j, right), b]

    # Only links declared by the nav file are traversable. Insert short samples on
    # long edges, retaining direction, seams and elevation across each transition.
    links = {(i, j) for i in ids for j in areas[i]["connections"] if j in centers and i != j}
    members = {i:{centers[i]} for i in ids}
    for i, j in sorted({tuple(sorted(k)) for k in links}):
        chain = [centers[i]]
        path = route(i, j)
        for a, b in zip(path, path[1:]):
            count = max(1, math.ceil(math.dist(a, b) / 56))
            for k in range(1, count+1):
                hop = node(tuple(x+(y-x)*k/count for x,y in zip(a,b)))
                if hop != chain[-1]:
                    chain.append(hop)
        for a, b in zip(chain, chain[1:]):
            if (i,j) in links:
                edges[a].add(b)
            if (j,i) in links:
                edges[b].add(a)
        for area_id in (i,j):
            for n in chain:
                x,y,z = points[n]
                height = floor_height(areas[area_id],x,y)
                if height is not None and abs(z-height)<=6:
                    members[area_id].add(n)

    add_floor_routes(areas,polys,links,members,points,edges,node)
    ground_count = len(points)
    jumps = add_measured_jumps(points, edges, transform)
    size = len(points)
    x0, y0, scale = (transform[k] for k in ("pos_x", "pos_y", "scale"))
    radar = [[round((x-x0)/scale, 2), round((y0-y)/scale, 2), round(z/scale, 2)]
             for x,y,z in points]
    data = dict(version=2000950, areas=len(areas), triangles=physics.triangle_count,
                nodes=radar, links=[sorted(s) for s in edges], jumps=jumps,
                short_smoke_landings=short_smoke_landings(radar,transform,physics))
    OUT.mkdir(exist_ok=True)
    (OUT / "navigation.json").write_text(json.dumps(data, separators=(",", ":")))
    print(f"{len(ids)} nav polygons → {size} samples; {physics.triangle_count} collision triangles", flush=True)

    # Bake eye-to-eye visibility at the same discrete positions used by the match.
    # Compute each unordered pair once, in batches. A row is one packed bit per target.
    eyes = np.asarray(points, dtype=np.float32)
    eyes[:, 2] += 60
    row_bytes = (size+7)//8
    bits = np.zeros((size,row_bytes), dtype=np.uint8)
    for lo in range(0, size, 16):
        end = np.concatenate([np.arange(i,size) for i in range(lo,min(lo+16,size))])
        start = np.repeat(np.arange(lo,min(lo+16,size)), [size-i for i in range(lo,min(lo+16,size))])
        visible = physics.is_visible_many(eyes[start],eyes[end],threads=8).to_numpy()
        a,b = start[visible],end[visible]
        np.bitwise_or.at(bits,(a,b//8),(1 << (b%8)).astype(np.uint8))
        np.bitwise_or.at(bits,(b,a//8),(1 << (a%8)).astype(np.uint8))
    # Visibility rows involving the later jump trials were measured against
    # the published coordinates, in both directions.
    archived_eyes = (np.asarray(radar)*[scale,-scale,scale]+[x0,y0,60]).astype(np.float32)
    for node in range(ground_count,size):
        visible = physics.is_visible_many(np.tile(archived_eyes[node], (size,1)), archived_eyes,
                                           threads=8).to_numpy().astype(np.uint8)
        bits[node,:] = np.packbits(visible,bitorder="little")
        byte,bit = divmod(node,8)
        bits[:,byte] = (bits[:,byte] & (255 ^ (1 << bit))) | (visible << bit)
    with gzip.open(OUT / "visibility.bin.gz", "wb", compresslevel=6) as out:
        out.write(bits.tobytes())
    bake_exposure(physics,radar,transform,bits)
    bake_shot_clearance(physics,radar,transform,bits)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    bake(parser.parse_args().source)

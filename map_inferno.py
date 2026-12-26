"""Inferno 2000952. All setup hints are in game units (x, y, feet z)."""
import heapq
import json
import math
from pathlib import Path

# The public simulator coordinates stay on one common world scale across maps.
# Do not use the overview pixel scale for ranges, angles, or movement.
def world(p):
    return (-2476 + p[0]*4.4, 3239 - p[1]*4.4, p[2]*4.4)


def nearest(ground, pos):
    return min(ground, key=lambda n: math.dist(ground[n], pos))


# Measured on the 2000952 hull, using tools/maps/inferno_vip.py. The thin
# outer sill is lower than the rail. A single parabola over it is not legal.
VIP = (5973, 657)
LOW_WALL = (906., 69., 204.55)
SILL = (923., -29.8, 256.15)
BOILER_DOWN = ((860, 859), (859, 3330))

# The base walk survey only kept connected ground. These existing aim IDs
# also have standing support on top of the props (native player hull, feet).
B_SUPPORTS = {
    2438: (513.492,3145.016,210.325), 2406: (524.756,3072.636,263.156),
    2382: (525.108,3046.368,263.156),
    # Front lip of the lower coffin. Walk up from the rear landing.
    4947: (504.120,3096.220,212.971),
    1927: (626.396,2557.000,192.156), 1921: (587.368,2551.016,241.156),
    1852: (538.264,2505.256,279.156), 4361: (412.996,2524.000,281.156),
    1843: (385.232,2482.728,281.156),
}
B_TOPS = {"coffins_top":2382, "first_top":1852, "second_top":1843, "coffins_peek":4947}
B_WALKS = ((2406,2382), (4361,1843), (2438,4947))
# Directed edges with independent airtime and horizontal delays in 25ms steps.
# CT side -> low coffin -> high coffin. Site lip -> two steps -> oranges.
B_JUMPS = (
    (4962,2438,21,10), (8121,2438,21,0), (2438,8121,35,0),
    (2438,2406,19,0), (2406,2438,36,0),
    (1935,1927,20,7), (1980,1927,25,4), (1927,1935,35,0), (1927,1980,33,0),
    (1927,1921,20,7), (1921,1927,35,0), (1921,1852,23,4), (1852,1921,34,0),
    (1852,4361,29,0), (4361,1852,30,0),
    (2382,4773,40,0), (1852,1952,41,0), (1843,4318,41,0),
)


# Selected from the full-map TracePlayer survey. IDs remain on the original
# surfaces. In particular 4008 is reached from 3892, never from the floor.
A_SUPPORTS = {
    1362:(1875.512,235.736,220.156), 3816:(1881.496,506.512,220.156),
    1376:(1851.488,549.236,220.156), 1461:(2009.008,392.992,220.156),
    3892:(2032.988,371.520,220.156), 1484:(2013.496,248.496,209.156),
    4008:(2078.000,287.480,276.039), 1588:(2127.500,264.512,276.039),
    4106:(2047.992,656.508,220.156), 1609:(2072.764,688.012,220.156),
    4120:(2113.992,656.508,220.156),
}
A_TOPS = {"a_back_top":1609,"a_stack_top":1588,"a_center_top":1461,
          "a_low_top":1484,"a_sw_top":1362,"a_nw_top":1376}
A_WALKS = ((3816,1376),(1461,3892),(4008,1588),(4106,1609),(1609,4120))
# start, end, airborne steps, horizontal delay, feet tuck in world units
A_JUMPS = (
    (1401,1362,20,3,9),(3798,1362,20,5,9),(1362,3798,36,0,0),
    (1352,3816,19,0,9),(6867,3816,20,0,9),(3816,1352,36,0,0),
    (2736,1461,19,5,9),(1461,2736,36,0,0),
    (1527,3892,19,0,9),(1561,3892,19,0,9),(3892,1561,36,0,0),
    (6833,1484,20,3,0),(1484,6833,35,0,0),
    (3892,4008,21,0,9),(4008,3892,36,0,0),(4008,1561,41,0,0),
    (6893,4106,19,0,9),(1516,4106,19,5,9),(4106,6893,36,0,0),
    (1652,4120,19,0,9),(7069,4120,19,0,9),(4120,1652,36,0,0),
)


def _add_perches(nav, site, supports, walks, jumps):
    for i,(x,y,z) in supports.items():
        if (math.dist(world(nav["nodes"][i]),(x,y,z))>4 or nav["links"][i]
                or nav["walk_goal"][i]==i):
            raise ValueError(f"Recheck {site} support {i} on this navigation build")
        nav["nodes"][i]=[(x+2476)/4.4,(3239-y)/4.4,z/4.4]
        nav["walk_goal"][i]=i
    nav[site+"_perches"]=list(supports)
    for a,b in walks:
        nav["links"][a].append(b)
        nav["links"][b].append(a)
    for a,b,n,delay,tuck in jumps:
        nav["links"][a].append(b)
        edge = dict(start=a,end=b,kind="jump",duration_ms=n*25,delay=delay)
        if tuck:
            edge.update(duck=True,flight_ms=n*25,duration_ms=(n+4)*25)
        nav["sampled_edges"].append(edge)


def add_perches(nav):
    _add_perches(nav,"b",B_SUPPORTS,B_WALKS,((*row,0) for row in B_JUMPS))
    _add_perches(nav,"a",A_SUPPORTS,A_WALKS,A_JUMPS)


def vip_path(nodes):
    """One committed traversal with two real supports and a delayed vault."""
    first, last = [world(nodes[i]) for i in VIP]
    if math.dist(first, (920,160,162)) > 1 or math.dist(last, (930,-77,256)) > 1:
        raise ValueError("Recheck Inferno VIP route against this navigation build")
    points = [first]
    def leap(end, n, wait=0, stop=None):
        start = points[-1]
        for i in range(1,n+1):
            t = i/n
            f = min(1.,max(0.,(i-wait)/((stop or n)-wait)))
            points.append((start[0]+(end[0]-start[0])*f, start[1]+(end[1]-start[1])*f,
                           start[2]+(end[2]-start[2])*t+400*t*(1-t)*(n/40)**2))
        points[-1] = end
    leap(LOW_WALL, 23)
    points.extend([LOW_WALL]*4)
    leap(SILL, 20)
    points.extend([SILL]*4)
    # Step forward on descent so the full standing hull clears the overhang.
    leap(last, 30, wait=15, stop=26)
    return points


def map_points(nodes, aliases):
    ground = {i:world(p) for i,p in enumerate(nodes) if aliases[i] == i}
    node = lambda p: nearest(ground, p)
    sites = {"A":node((1920,375,161)), "B":node((520,2712,164))}
    # Five distinct standard starts from each team's entity group, snapped to the hull.
    spawns = [list(map(node, group)) for group in (
        [(-1520,431,-46),(-1491,490,-46),(-1531,544,-46),(-1587,441,-46),(-1596,579,-46)],
        [(2484,2300,141),(2297,2200,141),(2374,2172,141),(2493,2090,141),(2353,1977,141)])]
    guards = {"A":list(map(node,[(2490,-246,97),(1920,550,161),(1820,1300,160),
                                 (2320,900,155),(2160,30,128)])),
              "B":list(map(node,[(496,3200,166),(176,3050,163),(1040,2670,134),
                                 (440,2570,164),(730,2280,137)]))}
    entrances = {name:node(p) for name,p in {
        "banana":(400,1760,130),"mid":(760,600,99),"top_mid":(1410,580,125),
        "alt_mid":(420,-185,92),"apartments":(1610,-310,256),
        "balcony":(1950,-150,257),"short":(1480,85,134),"arch":(1800,1320,161),
        "vip_start":(920,160,162),"vip":(930,-77,256),"boiler":(1240,80,256),
        "boiler_exit":(1240,320,128),
        "library":(2440,1240,159),"pit":(2500,-200,96),"ruins":(1240,3110,130),
        "coffins":(470,3210,163),"ct":(1030,2710,135),"moto":(2280,850,155)
    }.items()}
    entrances.update({k:v for k,v in {**B_TOPS,**A_TOPS}.items() if aliases[v]==v})
    return sites,spawns,guards,entrances


def build_lineups(ground, patch, lineup, ticks):
    from cs2_map import EDGES, JUMP_STEPS
    data = json.loads(Path(__file__).with_name("inferno_lineups.json").read_bytes())

    def origin_zone(center, radius):
        # Flood across short, reversible walk edges only. No setups through a wall,
        # one-way balcony drop, or from the same XY on a different floor.
        dist = {center:0.}
        queue = [(0.,center)]
        while queue:
            cost, here = heapq.heappop(queue)
            if cost != dist[here]:
                continue
            for there in EDGES[here]:
                if (there not in ground or here not in EDGES[there]
                        or (here,there) in JUMP_STEPS or (there,here) in JUMP_STEPS):
                    continue
                if abs(ground[there][2]-ground[center][2]) > 60:
                    continue
                d = cost + math.dist(ground[here],ground[there])
                if d <= radius and d < dist.get(there,math.inf):
                    dist[there] = d
                    heapq.heappush(queue,(d,there))
        return frozenset(dist)

    rows = {}
    for name,spec in data.items():
        start = nearest(ground,spec["from"])
        end = nearest(ground,spec["to"])
        if math.dist(ground[start],spec["from"])>100 or math.dist(ground[end],spec["to"])>110:
            raise ValueError("Recheck Inferno setup "+name)
        allowed = patch(end,85,46)
        # Keep the original landing patch. The old suggested floor node
        # blooms behind the low coffin. Aim on the lid within that same
        # patch so the measured cloud also screens the front lip.
        aim = 2438 if name == "B_COFFINS_SMOKE" and 2438 in allowed else end
        rows[name] = lineup(spec["label"],spec["kind"],aim,ticks(spec["seconds"]),
                            origin_zone(start,spec["reach"]),allowed)
    return rows

def export_navigation(directory):
    """Overlay the hull-checked connections without invalidating the ground tables."""
    import hashlib
    raw = (directory/"navigation.json").read_bytes()
    nav = json.loads(raw)
    seams = json.loads((directory/"seams.json").read_bytes())
    if seams["nav_sha256"] != hashlib.sha256(raw).hexdigest():
        raise ValueError("Inferno ledge data belongs to a different map")
    for a,b in seams["walk"]:
        nav["links"][a].append(b)
        nav["links"][b].append(a)
    nav["sampled_edges"] = []
    for a,b,n,delay in seams["jumps"]:
        nav["links"][a].append(b)
        nav["sampled_edges"].append(dict(start=a,end=b,kind="jump",duration_ms=n*25,delay=delay))
    for a,b in BOILER_DOWN:
        if a not in nav["links"][b]:
            raise ValueError("Recheck Boiler stairs against this navigation build")
        if b not in nav["links"][a]:
            nav["links"][a].append(b)
    a,b = VIP
    path = vip_path(nav["nodes"])
    nav["links"][a].append(b)
    nav["sampled_edges"].append(dict(start=a,end=b,kind="jump",name="vip",
                                     duration_ms=(len(path)-1)*25,points_world=path))
    add_perches(nav)
    for row in nav["links"]:
        row.sort()
    (directory/"navigation-inferno.json").write_text(json.dumps(nav,separators=(",",":")),encoding="utf8")


def tracks(nav):
    """25 ms player-foot samples, checked with the native standing hull."""
    result = {}
    for e in nav["sampled_edges"]:
        a,b = e["start"],e["end"]
        first,last = nav["nodes"][a],nav["nodes"][b]
        if "points_world" in e:
            pts = [((x+2476)/4.4, (3239-y)/4.4, z/4.4) for x,y,z in e["points_world"]]
            if len(pts)*25 != e["duration_ms"]+25 or math.dist(pts[0],first)>1e-6 or math.dist(pts[-1],last)>1e-6:
                raise ValueError("Invalid sampled jump")
            pts[0],pts[-1] = tuple(first),tuple(last)
            result[a,b] = tuple(pts)
            continue
        n,delay = e.get("flight_ms",e["duration_ms"])//25,e["delay"]
        tuck = 9 if e.get("duck") else 0
        points = []
        for i in range(n+1):
            t,f = i/n,max(0,(i-delay)/(n-delay))
            points.append((first[0]+(last[0]-first[0])*f, first[1]+(last[1]-first[1])*f,
                           first[2]+(last[2]-first[2])*t+400*t*(1-t)*(n/40)**2/4.4
                           + tuck*(min(1,max(0,(i-5)/4))-t)/4.4))
        points[-1] = tuple(last)
        points.extend([tuple(last)]*(e["duration_ms"]//25-n))
        result[a,b] = tuple(points)
    return result

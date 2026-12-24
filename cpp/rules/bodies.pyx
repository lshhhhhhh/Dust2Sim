"""Standing player hulls in simulation coordinates, rooted at the feet."""
cimport mechanics as mech
from libc.math cimport sqrt
from functools import lru_cache
from itertools import combinations
import math

from cs2_map import SCALE, AIR_NEXT, EDGES, JUMP_ROUTES, JUMP_TAKEOFF, STEP, XYZ, routing


WIDTH = 32 / SCALE
HEIGHT = 72 / SCALE
RADIUS = WIDTH / 2
EYE = 60 / SCALE  # Height of the sight rays in the baked map.


def box_entry(origin, delta, lower, upper, limit):
    """First entry into the open box within [0, limit]. Touching faces are legal."""
    cdef mech.Interval ray
    ray.end = limit
    for p,d,lo,hi in zip(origin,delta,lower,upper):
        if not ray.clip(p,d,lo,hi,1e-10):
            return None
    return ray.start


def body_entry(origin, direction, node, reach):
    x,y,z = XYZ[node]
    return box_entry(origin,direction,(x-RADIUS,y-RADIUS,z),(x+RADIUS,y+RADIUS,z+HEIGHT),reach)


# Movement still uses the 32 x 32 x 72 hull above. The standing shot proxy
# includes the four visibility samples (in particular the shoulders at ±12).
# Each section is a finite vertical cylinder, in game units above the feet.
SHOT_ZONES = ((0., 23., 9.), (23., 56., 12.5), (56., 72., 6.))
cdef double _scale = SCALE


def bullet_entry(origin, direction, feet):
    """First positive intersection and hitgroup. Input is a normalized radar ray."""
    cdef double x = (origin[0]-feet[0])*_scale
    cdef double y = (origin[1]-feet[1])*_scale
    cdef double z = (origin[2]-feet[2])*_scale
    cdef double dx = direction[0], dy = direction[1], dz = direction[2]
    cdef double a = dx*dx+dy*dy, b = -(x*dx+y*dy), side = x*dy-y*dx
    cdef double low, high, r, disc, lo, hi, z0, z1, h, nearest = 1e30
    cdef int region = -1, i
    if a > 1e-14 and side*side >= a*12.5*12.5:
        return None
    for i in range(3):
        low, high, r = SHOT_ZONES[i]
        if a > 1e-14:
            disc = a*r*r - side*side
            if disc <= 0:
                continue
            disc = sqrt(disc)
            lo, hi = max(0., (b-disc)/a), (b+disc)/a
        else:
            if x*x+y*y >= r*r:
                continue
            lo, hi = 0., 1e30
        if abs(dz) > 1e-12:
            z0, z1 = (low-z)/dz, (high-z)/dz
            lo, hi = max(lo, min(z0,z1)), min(hi, max(z0,z1))
        elif not low <= z < high:
            continue
        if lo < hi and lo < nearest:
            nearest, region = lo, i
    if region == -1:
        return None
    h = z + nearest*dz
    if region == 2:
        group = 1
    elif region == 0:
        group = 6 if side < 0 else 7
    elif h < 35:
        group = 3
    elif a > 1e-14 and side*side >= a*9.5*9.5:
        group = 4 if side < 0 else 5
    else:
        group = 2
    return nearest/_scale, group


@lru_cache(maxsize=16384)
def motion(path):
    points = [XYZ[n] for n in path]
    distances = [math.dist(a,b) for a,b in zip(points,points[1:])]
    length = sum(distances)
    times = [0.]
    for distance in distances:
        if distance:
            times.append(times[-1]+distance/length)
    points = [points[0],*(p for p,d in zip(points[1:],distances) if d)]
    if not length:
        times.append(1.)
        points.append(points[0])
    times[-1] = 1.
    bounds = [(min(coords),max(coords)) for coords in zip(*points)]
    return times,points,bounds


@lru_cache(maxsize=65536)
def paths_clash(left,right):
    lt,lp,lb = motion(left)
    rt,rp,rb = motion(right)
    extents = (WIDTH,WIDTH,HEIGHT)
    if any(amax+w<=bmin or bmax+w<=amin for (amin,amax),(bmin,bmax),w in zip(lb,rb,extents)):
        return False
    i=j=0
    a,b=lp[0],rp[0]
    while i+1<len(lt) and j+1<len(rt):
        end=min(lt[i+1],rt[j+1])
        def at(points,times,k):
            f=(end-times[k])/(times[k+1]-times[k])
            return tuple(x+(y-x)*f for x,y in zip(points[k],points[k+1]))
        a1,b1=at(lp,lt,i),at(rp,rt,j)
        diff=tuple(x-y for x,y in zip(a,b))
        change=tuple(x-y-d for x,y,d in zip(a1,b1,diff))
        if box_entry(diff,change,(-WIDTH,-WIDTH,-HEIGHT),extents,1.) is not None:
            return True
        if lt[i+1]<=end:
            i+=1
        if rt[j+1]<=end:
            j+=1
        a,b=a1,b1
    return False


def resolve_paths(plans, priority):
    """Shorten conflicting strides. A stationary player keeps their space."""
    paths=plans.copy()
    pairs=list(combinations(priority,2))
    while True:
        for a,b in pairs:
            pa,pb=paths[a],paths[b]
            if (len(pa)==len(pb)==1) or not paths_clash(pa,pb):
                continue
            loser,winner=(b,a) if len(pb)>1 else (a,b)
            path=paths[loser][:-1]
            while len(path)>1 and paths_clash(path,paths[winner]):
                path=path[:-1]
            paths[loser]=path
            break
        else:
            return paths


def reserve_jumps(plans, priority):
    """Keep the landing and flight corridor free until the jumper is grounded."""
    active = {uid:route for uid,path in plans.items() if path[0] in AIR_NEXT
              for route in JUMP_ROUTES if path[0] in route[1:-1]}
    launches = [(uid, JUMP_TAKEOFF[plans[uid]]) for uid in priority if plans[uid] in JUMP_TAKEOFF]
    if not active and not launches:
        return plans
    paths = plans.copy()
    for uid,route in launches:
        if (any(any(paths_clash(route,(n,)) for n in other) for other in active.values())
                or any(paths_clash(route,(p[0],)) for k,p in plans.items() if k!=uid)):
            paths[uid] = (route[0],)
        else:
            active[uid] = route
    for uid,path in paths.items():
        if uid in active or len(path)==1:
            continue
        for route in active.values():
            while len(path)>1 and any(paths_clash(path,(n,)) for n in route):
                path=path[:-1]
        paths[uid]=path
    return paths


@lru_cache(maxsize=4096)
def bypass(start,goal,occupied):
    """Find a short legal detour that rejoins a route beyond a local obstruction."""
    _,remaining=routing(goal)
    if start not in remaining or not occupied:
        return ()
    # Reaching the goal itself may be impossible while a stationary player holds it.
    if any(paths_clash((goal,),(n,)) for n in occupied) and remaining[start]<=2*STEP:
        return ()
    cdef mech.Frontier queue
    cdef mech.Waypoint item
    queue.push(remaining[start],0.,start)
    previous={start:None}
    costs={start:0.}
    while not queue.empty() and len(previous)<=160:
        item=queue.pop()
        cost,node=item.cost,item.node
        if cost!=costs[node]:
            continue
        if node==goal or remaining[node]<remaining[start]-2*STEP:
            path=[]
            while node is not None:
                path.append(node)
                node=previous[node]
            return tuple(reversed(path))
        for nxt in EDGES[node]:
            if nxt not in remaining:
                continue
            new_cost=cost+math.dist(XYZ[node],XYZ[nxt])
            if new_cost>=costs.get(nxt,math.inf) or new_cost>8*STEP:
                continue
            if any(paths_clash((node,nxt),(n,)) for n in occupied):
                continue
            costs[nxt]=new_cost
            previous[nxt]=node
            queue.push(new_cost+remaining[nxt],new_cost,nxt)
    return ()

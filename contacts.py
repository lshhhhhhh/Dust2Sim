"""Continuous standing-hull contacts during one movement interval, in radar units."""
from itertools import combinations
import math

from bodies import HEIGHT, WIDTH

EXTENTS = (WIDTH, WIDTH, HEIGHT)
ZERO = (0., 0., 0.)
EPS = 1e-9


def travel(point, velocity, time):
    return tuple(p + v*time for p,v in zip(point,velocity))


def first_contact(a, va, b, vb, duration):
    """Entry into the relative open box. Return all tied entry faces at a corner."""
    enter, leave = -math.inf, math.inf
    faces = []
    separation = []
    for axis, extent in enumerate(EXTENTS):
        s, v = a[axis]-b[axis], va[axis]-vb[axis]
        separation.append((abs(s)-extent, axis, s*v))
        if abs(v) < EPS:
            if abs(s) >= extent-EPS:
                return None
            continue
        near, far = sorted(((-extent-s)/v, (extent-s)/v))
        if near > enter+EPS:
            enter, faces = near, [axis]
        elif abs(near-enter) <= EPS:
            faces.append(axis)
        leave = min(leave, far)
    if leave <= max(0.,enter)+EPS or enter >= duration:
        return None
    if enter < -EPS:
        # An imported spawn may already overlap. Allow separation and sliding.
        gap = max(row[0] for row in separation)
        faces = [axis for g,axis,closing in separation if g>=gap-EPS and closing < -EPS]
    return (max(0.,enter), faces) if faces else None


def solve(starts, ends, alive, allow_slide):
    """Each velocity is a displacement per whole substep. Stationary bodies never get pushed."""
    pairs = []
    for i,j in combinations(alive,2):
        a,b,c,d = starts[i],ends[i],starts[j],ends[j]
        if a==b and c==d:
            continue
        if any(min(a[k],b[k])-max(c[k],d[k]) >= WIDTH or
               min(c[k],d[k])-max(a[k],b[k]) >= WIDTH for k in (0,1)):
            continue
        # Clipping one horizontal axis can change the vertical displacement
        # on sloped ground. Keep nearby stacked bodies in the broad phase.
        rise = math.dist(a[:2],b[:2])+math.dist(c[:2],d[:2])
        if min(a[2],b[2])-max(c[2],d[2]) >= HEIGHT+rise or min(c[2],d[2])-max(a[2],b[2]) >= HEIGHT+rise:
            continue
        pairs.append((i,j))
    if not pairs:
        return {}
    pos = {i:starts[i] for i in alive}
    velocity = {i:tuple(b-a for a,b in zip(starts[i],ends[i])) for i in alive}
    paths = {}
    now = 0.
    while now < 1.:
        first, contacts = 1.-now, []
        for i,j in pairs:
            hit = first_contact(pos[i],velocity[i],pos[j],velocity[j],1.-now)
            if hit is None:
                continue
            t, axes = hit
            if t < first-EPS:
                first, contacts = t, []
            if t <= first+EPS:
                contacts.append((i,j,axes))
        if not contacts:
            break
        if first:
            for i in alive:
                pos[i] = travel(pos[i],velocity[i],first)
        now += first
        changed = False
        for i,j,axes in contacts:
            # Clip inward motion. With two approaching movers both stop on the
            # normal; a faster follower can keep the leader's normal speed.
            vi,vj = velocity[i],velocity[j]
            revised = [list(vi),list(vj)]
            for k in axes:
                if (pos[i][k]-pos[j][k])*(vi[k]-vj[k]) >= 0:
                    continue
                common = max(min(vi[k],vj[k]),min(0.,max(vi[k],vj[k])))
                revised[0][k] = revised[1][k] = common
            for seat,vec in zip((i,j),revised):
                old = velocity[seat]
                new = tuple(vec)
                if new==old:
                    continue
                if new!=ZERO:
                    remaining = 1.-now
                    permitted = allow_slide(seat,pos[seat],travel(pos[seat],new,remaining))
                    if not permitted:
                        new = ZERO
                    elif isinstance(permitted,tuple) and 2 not in axes:
                        # A horizontal clip changes the vertical component on a ramp.
                        # Apply it here so later contacts and within-tick samples see it.
                        vz = (permitted[2]-pos[seat][2])/remaining if any(new[:2]) else 0.
                        new = new[:2]+(vz,)
                paths.setdefault(seat,[(0.,starts[seat],old)]).append((now,pos[seat],new))
                velocity[seat] = new
                changed = True
        if not changed:
            raise ArithmeticError("unresolved inward hull contact")
    return paths


def sample(path, fraction):
    for t,point,v in reversed(path):
        if t <= fraction:
            return travel(point,v,fraction-t), v
    return path[0][1:]

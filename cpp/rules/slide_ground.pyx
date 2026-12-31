"""Map-constrained world-space motion between contacts and the navigation guide."""
import math
from typing import NamedTuple

import contacts
import lateral
import ramp_ground
from bodies import SCALE, WIDTH, HEIGHT
from locomotion import ACCELERATE, FRICTION, STOP_SPEED, STEP_MS, YIELD_TICKS, Rail, conflict
from cs2_map import PACK, EDGES, JUMP_STEPS, XYZ, AIR_NEXT

RECOVER_SEAMS = PACK.recover_seams

DT = STEP_MS/1000


def supported(a,b):
    return ramp_ground.trace(a,b) is not None


def flat_floor(p):
    x,y,z = (v*SCALE for v in p)
    i,j = math.floor(x/16),math.floor(y/16)
    u,v = x/16-i,y/16-j
    for layer in ramp_ground.flat(i,j):
        h = ramp_ground.height(layer,u,v)
        if abs(h-z)<=1.25:
            return h/SCALE
    return None


def flat_supported(a,b):
    # Flat node-to-node routes retain RC5's verified space for leaving a guide.
    if abs(a[2]-b[2])*SCALE>2 or flat_floor(a) is None or flat_floor(b) is None:
        return False
    lo,hi=zip(*(sorted((math.floor(a[k]*SCALE/16),math.floor(b[k]*SCALE/16))) for k in (0,1)))
    low,high=sorted((a[2]*SCALE,b[2]*SCALE))
    return all(any(min(h)<=low+1.375 and max(h)>=high-1.375 for h in ramp_ground.flat(x,y))
               for x in range(lo[0],hi[0]+1) for y in range(lo[1],hi[1]+1))


def project(old,new,p):
    """Locate the navigation cursor nearest the physical feet after a clipped step."""
    candidates = []
    for state in (new,old):
        if isinstance(state,lateral.Offset):
            base = XYZ[state.node]
            dx,dy = lateral.DIRECTIONS[state.axis]
            offset = ((p[0]-base[0])*dx+(p[1]-base[1])*dy)*SCALE
            lo,hi = lateral.bounds(state.node,state.axis)
            candidates.append(state._replace(offset=max(lo,min(hi,offset))))
        else:
            a,b = XYZ[state.a],XYZ[state.b]
            dx,dy = b[0]-a[0],b[1]-a[1]
            if dx or dy:
                f = ((p[0]-a[0])*dx+(p[1]-a[1])*dy)/(dx*dx+dy*dy)
                state = state._replace(fraction=max(0.,min(1.,f)))
            candidates.append(state)
    if old.a==old.b and new.a==new.b and old.node!=new.node and new.node in EDGES[old.node]:
        return project(old,Rail(old.node,new.node,1.,new.velocity),p)
    return min(candidates,key=lambda state:math.dist(p,state.point()))


class Sidestep(NamedTuple):
    partner: int
    goal: int
    partner_goal: int
    until: int
    target: tuple


def sidestep_target(game,i,j):
    """Look along the contact plane, leaving a half-hull of clearance."""
    p,q=game.coords[i],game.coords[j]
    axis=int(abs(p[0]-q[0])<abs(p[1]-q[1]))
    if abs(abs(p[axis]-q[axis])-WIDTH)>1e-6 or abs(p[2]-q[2])>=HEIGHT:
        return None
    tangent=1-axis
    sign=1 if p[tangent]>=q[tangent] else -1
    for side in (sign,-sign):
        target=list(p)
        target[tangent]+=side*WIDTH*1.5
        if abs(target[tangent]-q[tangent])<WIDTH:
            continue
        # Check the way out and a continuous way back. Only teammates
        # inform the choice. All bodies still collide on every substep.
        foot=ramp_ground.trace(p,target,project=True)
        if foot is None or not supported(foot,game.rails[i].point()):
            continue
        if any(k!=i and u['hp'] and u['side']==game.units[i]['side']
               and conflict(p,foot,game.coords[k],game.coords[k]) for k,u in enumerate(game.units)):
            continue
        return foot
    return None


def update_sidesteps(game,previous,blocked,moves):
    """Last resort when two moving teammates are still in contact after a full tick."""
    busy=set()
    for i,step in tuple(game.sidestep.items()):
        j=step.partner
        # A new order must get a chance to move before considering a new
        # sidestep. The blocked samples still describe the old order.
        busy.update((i,j))
        if (game.turn>=step.until or moves.get(i)!=step.goal or moves.get(j)!=step.partner_goal
                or not game.units[i]['hp'] or not game.units[j]['hp']):
            del game.sidestep[i]
    if not previous:
        return
    stalled=[]
    for i in blocked.intersection(moves):
        s=game.rails[i]
        # Give a newly selected nav route a full turn. A route that was
        # itself blocked must not suppress the fallback indefinitely.
        route=game.yielding.get(i)
        if route is not None and route[1]==game.turn+YIELD_TICKS:
            continue
        if (i in busy or i in game.contact_chords
                or not isinstance(s,Rail) or s.node in AIR_NEXT or (s.a,s.b) in JUMP_STEPS
                or moves[i]==s.node or not game.units[i]['hp']):
            continue
        # Sub-unit jitter against a body is not progress along the route.
        if all(math.dist(row[i],game.coords[i])*SCALE<1. for row in previous):
            stalled.append(i)
    # Lower priority tries first. If a wall blocks both sides, try the partner.
    stalled.sort(key=lambda i:(i-game.priority_offset)%10,reverse=True)
    for i in stalled:
        if i in busy:
            continue
        for j in stalled:
            if i==j or j in busy or game.units[i]['side']!=game.units[j]['side']:
                continue
            target=sidestep_target(game,i,j)
            if target is not None:
                game.yielding.pop(i,None)
                game.sidestep[i]=Sidestep(j,moves[i],moves[j],game.turn+YIELD_TICKS,target)
                busy.update((i,j))
                break


def steer(start,old,new,request,goal,previous,maximum,cap,surface,tagged=False,aside=None):
    """After a glancing hit keep actual velocity and steer towards the same waypoint."""
    base = old.point()
    nominal = new.point()
    if isinstance(new,lateral.Offset):
        target = (request.target if request and request.axis==new.axis and goal is None else 0.)
        lo,hi = lateral.bounds(new.node,new.axis)
        waypoint = new._replace(offset=max(lo,min(hi,target))).point()
    elif new.a!=new.b and new.velocity:
        waypoint = XYZ[new.b if new.velocity>0 else new.a]
    else:
        waypoint = nominal
    # Rejoin on verified ground before starting a step up or an airborne edge.
    can_walk = supported if surface else flat_supported
    if (new.a,new.b) in JUMP_STEPS or (not surface and not can_walk(base,nominal)):
        waypoint = base
    # Very small residuals after contact can straddle a tile seam forever.
    # Rejoin the existing swept rail within the next step, still subject to
    # the regular player collision checks in resolve().
    if (aside is None and RECOVER_SEAMS and goal is not None and isinstance(old,Rail)
            and math.dist(start[:2],base[:2])*SCALE < .01
            and abs(start[2]-base[2])*SCALE < 1.5 and can_walk(start,base)):
        return tuple(base), (0.,0.)
    if aside is not None:
        waypoint=aside
    wish = tuple(waypoint[k]-start[k] for k in (0,1))
    distance = math.hypot(*wish)
    speed = math.hypot(*previous)
    coast = max(0.,speed-FRICTION*max(STOP_SPEED,speed)*DT)
    vx,vy = (v*coast/speed if speed else 0. for v in previous)
    if distance and (goal is not None or request):
        dx,dy = (s/distance for s in wish)
        held_direction = False
        if isinstance(new,lateral.Offset) and request and request.axis==new.axis and goal is None:
            # The held strafe has a direction as well as an endpoint. Let a
            # glancing contact deflect it; correct cross-track drift on arrival.
            axis_x,axis_y = lateral.DIRECTIONS[new.axis]
            along = (wish[0]*axis_x+wish[1]*axis_y)*SCALE
            cross = abs(wish[0]*axis_y-wish[1]*axis_x)*SCALE
            braking = speed*speed/(2*ACCELERATE*maximum)
            if abs(along)>max(braking,cross):
                sign = math.copysign(1.,along)
                dx,dy = sign*axis_x,sign*axis_y
                held_direction = True
        desired = min(cap, math.sqrt(2*ACCELERATE*maximum*distance*SCALE))
        # Ground acceleration adds speed in the input direction. A clipped
        # component does not consume the tangential component's acceleration.
        if held_direction:
            add = min(ACCELERATE*maximum*DT,max(0.,desired-(vx*dx+vy*dy)))
            vx,vy = vx+add*dx,vy+add*dy
        else:
            change = (dx*desired-vx,dy*desired-vy)
            ratio = min(1.,ACCELERATE*maximum*DT/(math.hypot(*change) or 1.))
            vx,vy = vx+ratio*change[0],vy+ratio*change[1]
    if tagged and math.hypot(vx,vy)>cap:
        scale=cap/math.hypot(vx,vy)
        vx,vy=vx*scale,vy*scale
    delta = ((previous[0]+vx)*.5*DT/SCALE,(previous[1]+vy)*.5*DT/SCALE)
    if (request or goal is not None) and distance<=math.hypot(*delta) and can_walk(start,waypoint):
        return tuple(waypoint), (0.,0.)
    end = (start[0]+delta[0],start[1]+delta[1],start[2])
    if surface:
        end = ramp_ground.trace(start,end,project=True)
        if end is not None:
            # A slide can follow valid ground alongside a stair
            # whose NAV line crosses a gap in the sampled floor. Keep the
            # last reachable projection until we are back on the swept line.
            # This can happen partway along an edge as well as at a corner.
            if not (RECOVER_SEAMS and goal is not None and isinstance(old,Rail)
                    and isinstance(new,Rail) and not supported(end,project(old,new,end).point())
                    and supported(start,base)):
                return end,(vx,vy)
    elif flat_supported(start,end) and flat_supported(end,project(old,new,end).point()):
        return (end[0],end[1],flat_floor(end)),(vx,vy)
    # At the edge of a measured patch, follow the verified way back to the guide.
    dist = math.dist(start,base)
    if dist and can_walk(start,base) and (goal is not None or request):
        step = min(1.,math.hypot(*delta)/dist)
        end = tuple(a+(b-a)*step for a,b in zip(start,base))
        foot = ramp_ground.trace(start,end,project=True) if surface else end
        if foot is not None:
            return foot,tuple((foot[k]-start[k])*SCALE/DT for k in (0,1))
    # On any map a contact can leave the nearest projection over a gap in
    # the sampled floor. Only after both ordinary steps failed, backtrack
    # to a supported point on this same edge, inside the speed budget.
    if goal is not None and isinstance(old,Rail) and old.a!=old.b:
        length = math.dist(XYZ[old.a], XYZ[old.b])*SCALE
        budget = max(math.hypot(*delta), .5*ACCELERATE*maximum*DT**2/SCALE)
        for units in (0.5, 1, 2, 4, 8, 16, 32, 48, 60):
            for sign in (-1,1):
                f = max(0.,min(1.,old.fraction + sign*units/max(.001,length)))
                dest = old._replace(fraction=f).point()
                distance = math.dist(start,dest)
                if distance<1e-7 or not can_walk(start,dest):
                    continue
                part = min(1.,budget/distance)
                q = tuple(x+(y-x)*part for x,y in zip(start,dest))
                foot = ramp_ground.trace(start,q,project=True) if surface else q
                if foot is not None and can_walk(start,foot):
                    return foot,tuple((foot[k]-start[k])*SCALE/DT for k in (0,1))
    return start,(0.,0.)


def resolve(game,states,plans,starts,ends,alive,moves,maximum,caps=None):
    guided = plans.copy()
    guide_ends = ends.copy()
    free = {}
    modes = {}
    continuing = getattr(game,'surface_sliders',set()).intersection(game.slide_velocity)
    def surface(i):
        if i not in modes:
            # Relative movement describes a physical input. Legacy navigation
            # describes a route; keep its flat-ground yielding envelope there.
            modes[i] = (i in continuing or isinstance(states[i],lateral.Offset) or isinstance(plans[i],lateral.Offset)
                        or ramp_ground.inclined(starts[i]) or ramp_ground.inclined(guide_ends[i]))
            # A player yielding or turning onto a detour can rejoin on flat
            # ground while the step away from contact needs the ramp. Only
            # consider an explicit detour on this edge, not a stale route.
            if not modes[i] and i in moves and isinstance(states[i], Rail):
                state = states[i]
                detour = game.ground_detours.get(i)
                avoiding = i in game.yielding or (detour is not None and (state.a,state.b) in detour[1])
                if RECOVER_SEAMS or avoiding:
                    base = state.point()
                    if (math.dist(starts[i], base) > 1e-7
                            and (not flat_supported(starts[i], base)
                                 or (avoiding and not flat_supported(base, guide_ends[i])))
                            and supported(starts[i], base)):
                        modes[i] = True
        return modes[i]
    for i in alive:
        if i in game.contact_chords:
            # A nav step can cross a vertex or a floor sample. A partial stop
            # lies on that known clear chord, slightly off either guide line.
            # Finish (or reverse) the original chord before turning again.
            options = game.contact_chords[i]
            direction = tuple(b-a for a,b in zip(states[i].point(),ends[i]))
            target, cursor = max(options,key=lambda item:sum(d*(p-s) for d,p,s in zip(direction,item[0],starts[i])))
            length = math.dist(starts[i],target)
            budget = math.hypot(*direction)
            if not budget and (i in moves or i in game.relative_moves):
                target,cursor = min(options,key=lambda item:math.dist(item[0],ends[i]))
                length = math.dist(starts[i],target)
                budget = .5*ACCELERATE*maximum[i]*DT**2/SCALE
            ratio = min(1.,budget/length) if length else 1.
            ends[i] = tuple(target) if ratio==1. else tuple(a+(b-a)*ratio for a,b in zip(starts[i],target))
            if ratio==1.:
                guided[i] = cursor._replace(velocity=guided[i].velocity)
            free[i] = tuple((ends[i][k]-starts[i][k])*SCALE/DT for k in (0,1))
        elif i in game.sidestep or math.dist(starts[i],states[i].point()) > 1e-7:
            cap = maximum[i]*(lateral.WALK_RATIO if i in game.walking else 1.)
            tagged = caps is not None and i in caps
            if tagged:
                cap=caps[i]
            aside=game.sidestep.get(i)
            if aside:
                modes[i]=True
            ends[i],free[i] = steer(starts[i],states[i],plans[i],game.relative_moves.get(i),
                                    moves.get(i),game.slide_velocity.get(i,(0.,0.)),maximum[i],cap,surface(i),tagged,
                                    aside.target if aside else None)
            if (i in moves and ends[i] == starts[i]
                    and guide_ends[i] != states[i].point() and moves[i] != states[i].node):
                game.blocked.add(i)
        if i in free and i not in game.edge_markers and ends[i]!=starts[i] and game.exits_smoke(starts[i],ends[i]):
            n=states[i].node
            game.next_markers[i]=min((n,*EDGES[n]),key=lambda j:math.dist(XYZ[j],ends[i]))
            ends[i],free[i]=starts[i],(0.,0.)
    def allow(i,p,q):
        # A collinear, shortened step has already passed the route's hull checks.
        line = tuple(b-a for a,b in zip(starts[i],ends[i]))
        rem = tuple(b-a for a,b in zip(p,q))
        denom = sum(v*v for v in line)
        if denom:
            f = sum(a*b for a,b in zip(line,rem))/denom
            if 0<=f<=1+1e-8 and all(abs(b-a*f)<1e-8 for a,b in zip(line,rem)):
                return True
        if i in game.contact_chords or (plans[i].a,plans[i].b) in JUMP_STEPS:
            return False
        if not surface(i):
            return flat_supported(p,q) and flat_supported(q,project(states[i],plans[i],q).point())
        foot = ramp_ground.trace(p,q,project=True)
        if foot is None or not supported(foot,project(states[i],plans[i],foot).point()):
            return False
        return foot
    paths = contacts.solve(starts,ends,alive,allow)
    game.blocked.update(paths)
    game.slide_velocity = {}
    game.contact_samples = {}
    for i in paths.keys() | free.keys():
        nominal = tuple(b-a for a,b in zip(starts[i],ends[i]))
        if i in free:
            terminal = free[i]
        else:
            length = math.hypot(*nominal[:2])
            terminal = tuple(v*abs(guided[i].velocity)/length if length else 0. for v in nominal[:2])
        if i in paths:
            ends[i],last = contacts.sample(paths[i],1.)
            # At impact remove only the clipped velocity components.
            terminal = tuple(v*max(0.,min(1.,s/d)) if d else 0.
                             for v,s,d in zip(terminal,last,nominal))
            game.contact_samples[i] = (paths[i],abs(guided[i].velocity),math.hypot(*nominal[:2]))
        p = ends[i]
        s = project(states[i],guided[i],p)
        # At a floor sample boundary a chord and the measured height curve can
        # disagree in Z. A player still on the line uses its measured floor.
        foot = s.point()
        if math.dist(p[:2],foot[:2])<1e-7 and abs(p[2]-foot[2])*SCALE<6:
            ends[i] = p = foot
        if i in game.contact_chords:
            for target,cursor in game.contact_chords[i]:
                if math.dist(p,target)<1e-7:
                    s=cursor
                    del game.contact_chords[i]
                    break
        elif i in paths and i not in free and math.dist(p,foot)>1e-7 and not (supported(p,foot) if surface(i) else flat_supported(p,foot)):
            game.contact_chords[i] = ((starts[i],states[i]),(guide_ends[i],guided[i]))
        if i not in game.contact_chords and math.dist(p[:2],foot[:2])>1e-7:
            if surface(i):
                grounded = ramp_ground.trace(p,p)
                if grounded is not None:
                    ends[i] = p = grounded
            else:
                height = flat_floor(p)
                if height is not None:
                    ends[i] = p = (p[0],p[1],height)
        speed = math.hypot(*terminal)
        sign = guided[i].velocity or states[i].velocity
        if sign and isinstance(s,Rail) and s.a==guided[i].b and s.b==guided[i].a and s.a!=s.b:
            sign = -sign
        plans[i] = s._replace(velocity=math.copysign(speed,sign or 1.))
        if math.dist(p,s.point())>1e-7:
            game.slide_velocity[i] = terminal
    game.surface_sliders = {i for i in game.slide_velocity if surface(i)}

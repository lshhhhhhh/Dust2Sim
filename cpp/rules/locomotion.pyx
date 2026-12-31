"""Ground motion on navigation edges. Velocities use CS2 units/second."""
cimport mechanics as mech
import math
from collections import deque
import tagging
from game import TICK_MS
import _dust2sim_physics as physics
from cs2_map import STEP_MS, TRACKS
from functools import lru_cache
from typing import NamedTuple

from bodies import HEIGHT, WIDTH, SCALE, paths_clash
from loadout import WEAPONS, weapon_side
from cs2_map import AIR_NEXT, EDGES, JUMP_STEPS, JUMP_TAKEOFF, XYZ, routing


RUN_SPEED = {"pistol": (240,240), "smg": (240,240), "rifle": (215,225), "awp": (200,200),
             "deagle": (230,230)}
KNIFE_SPEED = 250
# CS2 2000955 weapons.vdata, m_flMaxSpeed for all five utility items.
GRENADE_SPEED = 245


def held_speed(u):
    if u.get("throwing"):
        return GRENADE_SPEED
    return KNIFE_SPEED if u.get("knife") else RUN_SPEED[u["gun"]][weapon_side(u)]


WALK_RATIO = .52
YIELD_TICKS = 5
ACCELERATE = 5.5
FRICTION = 5.2
STOP_SPEED = 80.0


class Rail(NamedTuple):
    a: int
    b: int
    fraction: float
    velocity: float

    @property
    def node(self):
        return self.a if self.fraction < .5 else self.b

    def point(self):
        if self.a == self.b:
            return tuple(XYZ[self.a])
        track = TRACKS.get((self.a, self.b))
        if track:
            return track[round(self.fraction * (len(track)-1))]
        return physics.interpolate(XYZ[self.a], XYZ[self.b], self.fraction)

    def stopped(self):
        return self._replace(velocity=0.)


@lru_cache(maxsize=65536)
def edge(a,b):
    x,y,z = (v-u for u,v in zip(XYZ[a],XYZ[b]))
    horizontal = math.hypot(x,y)
    length = (horizontal or abs(z))*SCALE
    return max(.001,length), (x/horizontal,y/horizontal) if horizontal else (0.,0.)


def tangent_dot(a,b):
    return a[0]*b[0]+a[1]*b[1]


def continuation(node, heading):
    options = ((tangent_dot(heading,edge(node,n)[1]),n) for n in EDGES[node]
               if (node,n) not in JUMP_STEPS)
    score,n = max(options,default=(0.,node))
    return n if score>.6 else node


def advance(state, goal, maximum, cap, detour, jump_allowed):
    """Advance one fixed physics interval; consume any remainder across edge boundaries."""
    dt=STEP_MS/1000
    a,b,f,v=state
    if goal is None and not v and (a,b) not in JUMP_STEPS and state.node not in AIR_NEXT:
        return state
    toward,cost = routing(goal) if goal is not None else ({},{})
    def next_node(n):
        return AIR_NEXT.get(n,detour.get(n,toward.get(n,n)))

    vertex = a if f<=0 else b if f>=1 else None
    if vertex is not None:
        desired=next_node(vertex)
        direction=edge(a,b)[1]
        heading=direction if v>=0 else (-direction[0],-direction[1])
        if desired!=vertex and v and tangent_dot(heading,edge(vertex,desired)[1])<-.5:
            forward=continuation(vertex,heading)
            dst=forward if forward!=vertex else desired
        else:
            dst=desired if desired!=vertex or not v else continuation(vertex,heading)
        if dst==vertex:
            return Rail(vertex,vertex,0.,0.)
        v=abs(v)*tangent_dot(heading,edge(vertex,dst)[1])
        a,b,f=vertex,dst,0.
    if (a,b) in JUMP_STEPS:
        if f==0 and (a,b) in JUMP_TAKEOFF and not jump_allowed(JUMP_TAKEOFF[a,b]):
            return Rail(a,a,0.,0.)
        track = TRACKS.get((a,b))
        if track:
            n = len(track)-1
            i = round(f*n)
            # A body contact can project the feet a fraction short of the
            # landing even though the nearest sample is the final one.
            # Ask to finish this edge at rest, still subject to collision.
            following = mech.next_sample(i,n)
            if following <= i:
                return Rail(a,b,1.,0.)
            speed = math.dist(track[i][:2],track[following][:2])*SCALE*1000/STEP_MS
            return Rail(a,b,following/n,speed)
        # Archived jump links are sampled every decision tick. Keep their native airtime.
        return Rail(a,b,min(1.,f+STEP_MS/200),edge(a,b)[0]/.2)

    length,_=edge(a,b)
    if goal is None or (a not in cost and b not in cost):
        sign=0
    elif vertex is not None:
        desired=next_node(vertex)
        sign=1 if desired==b else (-1 if desired!=vertex else 0)
    elif (a,b) in detour:
        sign=detour[a,b]
    elif a in detour and detour[a]==b:
        sign=1
    elif b in detour and detour[b]==a and a in EDGES[b]:
        sign=-1
    elif state.node==a and a in detour and a in EDGES[b]:
        sign=-1
    else:
        # Distance-to-go on either side lets a reversal begin midway along an edge.
        back=cost.get(a,math.inf)*SCALE+f*length
        forward=cost.get(b,math.inf)*SCALE+(1-f)*length
        sign=-1 if back<forward and a in EDGES[b] else 1
    # Ground friction and directional input have different effects on a release and a reversal.
    cdef mech.Step step = mech.along(f, length, v, sign, maximum, cap, dt, FRICTION, STOP_SPEED, ACCELERATE)
    velocity, travelled = step.speed, step.position
    # A reversal may have residual outward motion at a node.
    while travelled>length+1e-8 or travelled < -1e-8:
        at,previous=(b,a) if travelled>length else (a,b)
        remaining=travelled-length if travelled>length else -travelled
        heading=edge(previous,at)[1]
        desired=next_node(at)
        if goal==at or (desired==at and not velocity):
            return Rail(at,at,0.,0.)
        if desired==at or tangent_dot(heading,edge(at,desired)[1])<-.5:
            desired=continuation(at,heading)
        if desired==at:
            return Rail(at,at,0.,0.)
        if (at,desired) in JUMP_STEPS:
            return Rail(at,at,0.,0.)
        length,new_direction=edge(at,desired)
        projection=max(0.,tangent_dot(heading,new_direction))
        velocity=abs(velocity)*projection
        a,b,travelled=at,desired,remaining*projection
    return Rail(a,b,max(0.,min(1.,travelled/length)),velocity)


def conflict(a,b,c,d):
    """Sweep two standing player hulls simultaneously through this physics interval."""
    if a==b and c==d:
        return False
    # Broad phase for the many players in unrelated lanes.
    if (min(a[0],b[0])-max(c[0],d[0])>=WIDTH or min(c[0],d[0])-max(a[0],b[0])>=WIDTH or
        min(a[1],b[1])-max(c[1],d[1])>=WIDTH or min(c[1],d[1])-max(a[1],b[1])>=WIDTH):
        return False
    cdef mech.Interval swept
    overlapping=True
    for i,extent in enumerate((WIDTH,WIDTH,HEIGHT)):
        start=a[i]-c[i]
        delta=(b[i]-d[i])-start
        overlapping &= abs(start)<extent
        if not swept.clip(start,delta,-extent,extent,1e-9):
            return False
    if overlapping:
        return math.dist(b,d)<math.dist(a,c)-1e-8
    return True


def clear_jump(route, uid, states, alive):
    # A sampled jump is committed before Rail.node switches to the landing.
    # Respect that claim even while the other player still reports its origin.
    if route in TRACKS:
        target = route[-1]
        for i in alive:
            s = states[i]
            if i != uid and s.b == target and (s.a, s.b) in TRACKS and 0 < s.fraction < 1:
                return False
    return all(i==uid or not paths_clash(route,(states[i].node,)) for i in alive)


def local_detour(state, position, goal, obstacles):
    """Join an unoccupied route from a reachable end of the current nav edge."""
    if not obstacles:
        return {}
    _,remaining=routing(goal)
    if state.node not in remaining or state.node in AIR_NEXT:
        return {}
    def clear(p,q):
        return all(not conflict(p,q,other,other) for other in obstacles)
    parents={}
    costs={}
    cdef mech.Frontier queue
    cdef mech.Waypoint item
    for n in (state.a,state.b):
        if n in costs or n not in remaining or not clear(position,XYZ[n]):
            continue
        if n==state.a and 0<state.fraction<1 and state.a not in EDGES[state.b]:
            continue
        costs[n]=math.dist(position,XYZ[n])
        parents[n]=None
        queue.push(costs[n]+remaining[n],costs[n],n)
    while not queue.empty() and len(parents)<240:
        item=queue.pop()
        cost,n=item.cost,item.node
        if cost!=costs[n]:
            continue
        if n==goal or remaining[n]<remaining[state.node]-24:
            route={}
            while parents[n] is not None:
                prev=parents[n]
                route[prev]=n
                n=prev
            if 0<state.fraction<1:
                route[state.a,state.b]=1 if n==state.b else -1
            return route
        for dest in EDGES[n]:
            new=cost+math.dist(XYZ[n],XYZ[dest])
            if (dest in remaining and new<costs.get(dest,math.inf) and
                    new<=100 and clear(XYZ[n],XYZ[dest])):
                costs[dest]=new
                parents[dest]=n
                queue.push(new+remaining[dest],new,dest)
    return {}


def passing_space(state, position, other, obstacles):
    """Look through short nav edges for room to yield to another moving teammate."""
    # Two neighboring navigation IDs can be less than one CS unit apart.
    # Bound the search in world distance; a single-edge search depends on map tessellation.
    minimum=math.dist(position,other)+WIDTH*.5
    limit=WIDTH*3
    cdef mech.Frontier queue
    cdef mech.Waypoint item
    parent={}
    cost={}
    for entry in (state.a,state.b):
        if entry in cost or (entry==state.a and 0<state.fraction<1 and state.a not in EDGES[state.b]):
            continue
        if any(conflict(position,XYZ[entry],p,p) for p in obstacles):
            continue
        cost[entry]=math.dist(position,XYZ[entry])
        parent[entry]=None
        queue.push(cost[entry],cost[entry],entry)
    while not queue.empty():
        item=queue.pop()
        distance,n=item.cost,item.node
        if distance!=cost[n] or distance>limit:
            continue
        if math.dist(XYZ[n],other)>minimum:
            goal=n
            route={}
            while parent[n] is not None:
                previous=parent[n]
                route[previous]=n
                n=previous
            if 0<state.fraction<1:
                route[state.a,state.b]=1 if n==state.b else -1
            return goal,route
        for dst in EDGES[n]:
            length=distance+math.dist(XYZ[n],XYZ[dst])
            if length>=cost.get(dst,math.inf) or length>limit or (n,dst) in JUMP_STEPS:
                continue
            if any(conflict(XYZ[n],XYZ[dst],p,p) for p in obstacles):
                continue
            parent[dst]=n
            cost[dst]=length
            queue.push(length,length,dst)
    return None


class GroundGame:
    def coordinate(self, unit):
        i=unit["id"]
        if unit["hp"] and self.window is None and self.rails[i].node!=unit["pos"]:
            self.rails[i]=Rail(unit["pos"],unit["pos"],0.,0.)
            self.coords[i]=self.rails[i].point()
            self.slide_velocity.pop(i,None)
            self.contact_chords.pop(i,None)
        return self.coords[i]

    def off_guide(self, unit):
        i=unit["id"]
        return i in self.slide_velocity or (self.window is not None and i in self.contact_samples)

    def init_ground(self):
        self.rails=[Rail(u["pos"],u["pos"],0.,0.) for u in self.units]
        self.coords=[s.point() for s in self.rails]
        self.midpoint=[]
        self.ground_samples=[]
        self.sampled_motion=[]
        self.shot_floor=[]
        self.shot_points=[]
        self.shot_motion=[]
        self.window=None
        self.slide_velocity={}
        self.contact_chords={}
        self.contact_samples={}
        self.ground_detours={}
        self.yielding={}
        self.sidestep={}
        self.relative_moves={}
        self.pending_tags=deque()
        self.tags={}
        self.gaze_nodes=[None]*len(self.units)
        for u in self.units:
            u["speed_ups"] = 0.

    def bullet_hit(self, victim, gun, ms):
        # Capture the actual held item before a switch, pickup or throw.
        self.pending_tags.append((ms,victim["id"],gun,held_speed(victim)))

    def tag_limits(self, start, states, maximum):
        # In CS2 the first lower velocity sample is two 64 Hz ticks after
        # hurt. Switch at the closest ground-step boundary to the midpoint
        # of the last normal and first reduced velocity samples.
        boundary=start+STEP_MS/2-(tagging.RESPONSE_MS-tagging.SERVER_MS/2)
        while self.pending_tags and self.pending_tags[0][0]<=boundary:
            ms,i,gun,held=self.pending_tags.popleft()
            self.tags[i]=tagging.hit(self.tags.get(i),ms,gun,held)
        caps={}
        for i,tag in tuple(self.tags.items()):
            factor=tagging.ratio(tag,start)
            if factor>=1 or not self.units[i]["hp"]:
                del self.tags[i]
                continue
            s=states[i]
            # Authored airborne tracks retain their measured trajectory.
            if (s.a,s.b) in JUMP_STEPS or s.node in AIR_NEXT:
                continue
            speed=maximum[i]*(WALK_RATIO if i in self.walking else 1.)
            cap=speed*factor
            if abs(s.velocity)>cap:
                states[i]=s._replace(velocity=math.copysign(cap,s.velocity))
            if i in self.slide_velocity:
                v=self.slide_velocity[i]
                length=math.hypot(*v)
                if length>cap:
                    self.slide_velocity[i]=tuple(x*cap/length for x in v)
            caps[i]=speed*tagging.ratio(tag,start+STEP_MS)
        return caps

    def sample_motion(self,offset):
        if self.window is None:
            return
        begin,states,plans,starts,ends,alive,maximum=self.window
        fraction=(offset-begin)/STEP_MS
        for i in alive:
            u=self.units[i]
            if not u["hp"]:
                continue
            old,new=states[i],plans[i]
            if fraction>=1:
                self.coords[i]=ends[i]
                u["pos"]=new.node
            elif fraction<=0:
                self.coords[i]=starts[i]
                u["pos"]=old.node
            else:
                self.coords[i]=tuple(a+(b-a)*fraction for a,b in zip(starts[i],ends[i]))
                # Visibility/exposure tables use a real nav sample on this edge.
                u["pos"]=min((old.node,new.node),key=lambda n:math.dist(XYZ[n],self.coords[i]))
            v0,v1=old.velocity,new.velocity
            if (old.a,old.b)!=(new.a,new.b):
                v0*=tangent_dot(edge(old.a,old.b)[1],edge(new.a,new.b)[1])
            ups=abs(v0+(v1-v0)*fraction)
            if i in self.contact_samples:
                from contacts import sample
                path,planned,span=self.contact_samples[i]
                point,v=sample(path,fraction)
                self.coords[i]=point if fraction<1 else ends[i]
                if 0<fraction<1:
                    u["pos"]=min((old.node,new.node),key=lambda n:math.dist(XYZ[n],self.coords[i]))
                if span:
                    ups=(abs(old.velocity)+(planned-abs(old.velocity))*fraction)*math.hypot(*v[:2])/span
                    if fraction>=1:
                        ups=abs(new.velocity)
            u["speed_ups"]=round(ups,3)
            u["speed"]=min(1.,ups/maximum[i])
            u["steadiness"]=round(100-(100-WEAPONS[u["gun"]].moving_steadiness)*u["speed"])

    def ground_step(self,units,moves):
        import lateral
        import slide_ground
        previous=self.ground_samples
        self.ground_samples=[]
        self.sampled_motion=[]
        targets=[(i,a[1],None,"") for i,a in self.firing_orders.items()
                 if a[0]=="shoot" and 0<=a[1]<len(self.units)]
        held_targets={}
        maximum={}
        for u in units:
            i=u["id"]
            if u["pos"]!=self.rails[i].node:
                self.rails[i]=Rail(u["pos"],u["pos"],0.,0.)
                self.coords[i]=tuple(XYZ[u["pos"]])
                self.slide_velocity.pop(i,None)
                self.contact_chords.pop(i,None)
            maximum[i]=held_speed(u)
        last_blocked=self.blocked
        self.blocked=set()
        for i in tuple(self.ground_detours):
            if self.ground_detours[i][0]!=moves.get(i):
                del self.ground_detours[i]
        for i,(goal,until,_,_) in tuple(self.yielding.items()):
            if moves.get(i)!=goal or self.turn>=until:
                del self.yielding[i]
        def nearby_bodies(i):
            origin=self.units[i]["pos"]
            return tuple(self.coords[v["id"]] for v in units if v["id"]!=i and
                                  math.dist(XYZ[origin],XYZ[v["pos"]])<56 and
                                  (v["side"]==self.units[i]["side"] or self.sees_player(self.units[i],v) or
                                   math.dist(XYZ[origin],XYZ[v["pos"]])<14))
        for i in last_blocked.intersection(moves):
            if isinstance(self.rails[i],lateral.Offset):
                continue
            if i in self.yielding or i in self.sidestep:
                continue
            occupied=nearby_bodies(i)
            route=local_detour(self.rails[i],self.coords[i],moves[i],occupied)
            if route:
                self.ground_detours[i]=(moves[i],route)
            else:
                # Stable priority prevents both teammates giving way at once.
                priority=(i-self.priority_offset)%10
                partners=[j for j in last_blocked.intersection(moves) if j!=i and j not in self.yielding
                          and self.units[j]["side"]==self.units[i]["side"]
                          and math.dist(self.coords[i],self.coords[j])<WIDTH*2]
                if partners:
                    j=min(partners,key=lambda n:math.dist(self.coords[i],self.coords[n]))
                    if (j-self.priority_offset)%10>priority and passing_space(
                            self.rails[j],self.coords[j],self.coords[i],nearby_bodies(j)):
                        continue
                    space=passing_space(self.rails[i],self.coords[i],self.coords[j],occupied)
                    if space:
                        self.yielding[i]=(moves[i],self.turn+YIELD_TICKS,*space)
        for i,goal in list(moves.items()):
            s=self.rails[i]
            toward=routing(goal)[0].get(s.node,s.node)
            if s.node not in AIR_NEXT and self.pauses_at_smoke(self.units[i],toward):
                self.next_markers[i]=toward
                self.rails[i]=s.stopped()
                self.slide_velocity.pop(i,None)
                del moves[i]
        if self.sidestep or len(last_blocked)>=2:
            slide_ground.update_sidesteps(self,previous,last_blocked,moves)
        for begin in range(0,TICK_MS,STEP_MS):
            alive=[u["id"] for u in units if u["hp"]]
            states=self.rails.copy()
            caps=self.tag_limits(self.turn*TICK_MS+begin,states,maximum) if self.tags or self.pending_tags else None
            starts=self.coords.copy()
            plans=states.copy()
            ends=starts.copy()
            launches={}
            for i in alive:
                goal=moves.get(i)
                limit=maximum[i]
                cap=limit*(WALK_RATIO if i in self.walking else 1.)
                if caps:
                    cap=caps.get(i,cap)
                detour=self.ground_detours.get(i,(None,{}))[1]
                if i in self.yielding and goal is not None:
                    _,_,goal,detour=self.yielding[i]
                def can_launch(route):
                    free=clear_jump(route,i,states,alive)
                    if not free:
                        self.blocked.add(i)
                    elif route in TRACKS:
                        launches.setdefault(route[-1],[]).append(i)
                    return free
                state=states[i]
                if i in self.sidestep:
                    # The feet move through steer(); do not advance the
                    # route or commit a jump while yielding off the guide.
                    plans[i]=state.stopped()
                    continue
                request=self.relative_moves.get(i)
                micro=None
                if (isinstance(state,lateral.Offset) or request is not None) and state.node not in AIR_NEXT and (state.a,state.b) not in JUMP_STEPS:
                    if (not isinstance(state,lateral.Offset) and state.fraction in (0.,1.)
                            and abs(state.velocity)>max(10.,limit*.1)):
                        micro,blocked=advance(state,None,limit,cap,{},can_launch),False
                    else:
                        micro,blocked=lateral.advance(state,request,goal is not None,limit,cap)
                    if blocked:
                        self.blocked.add(i)
                plans[i]=micro if micro is not None else advance(state,goal,limit,cap,detour,can_launch)
                ends[i]=plans[i].point()
                if micro is not None and i not in self.edge_markers and self.exits_smoke(starts[i], ends[i]):
                    # Hold the player on the near side for one decision at a live smoke boundary.
                    self.next_markers[i]=min((state.node,*EDGES[state.node]),key=lambda n:math.dist(XYZ[n],ends[i]))
                    plans[i]=state.stopped()
                    ends[i]=starts[i]
            # Simultaneous takeoffs share the same snapshot. Keep one launch
            # per landing, using the existing seeded priority for ties.
            for seats in launches.values():
                if len(seats)>1:
                    winner=min(seats,key=lambda uid:(uid-self.priority_offset)%10)
                    for uid in seats:
                        if uid!=winner:
                            plans[uid]=states[uid].stopped()
                            ends[uid]=starts[uid]
                            self.blocked.add(uid)
            slide_ground.resolve(self,states,plans,starts,ends,alive,moves,maximum,caps)
            # Node transitions happen halfway through a traversal. Record the
            # true sub-tick onset so a replay never treats a step as a jump.
            for i in alive:
                p = plans[i]
                if not isinstance(p, Rail):
                    continue
                samples = TRACKS.get((p.a, p.b))
                if samples and starts[i] != ends[i]:
                    phase = round(p.fraction * (len(samples)-1))
                    if phase == 1 or begin == 0:
                        self.sampled_motion.append([i, begin, p.a, p.b, phase-1])
            self.window=(begin,states,plans,starts,ends,alive,maximum)
            self.sample_motion(begin)
            for uid,target,stability,label in self.angle_targets():
                held_targets[uid]=(uid,target,stability,label)
            self.fire_window([*targets,*held_targets.values()],begin,begin+STEP_MS)
            self.sample_motion(begin+STEP_MS)
            for i in alive:
                if not self.units[i]["hp"]:
                    continue
                self.rails[i]=plans[i]
                if starts[i]!=ends[i] and self.units[i]["speed_ups"]>maximum[i]*WALK_RATIO+.001:
                    self.footstep_nodes[i]=self.units[i]["pos"]
            self.window=None
            if begin+STEP_MS<200:
                self.ground_samples.append([tuple(round(v,5) for v in p) for p in self.coords])
            if begin+STEP_MS==100:
                self.midpoint=[list(p) for p in self.coords]

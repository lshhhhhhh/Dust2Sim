"""Place stationary replay pawns on the recorded level of the Dust II collision mesh."""
from functools import lru_cache
from itertools import accumulate
from math import dist
from replay_io import collision_mesh


# A CS2 standing hull spans 32 units. The shoe contacts sit inside that box.
SOLE = ((0, 0), (-11, -11), (-11, 11), (11, -11), (11, 11),
        (-11, 0), (11, 0), (0, -11), (0, 11))
OFFSETS = sorted(((x, y) for x in range(-28, 29, 4) for y in range(-28, 29, 4)
                  if 0 < x*x + y*y <= 28**2), key=lambda p: (p[0]**2 + p[1]**2, p))


class FootSupport:
    def __init__(self, mesh):
        self.mesh = mesh

    def surface(self, x, y, z):
        # Find the top intersection within the recorded floor band. Never pick
        # the road underneath a crate just because its vertical ray is clear.
        top, bottom = z + 12, z - 14
        start = (x, y, top)
        if self.mesh.is_visible(start, (x, y, bottom)):
            return None
        for _ in range(6):
            middle = (bottom + top) / 2
            if self.mesh.is_visible(start, (x, y, middle)):
                top = middle
            else:
                bottom = middle
        return top

    def supported(self, x, y, z):
        return all(not self.mesh.is_visible((x+dx, y+dy, z+12), (x+dx, y+dy, z-14))
                   for dx, dy in SOLE)

    @lru_cache(maxsize=8192)
    def spawn_road_height(self, x, y):
        # The east sidewalk at T spawn slopes down to the street. Probe the
        # pinned map itself instead of borrowing the height of the parapet.
        top, bottom = 140., -24.
        start = (x, y, top)
        if self.mesh.is_visible(start, (x, y, bottom)):
            return None
        for _ in range(10):
            middle = (top + bottom) / 2
            if self.mesh.is_visible(start, (x, y, middle)):
                top = middle
            else:
                bottom = middle
        return round(top + 1, 2)

    @lru_cache(maxsize=8192)
    def standing_offset(self, x, y, z):
        if self.supported(x, y, z):
            return None
        for dx, dy in OFFSETS:
            nx, ny = x+dx, y+dy
            if not self.supported(nx, ny, z):
                continue
            floor = self.surface(nx, ny, z)
            # Check room for the pawn and the short lateral move at torso
            # height. In particular, do not fit the feet underneath a box.
            if (not self.mesh.is_visible((x,y,z+40), (nx,ny,floor+40)) or
                any(not self.mesh.is_visible((nx+sx,ny+sy,floor+9), (nx+sx,ny+sy,floor+72))
                    for sx,sy in SOLE)):
                continue
            return dx, dy, round(floor + 1 - z, 2)
        return None


@lru_cache(maxsize=1)
def dust2_support():
    return FootSupport(collision_mesh())


def repair_spawn_exits(clip, support):
    """Route walking crossings past the east end of the T-spawn wall on build 2000950."""
    repaired = []
    for seat in range(10):
        path = [f["p"][seat] for f in clip]
        for i in range(1, len(path)):
            x, y, z = path[i][:3]
            if not (-340 < x < 15 and -650 <= y <= -608 and 45 < z < 115
                    and path[i-1][1] < -650):
                continue
            # Start on the approach and rejoin on the clear road beyond the
            # wall. A route deliberately holding its top has no such exit.
            start = next((j for j in range(i-1, max(-1, i-17), -1)
                          if path[j][0] <= -270 and path[j][1] < -675), None)
            end = next((j for j in range(i+1, min(len(path), i+18))
                        if path[j][0] >= 24 and path[j][1] >= -604 and path[j][2] < 22), None)
            if start is None or end is None:
                continue
            span = clip[start:end+1]
            if (any(not f["p"][seat][5] or seat in f.get("jumping", ()) or
                    seat in f.get("areaHits", {}) or any(seat in s[:2] for s in f["shots"]) for f in span)
                    or any(q["owner"] == seat and start*64/5 <= q["start"] <= end*64/5
                           for q in clip[0].get("utility", ()))):
                continue
            # The brush ends near x=8. These two sidewalk bends leave room
            # for the 32-unit hull at the turn. Keep the original arrival tick.
            bends = [path[start][:2], (10., -674.), (42., -664.), (42., -611.), path[end][:2]]
            legs = [dist(a, b) for a, b in zip(bends, bends[1:])]
            steps = [dist(a[:2], b[:2]) for a, b in zip(path[start:end], path[start+1:end+1])]
            travel = [0., *accumulate(steps)]
            if len(steps) < len(legs) or not travel[-1]:
                continue
            # Keep an actual 5 Hz sample on each bend. At walking speed a
            # single straight interpolation otherwise cuts the inside corner.
            anchors = [0]
            for k, mark in enumerate(accumulate(legs[:-1]), 1):
                target = mark/sum(legs)*travel[-1]
                slots = range(anchors[-1]+1, len(steps)-(len(legs)-k)+1)
                anchors.append(min(slots, key=lambda j: abs(travel[j]-target)))
            anchors.append(len(steps))
            samples = []
            for j in range(1, len(steps)):
                leg = next(k for k in range(len(legs)) if j <= anchors[k+1])
                left, right = anchors[leg:leg+2]
                interval = travel[right]-travel[left]
                fraction = (travel[j]-travel[left])/interval if interval else (j-left)/(right-left)
                a, b = bends[leg:leg+2]
                x, y = (round(a[k] + (b[k]-a[k])*fraction, 2) for k in (0, 1))
                ground = support.spawn_road_height(x, y)
                if ground is None:
                    break
                samples.append([x, y, ground])
            if len(samples) == end-start-1:
                for j, position in enumerate(samples, start+1):
                    path[j][:3] = position
                repaired.append(dict(seat=seat, start=start, end=end))
    return repaired


def repair_stances(clip, support, frames=None):
    """Retarget a held stance and ease its approach/exit without moving aerial cues."""
    separate_double_climbs(clip, support, frames)
    runs = []
    for seat in range(10):
        start = 0
        while start < len(clip):
            p = clip[start]["p"][seat]
            end = start + 1
            while end < len(clip) and clip[end]["p"][seat][:3] == p[:3] and clip[end]["p"][seat][5] > 0:
                end += 1
            if p[5] > 0 and end-start >= 3 and all(seat not in f.get("jumping", ()) for f in clip[start:end]):
                shift = support.standing_offset(*p[:3])
                if shift:
                    runs.append((seat, start, end, shift))
            start = end

    for seat, start, end, shift in runs:
        for i in range(start, end):
            p = clip[i]["p"][seat]
            for axis in range(3):
                p[axis] = round(p[axis] + shift[axis], 2)
            clip[i].setdefault("footPlant", []).append(seat)
        add_ledge_approach(clip, seat, start, support)
    return len(runs)


def repair_b_stack(clip, frames, support, preceding=()):
    """Reconcile two archived B-stack approaches on the pinned build 2000950."""
    repairs = []
    for seat in range(10):
        nodes = [f["units"][seat][4] for f in frames]
        path = [f["p"][seat] for f in clip]
        previous = next((f["units"][seat][4] for f in reversed(preceding)
                         if f["units"][seat][4] != 5203), None) if nodes[0] == 5203 else None
        for i, node in enumerate(nodes):
            if i and nodes[i-1] != node:
                previous = nodes[i-1]
            if not path[i][5] or seat in clip[i].get("jumping", ()):
                continue
            if node in (5203, 5302):
                # The north edge was sampled off the shelf. Keep the real
                # first climb. After stepping down, repeated 5302/5203
                # decisions share the clear pavement at the foot of the box.
                if node == 5203:
                    x,y,z = (-1476.,2642.,60) if previous == 5205 else (-1486.,2680.5,9)
                    floor = support.surface(x, y, z)
                    if floor is not None:
                        path[i][:3] = [x, y, round(floor+1, 2)]
                clip[i].setdefault("physicalRoute", []).append(seat)
                continue
            if node not in (5114, 5115, 2009):
                continue
            # The southern NAV midpoint is inside a vertical face. Approach
            # the lower west shelf, then follow its top to the standing mark.
            x, y = path[i][:2]
            if node == 5114:
                goal = (x, y, 5)
            elif node == 5115:
                goal = (-1469., 2597., 60)
            else:
                goal = (-1474., 2635., 60)
            floor = support.surface(*goal)
            if floor is not None:
                path[i][:3] = [*goal[:2], round(floor+1, 2)]
                clip[i].setdefault("physicalRoute", []).append(seat)
                if node == 2009:
                    clip[i].setdefault("footPlant", []).append(seat)
        for i in range(1, len(clip)-4):
            if (nodes[i], nodes[i+1]) not in ((5205,5203), (5113,5114)):
                continue
            start, end = round((i*.2-.10)*64), round((i*.2+.75)*64)
            if any(not f["p"][seat][5] or seat in f.get("jumping", ()) for f in clip[i-1:i+5]):
                continue
            if nodes[i] == 5113 and nodes[i+2] != 5115:
                continue
            # Native jump input supplies the impulse; use the level actually
            # reached at the end of the hop, even when it is a lower shelf.
            far = path[i+4]
            command = [start, seat, *far[:2], end, round(path[i][2]-1,2),
                       round(far[2]-1,2), "follow_route"]
            command.append("duck")
            clip[0].setdefault("jumpResumes", [])
            clip[0].setdefault("jumpCommands", []).append(command)
            for f in clip[i-1:i+5]:
                f.setdefault("jumping", []).append(seat)
            repairs.append(dict(seat=seat, launch=start, edge=nodes[i:i+2]))
    return repairs


def finish_b_stack_climbs(clip, frames, support):
    """Reconstruct the two-tier crossing when an archive jumps straight across its faces."""
    repairs = []
    for seat in range(10):
        nodes = [f["units"][seat][4] for f in frames]
        path = [f["p"][seat] for f in clip]
        for i in range(2, len(clip)-8):
            if nodes[i-1:i+2] != [2009, 5164, 5111]:
                continue
            # The outgoing NAV chord runs along the vertical south face. The
            # two usable surfaces meet further north, inside the shelf footprint.
            first = next((j for j in reversed(clip[0].get("jumpCommands", []))
                          if j[1] == seat and 0 < .2*i-j[0]/64 < 1.5), None)
            if first is None:
                continue
            join = next((j for j in range(i+2, min(i+9, len(path)))
                         if path[j][0] >= -1409 and path[j][2] >= 116), None)
            if join is None:
                continue
            launch = max(round(((i-1)*.2+.10)*64), first[4]+9)
            base = max(i, (launch*5+63)//64)
            marks = [(-1474, 2640, 60)] * (base-i+1)
            # Land a full hull width inside the upper shelf. Hold there before
            # turning north: cutting this corner drops a late-arriving pawn
            # off the back lip while the reference path is already upstairs.
            upper = (-1440,2623,108)
            platform = (-1389,2624,119)
            marks.extend([(-1474,2632,60), (-1454,2625,108), upper, upper,
                          upper, (-1423,2623,108), (-1400,2623,119), platform, platform])
            delay = i+len(marks)-join
            if delay <= 0:
                continue
            # Pay for the intermediate landing out of the next stationary
            # hold. The original combat and objective event times stay fixed.
            stop = next((j for j in range(join,min(i+20,len(path)-delay-1))
                         if all(p[:3] == path[j][:3] for p in path[j+1:j+delay+2])), None)
            if stop is None or any(
                not path[j][5] or frames[j]["units"][seat][3]
                or seat in clip[j].get("areaHits", {})
                or any(seat in shot[:2] for shot in frames[j]["shots"])
                for j in range(i,stop+delay+1)
            ):
                continue
            if any(job["owner"] == seat and i*64/5 <= job["start"] <= (stop+delay)*64/5
                   for job in clip[0].get("utility", ())):
                continue
            landings = [support.surface(*point) for point in marks]
            if any(z is None for z in landings):
                continue
            for j in range(stop+delay, join+delay-1, -1):
                path[j][:3] = path[j-delay][:3]
            for j, ((x,y,_),z) in enumerate(zip(marks,landings), i):
                path[j][:3] = [x,y,round(z+1,2)]
            first[2:4] = list(marks[0][:2])
            first[6] = round(landings[0],2)
            # The brick face at the last NAV seam also stops a hull moving by
            # velocity alone. Clear it before steering north on the platform.
            rim_launch = round(((base+5)*.2-.07)*64)
            hops = [(launch, launch+46, upper, landings[0], landings[-6]),
                    (rim_launch, rim_launch+53, platform, landings[-6], landings[-1])]
            for start, end, target, takeoff, landing in hops:
                clip[0]["jumpCommands"].append([start,seat,*target[:2],end,
                    round(takeoff,2),round(landing,2),"follow_route","duck"])
            for j in range(i-1,stop+delay+1):
                clip[j].setdefault("physicalRoute", []).append(seat)
                if any(start-6 <= j*64/5 <= end for start,end,*_ in hops):
                    clip[j].setdefault("jumping", []).append(seat)
            repairs.append(dict(seat=seat, launch=launch, edge=[5164,5111]))
    return repairs


def add_ledge_approach(clip, seat, start, support):
    # Look back along the same ledge. Narrow wall tops can be several
    # moving samples long before the archived pawn finally stops on one.
    for i in range(start-1, max(0, start-13), -1):
        a, b = (clip[j]["p"][seat] for j in (i, i+1))
        if not a[5] or seat in clip[i].get("jumping", ()):
            break
        rise = b[2] - a[2]
        if 18 < rise <= 59 and dist(a[:2], b[:2]) < 55:
            # The referee recorded a step taller than CS2 can walk up.
            # Start the native jump on approach, steer along the original
            # path and leave gravity and landing to the movement controller.
            if i < 2 or i+3 >= len(clip) or any(
                seat in frame.get("jumping", ()) for frame in clip[i-2:i+4]
            ):
                break
            top = clip[min(i+3, start)]["p"][seat]
            floor = support.surface(*a[:3])
            if floor is None:
                # Some old routes store a mid-face sample between the ramp
                # and the top. Find the launch surface under that sample.
                floor = support.surface(a[0], a[1], a[2]-26)
            if floor is None:
                break
            # A moving hull rests on the high side of a sloped footprint.
            # The centre-line height alone can underestimate jump reach.
            floor = max(h for dx,dy in SOLE
                        if (h := support.surface(a[0]+dx, a[1]+dy, floor)) is not None)
            height = b[2]-1-floor
            if not 18 < height <= 60:
                break
            # On a rising approach to the limit of a standing jump,
            # launching a whole decision early costs the last few units.
            approach = clip[i-1]["p"][seat]
            lead = .06 if height > 42 and dist(a[:2], approach[:2]) > 8 else .20
            takeoff = round((i*.2-lead)*64)
            landing = round((i*.2+.56)*64)
            clip[0].setdefault("jumpResumes", [])
            job = [takeoff, seat, top[0], top[1], landing, round(floor,2),
                   round(top[2]-1,2), "follow_route"]
            # The far side of a sloping box can catch the full standing
            # hull at the apex. Tuck the legs with the game's duck input.
            if height >= 55 or (height > 45 and top[2] > b[2]+2):
                job.append("duck")
            clip[0].setdefault("jumpCommands", []).append(job)
            for frame in clip[i-1:i+3]:
                frame.setdefault("jumping", []).append(seat)
            break
        if abs(rise) > 8:
            break
        shift = support.standing_offset(*a[:3])
        if shift:
            for axis in range(3):
                a[axis] = round(a[axis]+shift[axis], 2)


def separate_double_climbs(clip, support, frames):
    # Some archive paths go from ramp to box to parapet in three decisions.
    # Borrow up to 0.8 s from the following idle hold for a real landing
    # between the jumps. Keep the route, never move a combat interaction.
    delay = 4
    for seat in range(10):
        path = [f["p"][seat] for f in clip]
        for i in range(2, len(path)-delay-2):
            low, face, box, wall = path[i-2:i+2]
            if not (18 < box[2]-low[2] <= 62 and 22 < wall[2]-box[2] <= 60
                    and low[2]+12 < face[2] < box[2]-12 and
                    dist(low[:2], box[:2]) < 80 and dist(box[:2], wall[:2]) < 56):
                continue
            if support.surface(*face[:3]) is not None or not support.standing_offset(*box[:3]):
                continue
            # Find the first long enough stop on that upper level. Only its
            # surplus still frames may be spent on the earlier box landing.
            stop = next((j for j in range(i+2,min(i+13,len(path)-delay-2))
                         if all(p[:3]==path[j][:3] for p in path[j+1:j+delay+3])), None)
            if stop is None:
                continue
            end = stop+delay
            if (any(abs(p[2]-wall[2])>12 for p in path[i+1:stop+1]) or
                any(not f["p"][seat][5] or seat in f.get("jumping", ())
                    or seat in f.get("areaHits", {})
                    or any(seat in shot[:2] for shot in f["shots"]) for f in clip[i-2:end+1])):
                continue
            if any(job["owner"] == seat and (i-2)*64/5 <= job["start"] <= end*64/5
                   for job in clip[0].get("utility", ())):
                continue
            if frames:
                events = frames[i-2:end+1]
                bomb = {(c4.get("state"), c4.get("carrier")) for f in events if (c4:=f.get("c4"))}
                if len(bomb)>1 or any(f["units"][seat][3] for f in events):
                    continue
            for j in range(end,i,-1):
                path[j][:3] = path[max(i,j-delay)][:3]

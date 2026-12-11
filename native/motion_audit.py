"""Movement checks for native CS2 picture, in ticks relative to the recorded clip."""
import math
import re


def unsafe_corrections(console, rate=64):
    # Coalesce corrections to the same player's trajectory within one decision.
    window = math.ceil(rate * .2)
    runs = []
    latest = {}
    for match in re.finditer(r"DUST_HULL_CORRECTION (\d+) (\d+) ([01])((?: -?\d+){6})",console):
        seat,tick = int(match[1]),int(match[2])
        coords=list(map(int,match[4].split()))
        lo=list(map(min,coords[:3],coords[3:]))
        hi=list(map(max,coords[:3],coords[3:]))
        run = latest.get(seat)
        if run is None or tick - (run["end_tick"]-1) > window:
            run = dict(seat=seat,start_tick=tick,end_tick=tick+1,lo=lo,hi=hi,unsafe=bool(int(match[3])))
            runs.append(run)
            latest[seat] = run
        else:
            run["end_tick"] = tick+1
            run["unsafe"] = True  # repeated forced alignment within one decision
            run["lo"] = list(map(min,run["lo"],lo))
            run["hi"] = list(map(max,run["hi"],hi))
    return [r for r in runs if r["unsafe"]]


def legacy_corrections(info):
    # Older recording.json files represent a forced relocation as a one-tick
    # gap. Longer gaps are tracking errors, not individual teleports.
    recent = {}
    issues = []
    for g in sorted(info.get("path_gaps",()),key=lambda r:r["start_tick"]):
        if g["end_tick"]-g["start_tick"] != 1:
            continue
        seat,t = g["seat"],g["start_tick"]
        if g["horizontal_error"] > 32:
            issues.append(g)
        prev = recent.get(seat)
        if prev and t-prev["start_tick"] <= math.ceil(.2*info["tick_rate"]):
            issues.append(dict(seat=seat,start_tick=prev["start_tick"],end_tick=t+1))
        recent[seat] = g
    return issues


def outside_view(run, pose):
    if pose is None or "lo" not in run:
        return False
    # Reject only bounds entirely outside one frustum plane. Include the
    # players' bodies and a little extra room at the frame edge.
    ex,ey,ez,pitch,yaw = pose
    p,y = map(math.radians,(pitch,yaw))
    cp,sp,cy,sy=math.cos(p),math.sin(p),math.cos(y),math.sin(y)
    lo,hi=run["lo"],run["hi"]
    corners=[]
    for x in (lo[0]-24-ex,hi[0]+24-ex):
        for z in (lo[2]-8-ez,hi[2]+80-ez):
            for dy in (lo[1]-24-ey,hi[1]+24-ey):
                along=x*cy+dy*sy
                depth=along*cp-z*sp
                side=x*sy-dy*cy
                up=along*sp+z*cp
                corners.append((depth,1.4*depth-side,1.4*depth+side,.8*depth-up,.8*depth+up))
    return any(max(plane)<0 for plane in zip(*corners))


def check_motion(info, first, end, pose=None):
    # first/end are absolute DEM ticks. Audit logs count from the first
    # referee sample included in this DEM, including tapes made with --start.
    rate=info["tick_rate"]
    start_seconds=info.get("first_frame_time",0)
    base=round(info["round_origin_tick"]+start_seconds*rate)
    # Repeated clear-space snaps can also jitter on screen. Use the old
    # relocation log for these when no exact swept bounds are available.
    issues = list(info["unsafe_corrections"] if "unsafe_corrections" in info else legacy_corrections(info))
    issues.extend((info.get("jump_audit") or {}).get("discrepancies",()))
    for issue in sorted(issues,key=lambda item:item["start_tick"]):
        a,b=issue["start_tick"],issue["end_tick"]
        if base+a < end and base+b > first and not outside_view(issue,pose):
            raise ValueError(f"CS2 移动复核：{issue['seat']} 号，回合 {start_seconds+a/rate:.2f}–"
                             f"{start_seconds+b/rate:.2f} 秒，路线受阻、强制校位或跳跃轨迹异常")

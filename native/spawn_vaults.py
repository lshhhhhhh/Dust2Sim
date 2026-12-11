"""Native vaults for archived paths crossing the T-spawn parapet on build 2000950."""
from functools import lru_cache


def repair_spawn_vaults(clip, support):
    @lru_cache(maxsize=None)
    def highest(x,y):
        # The recorded midpoint at the face of this wall can be over 50
        # units above the street. Find the actual intersected surface.
        for guess in range(178,-10,-16):
            height = support.surface(x,y,guess)
            if height is not None:
                return round(height+1,2)
        return None

    changes = []
    for seat in range(10):
        path = [f["p"][seat] for f in clip]
        for i in range(2,len(path)-2):
            x,y,_ = path[i][:3]
            if not (-515 < x < -130 and -650 < y < -632 and path[i-1][1] <= -650):
                continue
            j = next((k for k in range(i-1,max(-1,i-6),-1) if path[k][1] <= -662), None)
            exit_index = next((k for k in range(i+1,min(len(path),i+29))
                               if path[k][1] <= -662 or path[k][1] >= -585),None)
            if j is None or exit_index is None or j < 1:
                continue
            retreat = path[exit_index][1] <= -662
            end = exit_index if retreat else min(exit_index+4,len(path)-1)
            if any(not f["p"][seat][5] or seat in f.get("jumping", ()) or
                   seat in f.get("areaHits", {}) or any(seat in s[:2] for s in f["shots"])
                   for f in clip[j-1:end+1]):
                continue
            if any(job["owner"]==seat and (j-1)*64/5 <= job["start"] <= end*64/5
                   for job in clip[0].get("utility",())):
                continue
            targets = []
            for k in range(j,exit_index):
                px,py,pz = path[k][:3]
                if retreat:
                    # A feint that comes back on the same sidewalk.
                    py = min(py,-662.)
                elif -650 < py <= -610 and pz > 40:
                    # Centre the hull on the ledge it is meant to traverse,
                    # clear of the end faces between the three stone tiers.
                    py = max(-636.,min(py,-625.))
                    if pz>125:
                        px = min(px,-362.)
                    elif pz>80:
                        px = max(-326.,min(px,-205.))
                floor = highest(px,py)
                if floor is None:
                    break
                targets.append([px,py,floor])
            if len(targets)!=exit_index-j:
                continue
            for k,point in enumerate(targets,j):
                path[k][:3] = point
            if not retreat:
                start_tick = round((j*.2-.10)*64)
                end_tick = round(end*64/5)
                far = path[end]
                launch = highest(*[(a+b)/2 for a,b in zip(path[j-1][:2],path[j][:2])])
                job = [start_tick,seat,*far[:2],end_tick,(launch or path[j][2])-1,
                       far[2]-1,"follow_route","duck","ground_buffer"]
                clip[0].setdefault("jumpResumes",[])
                clip[0].setdefault("jumpCommands",[]).append(job)
                for f in clip[j-1:end+1]:
                    f.setdefault("jumping",[]).append(seat)
            changes.append(dict(seat=seat,start=j,end=end,kind="retreat" if retreat else "vault"))
    return changes

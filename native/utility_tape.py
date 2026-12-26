"""Convert the referee's utility tracks into round-relative SourceTV cues."""

import math


def utility_track(row, frames, nav):
    origin = frames[0]["t"]
    first, last = origin, frames[-1]["t"]
    rules = row["header"].get("utility", {})
    travel = rules.get("travel_by_kind", {})
    # Optional authoritative SourceTV-rate samples, indexed by the release turn.
    tracks = {}
    for track in row.get("utility_world_tracks", ()):
        key = (track["owner"],track["kind"],track["release_turn"])
        if key in tracks:
            raise ValueError(f"Duplicate utility world track {key}")
        tracks[key] = track
    recorded = {}
    active, jobs, fires = {}, [], {}

    def tick(t):
        return round((t-origin)*64/5)

    for f in row["frames"]:
        t = f["t"]
        for release in f.get("throw_events", ()):
            if release.get("phase")=="release" and "world_track" in release:
                recorded[release["owner"], release["kind"], t] = release["world_track"]
        for flight in (*f.get("area_flights", ()), *f.get("flights", ())):
            kind, owner, path = flight.get("kind", "flash"), flight["owner"], flight["trail"]
            if not path:
                continue
            key = (owner, kind, t-len(path)+1)
            if key not in active:
                job = dict(kind=kind, owner=owner, start=key[2], height=nav[f["units"][owner][4]][2],
                           path=path, travel_ticks=flight.get("travel_ticks", travel.get(kind, 8)))
                active[key] = job
                jobs.append(job)
            active[key]["path"] = path
        for event in (*f.get("area_events", ()), *f.get("bursts", ())):
            kind = event.get("kind", "flash")
            if kind == "extinguish":
                if event["node"] in fires:
                    fires[event["node"]]["extinguished"] = True
                continue
            owner, node = event["owner"], event["node"]
            start = t-event.get("travel_ticks", travel.get(kind, len(event.get("trail", ())) - 1 or 8))
            job = active.pop((owner,kind,start), None)
            if job is None:
                job = next((v for k,v in active.items() if k[:2]==(owner,kind)), None)
                if job:
                    active.pop((owner,kind,job["start"]))
                else:
                    job = dict(kind=kind,owner=owner,start=start,height=nav[f["units"][owner][4]][2],
                               path=[f["units"][owner][:2]])
                    jobs.append(job)
            job.update(end=t, node=node)
            job["path"] = event.get("trail") or [*job["path"],nav[node][:2]]
            if kind == "flash":
                full = rules.get("flash_full_ticks",9)
                fade = rules.get("flash_effect_ticks",27)
                job["blind"] = [[int(i),d, max(d,round(fade*(1 if d>=full else .4)))]
                                for i,d in event.get("affected",{}).items() if d>0]
            if kind == "fire":
                if node in fires:
                    fires[node]["until"] = t
                fires[node] = job
        burning = {v["node"]:v["until"] for v in f.get("fires",())}
        for node,job in list(fires.items()):
            job["until"] = burning.get(node,t)
            if node not in burning:
                del fires[node]
    result = []
    for job in jobs:
        a, b = job["start"], job.get("end")
        if a>last or (b is not None and max(job.get("until",b),b+max((v[2] for v in job.get("blind",[])),default=0))<first):
            continue
        xy = job["path"]
        duration = b-a if b is not None else job["travel_ticks"]
        floor = nav[job["node"]][2] if "node" in job else job["height"]
        h0 = 4.4*job["height"]+62
        h1 = 4.4*floor + {"fire":3,"smoke":5,"he":18,"flash":48}[job["kind"]]
        path = []
        for i,(x,y) in enumerate(xy):
            u = i/max(1,len(xy)-1) if b is not None else i/max(1,duration)
            # The source stores horizontal samples only. Present a shallow arc between the two recorded floors.
            z = (1-u)*h0 + u*h1 + 4*u*(1-u)*56
            path.append([tick(a+u*duration),round(-2476+4.4*x,2),round(3239-4.4*y,2),round(z,2)])
        end = b if b is not None else a+duration
        result.append(dict(kind=job["kind"],owner=job["owner"],start=tick(a),end=tick(end),
                           landed=b is not None and b<=last,path=path,
                           until=tick(job.get("until",end)),blind=job.get("blind",[]),
                           extinguished=job.get("extinguished",False)))
        key = (job["owner"],job["kind"],a)
        track = tracks.get(key)
        if track is None and key in recorded:
            result[-1]["refereeTrack"] = True
            # A referee tick is 12.8 Source ticks. Preserve the original
            # bounce points while snapping the last sample to the event.
            samples = recorded[key]
            span = tick(end)-tick(a)
            if len(samples)<2 or len(samples)>span+1 or samples[-1][0]<=0:
                raise ValueError(f"Invalid referee trajectory at turn {a}")
            path = []
            for i,(t,x,y,z) in enumerate(samples):
                at = round(t*span/samples[-1][0])
                at = min(span-(len(samples)-1-i),max(at,path[-1][0]+1 if path else 0))
                path.append([at,x,y,z])
            if b is None:
                # No landing exists yet in an unfinished source round.
                path = [v for v in path if v[0]<=tick(row["frames"][-1]["t"])-tick(a)]
                result[-1].update(path=[[tick(a)+t,x,y,z] for t,x,y,z in path],worldTrack=True)
            else:
                track = dict(samples=path)
        if track is not None:
            samples=track["samples"]
            duration_ticks=tick(end)-tick(a)
            if (len(samples)<2 or
                any(not isinstance(s,(list,tuple)) or len(s)!=4 or type(s[0])!=int or
                    not all(isinstance(v,(int,float)) and math.isfinite(v) for v in s)
                    for s in samples) or samples[0][0]!=0 or
                abs(samples[-1][0]-duration_ticks)>1 or
                any(y[0]<=x[0] for x,y in zip(samples,samples[1:]))):
                raise ValueError(f"Inconsistent 64 Hz utility world track at release turn {a}")
            result[-1].update(path=[[tick(a)+t,x,y,z] for t,x,y,z in samples],worldTrack=True)
    return result

"""Record one league round on an isolated local CS2 SourceTV server."""
import argparse
from collections import Counter
from camera_turns import stage_turns, turn_report
from scope_tape import audit_scopes, scope_track, stage_lateral_misses
from smoke_cues import native_smoke_cues, recording_frames, verify_smoke_timing
from spawn_vaults import repair_spawn_vaults
import bisect
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile

from replay_io import load_match, ROOT, LAB
from foot_support import dust2_support, finish_b_stack_climbs, repair_b_stack, repair_spawn_exits, repair_stances
from motion_audit import unsafe_corrections
from utility_tape import utility_track
from restore_renderer import compatible_server


HERE=Path(__file__).resolve().parent
DEFAULT_SERVER=ROOT/".cache/dust-demo-native/game"
# A defuse plays two announcements in sequence. Leave a breath after the second.
ROUND_OUTRO_SECONDS = 5.0
END_REASONS = {"守方解除装置":"BombDefused", "装置倒计时结束":"TargetBombed",
               "攻方全员出局":"CTsWin", "守方全员出局":"TerroristsWin", "守方守到超时":"TargetSaved"}


def round_ending(row):
    result = row.get("result") or {}
    result = result if isinstance(result, dict) else {"score": result}
    reason = row.get("reason") or result.get("reason")
    if reason in END_REASONS:
        return END_REASONS[reason]
    score = row.get("round_score", result.get("score"))
    return "TerroristsWin" if score == [1, 0] else "CTsWin" if score == [0, 1] else None
SIDE_MODELS=("agents/models/tm_phoenix/tm_phoenix.vmdl","agents/models/ctm_sas/ctm_sas.vmdl")


def recorder_fingerprint():
    digest = hashlib.sha256()
    for name in ("record_demo.py", "camera_turns.py", "scope_tape.py", "replay.js", "DustReplay.cs", "utility_tape.py", "ReplayUtility.cs", "motion_audit.py", "smoke_cues.py", "foot_support.py", "spawn_vaults.py", "restore_renderer.py", "replay_io.py"):
        digest.update((HERE / name).read_bytes())
    return digest.digest()


def stop_tick(path):
    # PBDEMS2 points to the trailing DEM_FileInfo command. Its command tick is
    # the native recorder clock even for rounds with no shots or deaths.
    with path.open("rb") as stream:
        if stream.read(8) != b"PBDEMS2\0":
            raise ValueError(f"Expected a CS2 demo: {path}")
        stream.seek(int.from_bytes(stream.read(4), "little"))
        if stream.read(1) != b"\x02":
            raise ValueError(f"Missing CS2 demo footer: {path}")
        tick = 0
        for shift in range(0, 35, 7):
            byte = stream.read(1)
            if not byte:
                break
            tick |= (byte[0] & 127) << shift
            if byte[0] < 128:
                return tick
    raise ValueError(f"Invalid CS2 demo footer: {path}")


def recording_info(tape):
    try:
        info = json.loads(tape.with_suffix(".recording.json").read_bytes())
        with tape.open("rb") as stream:
            if info["demo_sha256"] == hashlib.file_digest(stream, "sha256").hexdigest():
                return info
    except (FileNotFoundError, ValueError, KeyError, TypeError):
        pass
    return None


def staging_copy(src, dst):
    # Only game assets and libraries are shared. All runtime settings/logs are private.
    if Path(src).suffix.lower() in (".vpk",".dll",".exe",".pdb",".png"):
        os.link(src,dst)
    else:
        shutil.copyfile(src,dst)
    return dst


def compile_plugin(css, plugin):
    plugin.mkdir(parents=True, exist_ok=True)
    compilers=list(Path(os.environ["ProgramFiles"]).glob("Microsoft Visual Studio/*/*/MSBuild/Current/Bin/Roslyn/csc.exe"))
    if not compilers:
        raise RuntimeError("Visual Studio Roslyn compiler not installed")
    runtime=next((css/"dotnet/shared/Microsoft.NETCore.App").glob("10.*"))
    refs=[p for p in runtime.glob("*.dll") if p.name.startswith("System.") and ".Native." not in p.name]
    refs.extend([runtime/"netstandard.dll",css/"api/CounterStrikeSharp.API.dll",
                 css/"shared/BotControllerApi/BotControllerApi.dll"])
    # The copied DLL may be a hard link to the older staging server.
    target=plugin/"DustReplay.dll"
    target.unlink(missing_ok=True)
    cmd=[str(sorted(compilers)[0]),"/nologo","/noconfig","/nostdlib+","/target:library","/langversion:latest",
         "/out:"+str(target),*["/r:"+str(p) for p in refs],str(HERE/"DustReplay.cs"),str(HERE/"ReplayUtility.cs")]
    # A checkout path containing spaces or long absolute paths can push Roslyn's
    # reference list past the Windows CreateProcess limit.
    with tempfile.TemporaryDirectory() as tmp:
        response = Path(tmp)/"compile.rsp"
        response.write_text("\n".join('"'+s+'"' for s in cmd[1:] if s!="/noconfig"),encoding="utf-8-sig")
        out=subprocess.run([cmd[0],"/noconfig","@"+str(response)],capture_output=True,text=True,errors="replace")
    if out.returncode:
        raise RuntimeError(out.stdout+out.stderr)


def stage_vip_jump(tape, edge, seat, begin, step, last_ms):
    """The archived and current VIP edge both contain three flights, separated by rests."""
    points = edge.get("points_world", ())
    if step != 25 or len(points) != 82 or edge["duration_ms"] != 81*step:
        raise ValueError("Unrecognized Inferno VIP motion samples")
    # The second impulse needs one additional server tick for hull contact
    # on the low wall. Subsequent launches retain the recorded schedule.
    for first, last, delay in ((0, 23, 0), (27, 47, 1), (51, 81, 0)):
        start, end = begin + first*step, begin + last*step
        if end <= 0 or start >= last_ms:
            continue
        x, y, z = points[last]
        takeoff = points[first][2]
        if start < 0:
            # A cut can open in any flight or on either intermediate support.
            seconds = (end-start)/1000
            tape.setdefault("airStart", {})[seat] = (z-takeoff)/seconds + 400*seconds + 800*start/1000
            continue
        tape.setdefault("jumpResumes", [])
        tape.setdefault("jumpCommands", []).append([
            round(start*64/1000)+delay, seat, x, y, round(end*64/1000), takeoff, z,
            "follow_route", "stand", "ground_buffer"])


def stage_sampled_edges(clip, frames, movement, nav):
    """Forward the measured path for just the actors traversing a sampled link."""
    edges = {(e["start"],e["end"]):e for e in movement.get("sampled_edges",())}
    if not edges:
        return
    step = movement["physics_ms"]
    for k,frame in enumerate(frames[1:]):
        for seat,offset,a,b,phase in frame.get("sampled_motion",()):
            edge = edges[a,b]
            points = frame["ground_steps"]
            if len(points) * step + step != 200:
                raise ValueError("Missing samples in recorded movement")
            samples = [[round(-2476+4.4*x,3),round(3239-4.4*y,3),round(4.4*z+1,3)]
                       for x,y,z in (row[seat] for row in points)]
            clip[k].setdefault("sampledPaths",{})[seat] = samples
            duration = edge.get("flight_ms", edge["duration_ms"])
            if edge["kind"] == "step" or phase*step >= duration:
                continue
            if seat not in clip[k].setdefault("jumping",[]):
                clip[k]["jumping"].append(seat)
            if edge["kind"] != "jump" or (phase and k):
                continue
            begin = k*200 + offset - phase*step
            if edge.get("name") == "vip":
                stage_vip_jump(clip[0], edge, seat, begin, step, (len(clip)-1)*200)
                continue
            end = round((begin+duration)*64/1000)
            x,y,z = nav[b]
            dest = [round(-2476+4.4*x,2),round(3239-4.4*y,2)]
            if begin < 0:
                # The cut starts mid-arc. Resume velocity without a second launch.
                rise = (z-nav[a][2])*4.4 - (9 if edge.get("duck") else 0)
                v0 = rise/(duration/1000) + 400*duration/1000
                clip[0].setdefault("airStart",{})[seat] = v0 + 800*begin/1000
                continue
            clip[0].setdefault("jumpResumes",[])
            command = [round(begin*64/1000),seat,*dest,end,round(4.4*nav[a][2],2),
                       round(4.4*z,2),"follow_route"]
            if edge.get("duck"):
                command.append("duck")
            clip[0].setdefault("jumpCommands",[]).append(command)


def stage_balcony_runup(clip, frames):
    """Round the running turn from Inferno apartments over the truck-side rail."""
    def point(t, seat):
        k, j = divmod(t, 8)  # 25 ms samples within each 200 ms decision
        f = clip[k]
        if not j:
            return f["p"][seat]
        path = f.get("sampledPaths", {}).get(seat)
        return path[j-1] if path else f["groundSteps"][j-1][seat]

    def curve(a, b, c, d, t):
        s = 1-t
        return [round(s**3*a[i]+3*t*s*s*b[i]+3*t*t*s*c[i]+t**3*d[i], 3)
                for i in (0, 1)]

    for k, frame in enumerate(frames[1:]):
        for seat, offset, src, dst, phase in frame.get("sampled_motion", ()):
            # This corner's two rails stop a standing hull at x=2092, y=-140.
            # Only change an uninterrupted west-to-east run, never a firefight,
            # a stationary launch, or a clip that opens in mid-air.
            if (src, dst, phase) != (4064, 6686, 0) or offset % 25:
                continue
            start = k*8 + offset//25
            if start < 16 or start+28 > (len(clip)-1)*8:
                continue
            span = clip[(start-16)//8:(start+28+7)//8]
            if any("groundSteps" not in f or not f["p"][seat][5] or
                   any(seat in shot[:2] for shot in f["shots"]) for f in span):
                continue
            before = point(start-16, seat)[:2]
            if math.dist(before, (2011, -160)) > 8:
                continue
            # The referee holds XY for 100 ms to clear the rail. Start the
            # turn inside it instead. Match the two horizontal tangents at
            # launch and rejoin the recorded path 600 ms into the flight.
            x, y = point(start, seat)[:2]
            launch = [x-14, y-15]
            tangent = (140, 78)
            approach = [before[0]+27, before[1]]
            enter = [p-v*.4/3 for p, v in zip(launch, tangent)]
            leave = [p+v*.6/3 for p, v in zip(launch, tangent)]
            end = point(start+24, seat)[:2]
            after = point(start+28, seat)[:2]
            exit_ctrl = [p-2*(q-p) for p, q in zip(end, after)]
            for n in range(-15, 1):
                point(start+n, seat)[:2] = curve(before, approach, enter, launch, 1+n/16)
            for n in range(1, 24):
                point(start+n, seat)[:2] = curve(launch, leave, exit_ctrl, end, n/24)


def stage_round(data, number, start, seconds, models, *, source_frames=None):
    if not 1<=number<=len(data["rounds"]):
        raise ValueError("Round outside replay")
    r=data["rounds"][number-1]
    header=r["header"]
    map_name=header.get("map","de_dust2")
    if header.get("tick_ms")!=200:
        raise ValueError("Expected replay at 5 Hz")
    navigation = header.get("navigation")
    if map_name=="de_inferno" and header.get("build")==2000952:
        if navigation not in ("inferno/navigation-inferno.json", "inferno/navigation-inferno-hay.json"):
            raise ValueError("Unknown Inferno navigation")
        graph = HERE.parent/navigation
    elif map_name=="de_dust2" and header.get("build")==2000950:
        graph = HERE.parent/"dust2/navigation.json"
        if navigation in ("dust2/navigation-1.1.1.json", "dust2/navigation-1.1.7.json",
                          "dust2/navigation-2.0.2.json"):
            graph = graph.with_name(Path(navigation).name)
    else:
        raise ValueError("Expected a supported Dust II or Inferno replay")
    nav=json.loads(graph.read_bytes())["nodes"]
    frames=source_frames if source_frames is not None else recording_frames(r["frames"],start,seconds)
    if not frames or any(b["t"]!=a["t"]+1 for a,b in zip(frames,frames[1:])):
        raise ValueError("Expected contiguous recorded frames in the requested time range")
    teams=r.get("teams",[0,1])
    cast=[models.get(data["teams"][k],SIDE_MODELS[side]) for side,k in enumerate(teams)]
    names=[f"{data['teams'][teams[i//5]]}-{i}" for i in range(10)]
    clip=[]
    for frame in frames:
        heights=frame.get("ground_z")
        points=[[-2476+4.4*u[0],3239-4.4*u[1],4.4*(heights[i] if heights is not None else nav[u[4]][2])+1]
                for i,u in enumerate(frame["units"])]
        actors,guns=[],[]
        for i,(u,kit) in enumerate(zip(frame["units"],frame["kit"])):
            pos=points[i]
            pitch,yaw=0,-kit[6]
            target=next((s[1] for s in frame["shots"] if s[0]==i),None) if "aim" not in frame else None
            if target is not None:
                dx,dy,dz=[a-b for a,b in zip(points[target],pos)]
                yaw=math.degrees(math.atan2(dy,dx))
                pitch=-math.degrees(math.atan2(dz,math.hypot(dx,dy)))
            actors.append([*[round(x,2) for x in (*pos,pitch,yaw)],u[2]])
            variant=frame["gun_sides"][i] if "gun_sides" in frame else i//5
            choices={"awp":"awp","deagle":"deagle","rifle":"ak47" if variant==0 else "m4a1","smg":"mac10" if variant==0 else "mp9",
                     "pistol":"glock" if variant==0 else ("usp_silencer" if "shot_offsets_ms" in frame else "hkp2000")}
            guns.append("weapon_knife" if i in frame.get("knives", ()) else "weapon_"+choices[kit[1]])
        clip.append(dict(p=actors,guns=guns,shots=[[s[0],s[1],s[4]] for s in frame["shots"]]))
        pickups = [e["seat"] for e in frame.get("weapon_events", ()) if e["kind"] == "pickup"]
        if pickups:
            clip[-1]["pickups"] = pickups
        for damage in frame.get("area_damage",()):
            seat=damage["seat"]
            sources=[e["owner"] for e in frame.get("area_events",()) if e.get("kind")=="he"
                     and e.get("affected",{}).get(str(seat),e.get("affected",{}).get(seat,0))>0]
            clip[-1].setdefault("areaHits",{})[seat]=[64 if sources else 8,
                                                     sources[0] if len(sources)==1 else None]
    movement = r["header"].get("movement", {})
    sampled_walk = (movement.get("replay_sample_ms") == 25 and
                    any(f.get("ground_steps") for f in frames[1:]))
    routes = movement.get("jump_routes", ())
    if routes:
        steps = {pair for route in routes for pair in zip(route,route[1:])}
        takeoffs = {(route[0],route[1]):route for route in routes}
        # A 25 ms movement substep can finish the approach and enter the
        # jump within the same replay frame. The previous nearest node is
        # then still a neighbor of the takeoff. Match only a unique first
        # air node, never a later midair sample or an unrelated approach.
        first_air = {route[1]:route for route in routes if len(route)>2
                     and sum(other[1] == route[1] for other in routes) == 1}
        # A cut can begin 200 or 400 ms into the measured CS2 trajectory.
        midair_vz = {node:301.99-800*.2*phase for route in routes
                     for phase,node in enumerate(route[1:-1],1)}
        clip[0]["airStart"] = {seat:midair_vz[u[4]] for seat,u in enumerate(frames[0]["units"])
                               if u[2] and u[4] in midair_vz}
        resume=[]
        for seat in clip[0]["airStart"]:
            node=frames[0]["units"][seat][4]
            route=next(r for r in routes if node in r[1:-1])
            x,y,_=nav[route[-1]]
            resume.append([0,seat,round(-2476+4.4*x,2),round(3239-4.4*y,2),
                           round((len(route)-1-route.index(node))*64/5)])
        clip[0]["jumpResumes"]=resume
        launches = []
        for i,(before,after) in enumerate(zip(frames,frames[1:])):
            flying = []
            for seat,(a,b) in enumerate(zip(before["units"],after["units"])):
                pair = a[4], b[4]
                if (pair not in steps and sampled_walk and b[4] in first_air and a[4] not in midair_vz):
                    start = first_air[b[4]][0]
                    if math.dist(a[:2], nav[start][:2]) * 4.4 <= 48:
                        pair = start, b[4]
                if a[2] and pair in steps:
                    flying.append(seat)
                    if pair in takeoffs:
                        route = takeoffs[pair]
                        x,y,_ = nav[route[-1]]
                        launches.append([round(i*64/5),seat,round(-2476+4.4*x,2),round(3239-4.4*y,2),
                                         round((i+len(route)-1)*64/5),round(4.4*nav[route[0]][2],2),
                                         round(4.4*nav[route[-1]][2],2)])
            if flying:
                clip[i]["jumping"] = flying
        # Archived navigation on build 2000950 records these two A-short
        # ascents as single walk edges. A standing hull cannot step up either
        # face. Give the stock movement controller a run-up and a landing
        # along the player's recorded path, preserving the referee clock.
        for i in range(1,len(frames)-3):
            for seat,(a,b) in enumerate(zip(frames[i]["units"],frames[i+1]["units"])):
                edge=a[4],b[4]
                if not a[2] or edge in steps or edge not in ((4109,1570),(4781,4782)):
                    continue
                approach=clip[i-1]["p"][seat]
                near,far=(clip[j]["p"][seat] for j in (i+2,i+3))
                x,y=(round(near[k]+.8*(far[k]-near[k]),2) for k in (0,1))
                takeoff=round((i*.2-.175)*64)
                landing=round((i+3)*64/5)
                launches.append([takeoff,seat,x,y,landing,round(approach[2]-1,2),round(far[2]-1,2),"follow_route"])
                for frame in clip[i-1:i+3]:
                    if seat not in frame.setdefault("jumping",[]):
                        frame["jumping"].append(seat)
        clip[0]["jumpCommands"] = launches
    stage_sampled_edges(clip,frames,r["header"].get("movement",{}),nav)
    # Snapshots close a 200 ms action. A tap is audible at its beginning.
    # Progress > 1 already in the first snapshot means the sound predates this cut.
    taps = []
    for i, frame in enumerate(frames[1:]):
        if frame.get("site"):
            taps.extend([round(i*64/5), seat] for seat,u in enumerate(frame["units"])
                        if seat >= 5 and u[2] > 0 and u[3] == 1 and frames[i]["units"][seat][3] != 1)
    if taps:
        clip[0]["defuseTaps"] = taps
    # New archives play out the round-ending interval. Old archives stop
    # exactly on the winning frame and need the entire native outro.
    full_end = frames[-1]["t"] == r["frames"][-1]["t"]
    post = frames[-1].get("post_round")
    won_at = post["won_at"] if post else r["frames"][-1]["t"]
    if frames[0]["t"] <= won_at <= frames[-1]["t"] and (ending := round_ending(r)):
        clip[-1]["roundEnd"] = ending
        played = (frames[-1]["t"] - won_at)/5
        tail = max(0, ROUND_OUTRO_SECONDS-played) if full_end else 0
        clip[-1]["outroTicks"] = round((tail + .5)*64)
        if post:
            clip[-1]["decisionTick"] = ((won_at-frames[0]["t"])*64+4)//5
    planted = next((f for f in frames if f["t"]<=won_at and f.get("site") and f.get("fuse") is not None), None)
    if planted is not None:
        c4 = planted.get("c4") or {}
        node = c4.get("node", r["header"].get("site_nodes", {}).get(planted["site"]))
    if planted is not None and node is not None:
        x,y = c4.get("pos") or nav[node][:2]
        start_tick = frames[0]["t"]
        previous = next((f for f in reversed(r["frames"]) if f["t"] < planted["t"] and not f.get("site")), None)
        planter = ((previous or {}).get("c4") or {}).get("carrier")
        cue = dict(tick=round((planted["t"]-start_tick)*64/5),
            fuse=round((planted["fuse"]-start_tick)*64/5), site=0 if planted["site"]=="A" else 1,
            position=[round(-2476+4.4*x,2),round(3239-4.4*y,2),round(4.4*nav[node][2]+1,2)],
            planter=planter, announce=previous is not None and previous["t"]==planted["t"]-1)
        if "fuse_ticks" in r["header"].get("timing",{}):
            cue["duration"] = r["header"]["timing"]["fuse_ticks"]*.2
        before = next((f for f in reversed(r["frames"]) if f["t"]==won_at-1), None)
        if clip[-1].get("roundEnd") == "BombDefused" and before:
            candidates = [i for i in range(5,10) if before["units"][i][3]>0]
            if len(candidates)==1:
                cue["defuser"] = candidates[0]
        clip[0]["bomb"] = cue
    smokes_out = native_smoke_cues(frames, nav)
    if smokes_out:
        clip[0]["smokes"] = smokes_out
    utility = utility_track(r,frames,nav)
    if r.get("recording_fixture") == "native-he-practice":
        if len(frames)<30 or utility or any(f["shots"] for f in frames):
            raise ValueError("Use an empty practice round for the native throw calibration")
        trial=r["practice_throw"]
        seat=int(trial["seat"])
        if not 0<=seat<10:
            raise ValueError("Invalid practice thrower")
        for item in clip:
            item["p"][seat][3:5]=[float(trial["pitch"]),float(trial["yaw"])]
            item.pop("aim",None)
        utility=[dict(kind="he",owner=seat,start=128,end=256,until=256,landed=False,
                      blind=[],path=[],captureEngineThrow=True)]
    if utility:
        clip[0]["utility"] = utility
    # Smooth discrete-grid walk stalls (walk_speed_ratio=0.52 causes 0->step->0 alternating
    # ticks in 5 Hz nav-grid coordinates). Purely visual interpolation on short 1-2 tick
    # walking stalls while preserving exact arrival ticks, real stationary holds, and gunfights.
    if "ground_z" not in frames[0] and len(clip) >= 3 and any("walking" in f for f in frames):
        orig_xyz = [[list(item["p"][i][:3]) for i in range(10)] for item in clip]
        for i in range(10):
            k = 1
            while k < len(clip) - 1:
                if (
                    clip[k]["p"][i][5] > 0
                    and clip[k - 1]["p"][i][5] > 0
                    and i in frames[k].get("walking", ())
                    and math.dist(orig_xyz[k][i][:2], orig_xyz[k - 1][i][:2]) < 1.0
                ):
                    end = k
                    while (
                        end + 1 < len(clip) - 1
                        and clip[end + 1]["p"][i][5] > 0
                        and i in frames[end + 1].get("walking", ())
                        and math.dist(orig_xyz[end + 1][i][:2], orig_xyz[k - 1][i][:2]) < 1.0
                    ):
                        end += 1
                    run_len = end - k + 1
                    nxt = end + 1
                    step_dist = math.dist(orig_xyz[nxt][i][:2], orig_xyz[k - 1][i][:2])
                    fired = any(
                        any(s[0] == i for s in frames[t].get("shots", ()))
                        for t in range(k, end + 1)
                    )
                    jumping = any(i in f.get("jumping",()) for f in clip[k-1:nxt])
                    if run_len <= 2 and 4.0 < step_dist < 140.0 and clip[nxt]["p"][i][5] > 0 and not fired and not jumping:
                        p0, p1 = orig_xyz[k - 1][i], orig_xyz[nxt][i]
                        for m in range(k, end + 1):
                            alpha = (m - (k - 1)) / (run_len + 1)
                            for ax in range(3):
                                clip[m]["p"][i][ax] = round(p0[ax] + (p1[ax] - p0[ax]) * alpha, 2)
                    k = nxt
                else:
                    k += 1
    if sampled_walk or map_name=="de_inferno" or r["header"].get("rules_revision") in ("21-rc2", "21-rc3", "21-rc4"):
        clip[0].update(hullWalk=True,spawnExits=[],bStack=[],repairedStances=0)
    else:
        support = dust2_support()
        clip[0]["spawnExits"] = repair_spawn_exits(clip, support)
        clip[0]["spawnExits"].extend(repair_spawn_vaults(clip,support))
        clip[0]["bStack"] = repair_b_stack(clip, frames, support,
                                             r["frames"][:frames[0]["t"]-r["frames"][0]["t"]])
        clip[0]["repairedStances"] = repair_stances(clip, support, frames)
        clip[0]["bStack"].extend(finish_b_stack_climbs(clip, frames, support))
    for k,frame in enumerate(frames[1:]):
        steps = frame.get("ground_steps")
        if steps and clip[0].get("hullWalk"):
            if len(steps)!=7 or any(len(points)!=10 for points in steps):
                raise ValueError(f"Incomplete 25 ms movement samples at turn {frame['t']}")
            clip[k]["groundSteps"] = [[[round(-2476+4.4*x,3),round(3239-4.4*y,3),round(4.4*z+1,3)]
                                        for x,y,z in points] for points in steps]
            continue
        mid=frame.get("ground_mid")
        if not mid:
            continue
        points=[]
        for i,(x,y,z) in enumerate(mid):
            # Carry verified footing corrections through the half-tick sample.
            # Hand-routed vaults and airborne links keep their existing native path.
            if any(i in item.get(key,()) for item in clip[k:k+2] for key in ("physicalRoute","jumping")):
                points.append(None)
                continue
            pos=[-2476+4.4*x,3239-4.4*y,4.4*z+1]
            for endpoint,item in zip(frames[k:k+2],clip[k:k+2]):
                u=endpoint["units"][i]
                raw=(-2476+4.4*u[0],3239-4.4*u[1],4.4*endpoint["ground_z"][i]+1)
                for axis in range(3):
                    pos[axis]+=(item["p"][i][axis]-raw[axis])*.5
            points.append([round(axis,3) for axis in pos])
        clip[k]["groundMid"]=points
    if "aim" in frames[0]:
        # Each snapshot describes the preceding decision. The judge turns at
        # constant speed and can reach a small angle well before the next sample.
        speed = r["header"]["aim_turn_deg_per_tick"]
        if speed<=0:
            raise ValueError("Invalid recorded turn speed")
        pitch = [0.]*len(names)
        for index,(before,after) in enumerate(zip(frames,frames[1:])):
            cameras=[]
            for seat,(start_yaw,end_yaw,node) in enumerate(after["aim"]):
                delta = (end_yaw-start_yaw+180)%360-180
                target_pitch=pitch[seat] if r["header"].get("rules_version",0)>=12 else 0.
                moving_focus=seat in after.get("moving_preaim",())
                if node is not None:
                    u=(after if moving_focus else before)["units"][seat]
                    nx,ny,nz=nav[node]
                    distance=4.4*math.hypot(nx-u[0],ny-u[1])
                    # The 2D judge records yaw. The native camera looks at the upper torso.
                    if distance > 16.0:
                        target_pitch=-math.degrees(math.atan2(4.4*(nz-nav[u[4]][2])-12,
                                                               distance))
                    else:
                        target_pitch=0.
                cameras.append([-start_yaw,-delta,200*abs(delta)/speed,pitch[seat],target_pitch])
                if moving_focus and node is not None:
                    cameras[-1].append([-2476+4.4*nx,3239-4.4*ny,speed,4.4*nz+1])
                pitch[seat]=target_pitch
            clip[index]["camera"]=cameras
    if r["header"].get("rules_version",0) >= 10:
        # Frames describe the end of an action. The first clipped frame is the
        # starting snapshot. Only the next frame's shots belong after that cut.
        for item in clip:
            item.update(fire=[],health=[])
        floor = {(x,y): z for x,y,z in nav}
        for index,frame in enumerate(frames[1:]):
            def native_tick(offset):
                return ((200*index+offset)*64+500)//1000
            groups = frame.get("shot_hitgroups", [None] * len(frame["shots"]))
            rows = list(zip(frame["shots"],frame["shot_offsets_ms"],groups,strict=True))
            ammo = [kit[2] for kit in frame["kit"]]
            fire = []
            for shot_idx in reversed(range(len(rows))):
                shot,offset,group=rows[shot_idx]
                uid, victim, _, aim_xy, hit = shot
                if group is not None:
                    if not hit or type(group) is not int or not 1 <= group <= 8:
                        raise ValueError(f"Invalid CS2 hitgroup at frame {frame['t']}, seat {uid}: {group}")
                    clip[index].setdefault("hitgroups",[]).append([native_tick(offset),uid,victim,group])
                ammo[uid] += 1
                # Keep the recorded aim cell even on a miss (it may be a sound in smoke).
                # Use the victim's sampled floor on stacked floors when it matches.
                u = (frame if offset == 200 else frames[index])["units"][victim]
                nx, ny = aim_xy
                if "shot_floor" in frame:
                    z=frame["shot_floor"][shot_idx]
                else:
                    z = nav[u[4]][2] if u[:2] == aim_xy else floor[nx,ny]
                if "shot_points" in frame:
                    px,py,pz = frame["shot_points"][shot_idx]
                    aim = [-2476+4.4*px,3239-4.4*py,4.4*pz]
                else:
                    aim = [-2476+4.4*nx,3239-4.4*ny,4.4*z+1+52]
                # Avoid CS2 auto-reloading when a bot empties its mag in Dust2Sim without ever reloading.
                engine_ammo = ammo[uid]
                if engine_ammo == 1 and not any(
                    later["kit"][uid][2] > 0 for later in frames[index + 2:] if later["units"][uid][2] > 0
                ):
                    engine_ammo = 2
                fire.append([native_tick(offset),uid,engine_ammo,clip[index+1]["guns"][uid],
                             victim,hit,aim])
            clip[index]["fire"] = fire[::-1]
            clip[index]["health"] = [[native_tick(offset),victim,shooter,hp]
                                     for offset,victim,shooter,hp in frame["shot_health"]]
    scope_track(frames,clip,r["header"])
    stage_lateral_misses(clip)
    stage_turns(clip)
    if map_name == "de_inferno" and sampled_walk:
        stage_balcony_runup(clip, frames)
    return clip,cast,names


def verify_round_events(clip, native_log):
    lines = native_log.read_text("utf8").splitlines()
    taps = [tuple(map(int,line.split()[1:])) for line in lines if line.startswith("defuse_tap ")]
    if taps != [tuple(tap) for tap in clip[0].get("defuseTaps",())]:
        raise RuntimeError("SourceTV defuse taps disagree with the referee")
    ending = clip[-1].get("roundEnd")
    bomb = clip[0].get("bomb")
    bomb_report = None
    if bomb:
        entities = [line.split() for line in lines if line.startswith("bomb_entity ")]
        if len(entities)!=1 or entities[0][2]!=f"site={bomb['site']}":
            raise RuntimeError("SourceTV did not create the C4 at the archived site")
        trigger = int(entities[0][3].split("=")[1])
        def event_tick(name, expected, tolerance=0):
            rows = [line.split() for line in lines if line.startswith(name+" ")]
            if expected is None and not rows:
                return None
            if (expected is None or len(rows)!=1 or rows[0][2]!=f"site={trigger}"
                    or abs(int(rows[0][1])-expected)>tolerance):
                raise RuntimeError(f"SourceTV {name} disagrees with the referee: expected tick {expected}, got {rows}")
            return int(rows[0][1])
        end_tick = clip[-1].get("decisionTick", ((len(clip)-1)*64+4)//5)
        bomb_report = dict(site=("A","B")[bomb["site"]], position=bomb["position"],
                           entity_tick=int(entities[0][1]), site_entity=trigger,
                           planted_tick=event_tick("bomb_planted",bomb["tick"] if bomb["announce"] else None),
                           exploded_tick=event_tick("bomb_exploded",bomb["fuse"] if ending=="TargetBombed" else None,13),
                           defused_tick=event_tick("bomb_defused",end_tick if ending=="BombDefused" else None))
    # Ignore warmup events before the first replay tick.
    results = [line.split() for line in lines if line.startswith("round_end ") and int(line.split()[1]) >= 0]
    if not ending:
        if results:
            raise RuntimeError(f"Unexpected round end in a partial replay: {results}")
        return bomb_report
    side = 2 if ending in ("TargetBombed","TerroristsWin") else 3
    last_tick = clip[-1].get("decisionTick", ((len(clip)-1)*64+4)//5)
    limit = 13 if ending=="TargetBombed" and clip[0].get("bomb") else 3
    if len(results)!=1 or results[0][2]!=f"winner={side}" or not last_tick<=int(results[0][1])<=last_tick+limit:
        raise RuntimeError(f"SourceTV did not confirm the recorded {ending} result: {results}")
    return bomb_report


def verify_native_fire(clip, names, native_log, diagnostics):
    expected = Counter((tick, names[uid], weapon) for frame in clip
                       for tick, uid, _, weapon, *_ in frame["fire"])
    observed = Counter()
    for line in native_log.read_text("utf8",errors="replace").splitlines():
        if line.startswith("fire "):
            _, tick, rest = line.split(" ", 2)
            name, weapon = rest.rsplit(" ", 1)
            observed[int(tick), name, weapon] += 1
    if expected != observed:
        shutil.copyfile(native_log, diagnostics)
        missing = list((expected - observed).elements())[:5]
        extra = list((observed - expected).elements())[:5]
        raise RuntimeError(f"SourceTV weapon_fire mismatch: missing {missing}, extra {extra}. See {diagnostics}")


def verify_utility(clip, native_log):
    lines=native_log.read_text("utf8").splitlines()
    cues=clip[0].get("utility", [])
    expected=Counter((q["end"],q["owner"],q["kind"]) for q in cues if q["landed"] and q["end"]>=0)
    expected_flights=Counter((max(0,q["start"]),q["owner"],q["kind"]) for q in cues
                             if not q.get("captureEngineThrow") and max(0,q["start"]) < q["end"])
    landed=Counter()
    hands=Counter()
    releases=Counter()
    flights=Counter()
    burning = {i for i,q in enumerate(cues) if q["kind"]=="fire" and q["landed"]
               and q["until"]>max(0,q["end"])}
    fire_cells = Counter()
    for line in lines:
        fields=line.split()
        if fields[:1]==["utility_land"]:
            landed[int(fields[1]),int(fields[2]),fields[3]]+=1
        elif fields[:1]==["utility_hand"]:
            hands[fields[3]]+=1
        elif fields[:1]==["utility_release"]:
            releases[fields[3]]+=1
        elif fields[:1]==["utility_flight"]:
            flights[int(fields[1]),int(fields[2]),fields[3]]+=1
        elif fields[:1]==["utility_model_lost"]:
            raise RuntimeError(f"Missing {fields[3]} model during flight at tick {fields[1]}, seat {fields[2]}")
        elif fields[:1]==["utility_fire_cells"]:
            _,tick,index,_,count=fields
            index=int(index)
            if int(count)>0 and 0<=index<len(cues) and int(tick)<=cues[index]["until"]:
                fire_cells[index]=max(fire_cells[index],int(count))
    if expected-landed:
        raise RuntimeError(f"Missing map utility effects: {list((expected-landed).elements())}")
    if expected_flights!=flights:
        raise RuntimeError(f"Projectile flight mismatch: missing={expected_flights-flights}, extra={flights-expected_flights}")
    if fire_cells.keys()!=burning:
        raise RuntimeError(f"Native ground fire mismatch: missing={burning-fire_cells.keys()}, extra={fire_cells.keys()-burning}")
    practice = {}
    if any(q.get("captureEngineThrow") for q in cues):
        samples = [[int(t),int(seat),float(x),float(y),float(z)] for _,t,seat,x,y,z in
                   (s.split() for s in lines if s.startswith("practice_xyz "))]
        bursts = [[int(t),float(x),float(y),float(z)] for _,t,_,x,y,z in
                  (s.split() for s in lines if s.startswith("practice_burst "))]
        if len(samples)<16 or len(bursts)!=1:
            raise RuntimeError(f"Unverified practice flight: {len(samples)} samples, {len(bursts)} bursts")
        practice["engine_throw"] = dict(samples=samples, bursts=bursts)
    return dict(**practice,landings=dict(Counter(kind for _,_,kind in expected.elements())),
                flights=dict(Counter(kind for _,_,kind in flights.elements())),
                hands=dict(hands),released_projectiles=dict(releases),inferno_burning_cells=dict(fire_cells),
                nonlethal_hurt_events=sum(s.startswith("hurt ") for s in lines))


def audit_jumps(clip, audit):
    samples = {}
    for line in audit.read_text("utf8").splitlines():
        if line.startswith("jump_sample "):
            _,tick,seat,z,flags,vz=line.split()
            samples[int(tick),int(seat)]=float(z),int(flags),float(vz)
    checks, discrepancies = [], []
    for jump in clip[0].get("jumpCommands",()):
        start,seat,_,_,end,takeoff,landing=jump[:7]
        observed=[]
        # When the next impulse comes immediately, end+3 already samples
        # that jump in flight. Read this pawn's last grounded tick instead.
        contact = min([end+3] + [q[0] for q in clip[0]["jumpCommands"]
                                 if q[1]==seat and start<q[0] and end<=q[0]<end+3])
        for tick in (start,start+24,contact):
            index=round(tick*5/64)
            if tick>math.ceil((len(clip)-1)*64/5) or index>=len(clip) or not clip[index]["p"][seat][5]:
                break
            observed.append(samples.get((tick,seat)))
        # NAV surfaces sit a few units above the standing hull. At its apex
        # a Source jump rises ~56 units. Sample grounded contact after landing.
        ok=all(s is not None for s in observed)
        if ok and observed:
            ok=abs(observed[0][0]-takeoff)<=10
        if ok and len(observed)>=2:
            ok=observed[1][0]-observed[0][0]>35 and not observed[1][1]&1
        if ok and len(observed)==3:
            ok=abs(observed[2][0]-landing)<=10 and (bool(observed[2][1]&1) or abs(observed[2][2])<1)
        row=dict(start_tick=start,end_tick=contact,seat=seat,height_samples=[s[0] if s else None for s in observed])
        checks.append(row)
        if not ok:
            discrepancies.append(row)
    return dict(checks=checks,discrepancies=discrepancies)


def audit_contacts(clip, audit):
    contacts = {}
    for line in audit.read_text("utf8").splitlines():
        if line.startswith("contact "):
            tick, seat, victim = map(int, line.split()[1:])
            contacts.setdefault((tick,seat), set()).add(victim)
    matched, total = Counter(), Counter()
    discrepancies = []
    with audit.open("a",encoding="utf8") as log:
        for frame in clip:
            for tick, seat, _, _, target, hit, *_ in frame["fire"]:
                touched = contacts.get((tick,seat), set())
                total[hit] += 1
                if (target in touched if hit else not touched):
                    matched[hit] += 1
                else:
                    discrepancies.append(dict(tick=tick, shooter=seat, target=target,
                                              expected_hit=bool(hit), touched=sorted(touched)))
                    print(f"contact_mismatch {tick} shooter={seat} target={target} hit={hit} touched={sorted(touched)}",file=log)
        print(f"contact_summary hits={matched[True]}/{total[True]} clean_misses={matched[False]}/{total[False]}",file=log)
    return dict(hits=total[True], confirmed_hits=matched[True], misses=total[False],
                clean_misses=matched[False], discrepancies=discrepancies)


def apply_measured_recoil(clip, native_log):
    # Both takes use native recoil. Measure its angular offset from the command
    # view, retaining the farthest impact of a penetrating shot to limit rounding.
    rays = {}
    for line in native_log.read_text("utf8").splitlines():
        if not line.startswith("impact "):
            continue
        _, tick, seat, x, y, z, _, ex, ey, ez, _, pitch, yaw = line.split()
        dx, dy, dz = float(x)-float(ex), float(y)-float(ey), float(z)-float(ez)
        length = math.hypot(dx,dy,dz)
        key = int(tick), int(seat)
        if length <= max(32., rays.get(key,(0,))[0]):
            continue
        down = float(pitch)+math.degrees(math.atan2(dz,math.hypot(dx,dy)))
        across = (float(yaw)-math.degrees(math.atan2(dy,dx))+180)%360-180
        rays[key] = (length, round(down,4), round(across,4))
    for frame in clip:
        for shot in frame["fire"]:
            measurement = rays.get((shot[0],shot[1]))
            shot.append(list(measurement[1:]) if measurement else [0.,0.])


def verify_hitgroups(clip, native_log, diagnostics, *, preview=False):
    expected = {tuple(hit) for frame in clip for hit in frame.get("hitgroups", ())}
    actual = {tuple(map(int, line.split()[1:])) for line in native_log.read_text("utf8").splitlines()
              if line.startswith("contact_group ")} if expected else set()
    missing = sorted(expected - actual)
    if missing and not preview:
        shutil.copyfile(native_log, diagnostics)
        raise RuntimeError(f"CS2 did not register the recorded hitgroup (tick, shooter, victim, group): "
                           f"{missing[:5]}; see {diagnostics}. Use --preview to keep an audited preview.")
    return dict(expected=len(expected), confirmed=len(expected)-len(missing),
                discrepancies=[dict(tick=t, shooter=s, victim=v, expected=g,
                                    observed=sorted(h[3] for h in actual if h[:3] == (t,s,v)))
                               for t,s,v,g in missing])


def mount_costumes(game, resources):
    """Mount the league-owned files in a private game copy."""
    target = game/"dustcostumes"
    for folder in ("models", "materials"):
        src = resources/folder/"dustleague"
        if not src.is_dir():
            raise ValueError(f"Missing costume resources: {src}")
        shutil.copytree(src,target/folder/"dustleague",dirs_exist_ok=True)
    gi = game/"csgo/gameinfo.gi"
    body = gi.read_text("utf8")
    if not re.search(r"(?m)^\s*Game\s+dustcostumes\s*$",body):
        body,n = re.subn(r"(?m)^([ \t]*Game[ \t]+csgo[ \t]*\r?)$",r"\t\t\tGame dustcostumes\n\1",body,count=1)
        if not n:
            raise ValueError("Missing csgo game search path")
        gi.write_text(body,"utf8")
    return target


def record(args):
    data=load_match(args.replay)
    models=dict(item.split("=",1) for item in args.model)
    if set(models)-set(data["teams"]) or any(not re.fullmatch(r"[\w/-]+\.vmdl",m) or ".." in m for m in models.values()):
        raise ValueError("Use an exact team name and a mounted relative .vmdl resource path")
    if not 1<=args.round<=len(data["rounds"]):
        raise ValueError("Round outside replay")
    frames=recording_frames(data["rounds"][args.round-1]["frames"],args.start,args.seconds)
    clip,cast,names=stage_round(data,args.round,args.start,args.seconds,models,source_frames=frames)
    if args.start==0 and not getattr(args,"grounded",False) and not clip[0].get("hullWalk"):
        clip[0]["archivalAlignment"]=True
    camera_track = getattr(args,"camera_track",None)
    if camera_track:
        keys=json.loads(camera_track.read_bytes())
        times=[key["time"] for key in keys]
        if not times or times[0]!=0 or any(b<=a for a,b in zip(times,times[1:])):
            raise ValueError("Camera keyframes must start at zero and increase in round seconds")
        if any(len(k["pose"])!=5 or not all(math.isfinite(x) for x in (k["time"],*k["pose"])) for k in keys):
            raise ValueError("Expected finite camera time and X Y Z pitch yaw")
        for item,frame in zip(clip,frames):
            time=frame["t"]*.2
            i=bisect.bisect_right(times,time)-1
            here=keys[i]["pose"]
            item["rig"]=here
            if keys[i].get("cut") and time-.2 < times[i] <= time:
                item["rigCut"]=True
            if i+1<len(keys) and not keys[i+1].get("cut"):
                there=keys[i+1]["pose"]
                ratio=(time-times[i])/(times[i+1]-times[i])
                delta=[b-a for a,b in zip(here,there)]
                delta[4]=(delta[4]+180)%360-180
                item["rig"]=[round(a+d*ratio,3) for a,d in zip(here,delta)]
    finishes = [{},{}]
    seat_keys = None
    LAB.mkdir(parents=True,exist_ok=True)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=LAB,prefix="sourcetv-") as tmp:
        stage=Path(tmp).resolve()
        assert stage.parent==LAB.resolve()
        game=stage/"game"
        shutil.copytree(args.server,game,copy_function=staging_copy,
                        ignore=shutil.ignore_patterns("*.dem","*.log","*.dmp","*.mdmp","*.tmp"))
        csgo=game/"csgo"
        costume_dir = mount_costumes(game,args.costumes) if getattr(args,"costumes",None) else None
        map_name = data["rounds"][args.round-1]["header"].get("map","de_dust2")
        server_build = compatible_server(game,map_name)
        css=csgo/"addons/counterstrikesharp"
        plugin=css/"plugins/DustReplay"
        compile_plugin(css,plugin)
        config=css/"configs/core.json"
        defaults = config if config.exists() else config.with_name("core.example.json")
        flags=json.loads(defaults.read_bytes())
        flags.update(AutoUpdateEnabled=False,PluginHotReloadEnabled=False)
        config.write_text(json.dumps(flags),encoding="utf8")
        finish_models = sorted({model for side in finishes for model in side.values()})
        script_template = (HERE/"replay.js").read_text("utf8").replace("/*__MODELS__*/[]",json.dumps(cast)).replace("/*__FINISHES__*/[]",json.dumps(finishes))
        cmd=[str(game/"bin/win64/cs2.exe"),"-dedicated","-insecure","-console","-condebug","-ip","127.0.0.1",
             *(["-maxplayers_override","24"] if (camera_track or "smokes" in clip[0]) else []),
             "-port",str(args.port),"+sv_lan","1","+sv_hibernate_when_empty","0","+sv_hibernate_postgame_delay","0",
             "+tv_port",str(args.port+1),"+tv_enable","1",
             "+tv_transmitall","1","+tv_snapshotrate","64","+map",map_name]
        log=stage/"server.txt"
        native_log=plugin/"capture.log"
        preview = getattr(args, "preview", False)
        hitgroup_report = None
        timed_shots = sum(len(f.get("fire", ())) for f in clip)
        recoil_mode = "native_two_pass" if timed_shots else ("no_shots" if "fire" in clip[0] else "native_legacy_feedback")
        for rehearsal in ([True,False] if timed_shots else [False]):
            payload=json.dumps(clip,separators=(",",":"))
            (plugin/"clip.json").write_text(payload,encoding="utf8")
            (plugin/"film.json").write_text(json.dumps(dict(models=cast,finishModels=finish_models,names=names,
                measureRecoil=rehearsal,auditCamera=not rehearsal and bool(getattr(args,"fire_audit",None)))),encoding="utf8")
            script=script_template.replace("/*__FRAMES__*/[]",payload).encode()
            scripts = csgo/"maps/scripts"
            scripts.mkdir(parents=True, exist_ok=True)
            (scripts/"dust_native.vjs_c").write_bytes(struct.pack("<IHHII4sII",28+len(script),12,4,8,1,b"DATA",8,len(script))+script)
            with log.open("wb") as out:
                run=subprocess.run(cmd,cwd=game/"bin/win64",stdout=out,stderr=subprocess.STDOUT,
                                   creationflags=subprocess.CREATE_NO_WINDOW,timeout=100+len(clip)*.24)
            text=log.read_text("utf8",errors="replace")
            demo=csgo/"dust_native_b.dem"
            if not demo.is_file() and (csgo/"addons/metamod"/demo.name).is_file():
                demo=csgo/"addons/metamod"/demo.name
            if costume_dir is not None and (costume_dir/demo.name).is_file():
                demo=costume_dir/demo.name
            finished=native_log.is_file() and "finished" in native_log.read_text("utf8",errors="replace").splitlines()
            if not finished or "DUST_REPLAY_END" not in text or not demo.is_file():
                debug=LAB/(stage.name+".log")
                debug.write_text(text,encoding="utf8")
                raise RuntimeError(f"SourceTV exit={run.returncode}, plugin finished={finished}, "
                                   f"script ended={'DUST_REPLAY_END' in text}, demo={demo.is_file()}; see {debug}")
            bomb_report = verify_round_events(clip,native_log)
            if "fire" in clip[0]:
                verify_native_fire(clip,names,native_log,LAB/(stage.name+"-fire.log"))
                if not rehearsal:
                    hitgroup_report = verify_hitgroups(clip,native_log,LAB/(stage.name+"-hitgroup.log"),
                                                       preview=preview)
                    if hitgroup_report["discrepancies"]:
                        print(f"PREVIEW: {len(hitgroup_report['discrepancies'])} unconfirmed hitgroups. "
                              "See hitgroups.discrepancies in the recording report.")
            if rehearsal:
                apply_measured_recoil(clip,native_log)
                native_log.unlink()
                demo.unlink()
        scope_report = audit_scopes(clip,native_log)
        if scope_report["mismatches"]:
            print(f"WARNING: {scope_report['mismatches']} AWP scope mismatches. See awp_scope.shots.")
        contact_report = audit_contacts(clip,native_log) if "fire" in clip[0] else None
        utility_report = verify_utility(clip,native_log)
        path_gaps = [dict(zip(("seat","start_tick","end_tick","horizontal_error","below_route"),map(int,fields)))
                     for fields in re.findall(r"DUST_PATH_GAP (\d+) (\d+) (\d+) (\d+) (\d+)",text)]
        for fields in re.findall(r"DUST_RELOCATE (\d+) (\d+) (\d+) (\d+)",text):
            seat,tick,distance,below=map(int,fields)
            path_gaps.append(dict(seat=seat,start_tick=tick,end_tick=tick+1,horizontal_error=distance,below_route=below))
        jump_report = audit_jumps(clip,native_log) if "jumpCommands" in clip[0] else None
        feet = [(int(s),int(t),float(xy),float(z)) for s,t,xy,z in
                re.findall(r"DUST_FOOT_PLANT (\d+) (\d+) ([\d.]+) (-?[\d.]+)",text)]
        stance_audit = dict(repaired=clip[0]["repairedStances"], samples=len(feet),
                            discrepancies=[dict(seat=s,tick=t,xy_error=xy,height_error=z)
                                           for s,t,xy,z in feet if xy>12 or abs(z)>8])
        if getattr(args,"fire_audit",None) and native_log.is_file():
            audit = args.fire_audit
            audit.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(native_log,audit)
        if camera_track and "DUST_CAMERA_READY" not in text:
            raise RuntimeError("The independent broadcast camera did not spawn")
        for seat in range(10):
            guns = {f["guns"][seat] for f in clip if f["p"][seat][5]>0}
            pack = finishes[seat if seat_keys else seat//5]
            for gun in guns & pack.keys():
                model = pack[gun]
                if f"DUST_FINISH {seat} {model}" not in text:
                    debug = LAB/(stage.name+"-finish.log")
                    debug.write_text(text,"utf8")
                    raise RuntimeError(f"{gun} finish not confirmed on seat {seat}; see {debug}")
            name = cast[seat if seat_keys else seat//5]
            if name and f"DUST_CAST {seat} {name}" not in text:
                raise RuntimeError("A requested model was not applied: "+name)
        with demo.open("rb") as f:
            if f.read(8)!=b"PBDEMS2\0":
                raise ValueError("Missing CS2 demo header")
        span = int(re.search(r"^tape_span (\d+)$",native_log.read_text("utf8"),re.M)[1])
        start_frame = frames[0]
        origin = stop_tick(demo) - span - start_frame["t"]*64/5
        first_demo_tick = stop_tick(demo) - span
        cues = clip[0].get("smokes",())
        smoke_timing = verify_smoke_timing(cues,native_log.read_text("utf8").splitlines())
        # Tape span includes the final command tick only in the legacy
        # (no timed fire array) recorder. Native smoke events use FirstTick
        # in both modes. Preserve the established player/camera clock.
        smoke_origin = first_demo_tick + int("fire" not in clip[0])
        smoke_windows = [[smoke_origin+times["actual"], smoke_origin+row[4] if len(row)>4 else first_demo_tick+span+1]
                         for row,times in zip(cues,smoke_timing)]
        with demo.open("rb") as source:
            digest = hashlib.file_digest(source,"sha256").hexdigest()
        with tempfile.NamedTemporaryFile(dir=args.output.parent,delete=False) as dest, demo.open("rb") as src:
            shutil.copyfileobj(src,dest)
        os.replace(dest.name,args.output)
    with tempfile.NamedTemporaryFile(dir=args.output.parent, delete=False) as meta:
        meta.write(json.dumps(dict(demo_sha256=digest, recorder=recorder_fingerprint().hex(), server_build=server_build, map=map_name,
                                   round_origin_tick=origin, first_frame_time=start_frame["t"]*.2, tick_rate=64, recoil_mode=recoil_mode,
                                   requested_start=args.start, smoke_windows=smoke_windows, smoke_timing=smoke_timing,
                                   preview=preview, hitgroups=hitgroup_report,
                                   timed_shots=timed_shots, rules_version=data["rounds"][args.round-1]["header"].get("rules_version"),
                                   camera_turns=turn_report(clip), lateral_awp=clip[0].get("lateralAwp", []),
                                   jump_audit=jump_report, path_gaps=path_gaps, unsafe_corrections=unsafe_corrections(text),
                                   stance_audit=stance_audit, spawn_exits=clip[0]["spawnExits"], b_stack=clip[0]["bStack"],
                                   defuse_taps=len(clip[0].get("defuseTaps",())),
                                   round_end=clip[-1].get("roundEnd"), native_c4=bomb_report,
                                   native_utility=utility_report, awp_scope=scope_report, contacts=contact_report)).encode())
    os.replace(meta.name,args.output.with_suffix(".recording.json"))
    print(f"{args.output.resolve()}  {len(clip)} simulation frames; models {cast}")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("replay",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--round",type=int,default=1)
    parser.add_argument("--start",type=float,default=0)
    parser.add_argument("--seconds",type=float)
    parser.add_argument("--model",action="append",default=[],metavar="TEAM=RESOURCE.vmdl")
    parser.add_argument("--server",type=Path,default=DEFAULT_SERVER)
    parser.add_argument("--port",type=int,default=27481)
    parser.add_argument("--costumes",type=Path,help="Mount a private directory of compiled costume resources.")
    parser.add_argument("--preview",action="store_true",
                        help="Keep a tactical preview with reported hitgroup discrepancies. Other checks still apply.")
    parser.add_argument("--fire-audit",type=Path,help="Save native fire events and per-tick player motion from the recording server.")
    parser.add_argument("--camera-track",type=Path,help="Add a broadcast camera on an independent, non-playing slot.")
    args=parser.parse_args()
    if args.start<0 or args.seconds is not None and args.seconds<=0 or not 1024<=args.port<65535:
        parser.error("Invalid time range or local port")
    record(args)

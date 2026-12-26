"""Plan SourceTV zoom, preserve explicit older decisions and audit native playback."""
import math
from pathlib import Path


def uses_auto_zoom(header):
    """Only infer zoom for revisions without a gameplay zoom action."""
    if header.get("rules_revision") in ("1.1.4-recovery-index", "1.1.7-dev.1"):
        return True
    parts = str(header.get("rules_revision", "")).split(".")
    if len(parts) == 4 and parts[3].startswith("dev") and parts[3][3:].isdecimal():
        parts = parts[:3]
    return (len(parts) == 3 and all(p.isdecimal() for p in parts)
            and tuple(map(int, parts)) >= (1, 1, 3))


def presentation_track(frames, clip, header):
    """Build 64 Hz camera cues. Never change the match, its clock or shot records."""
    first = clip[0]
    first["scopeSource"] = "presentation"
    changes = first["scopeCommands"] = []
    shots = first["scopeShots"] = sorted([s[0], s[1], True] for item in clip
                                         for s in item["fire"] if s[3] == "weapon_awp")
    buy = header.get("timing", {}).get("buy_ticks", 0)
    last = round((len(frames)-1)*64/5)
    # Each snapshot ends a decision. Include the last possible boundary shot.
    final = last + 1
    for seat in range(10):
        if all(f["guns"][seat] != "weapon_awp" for f in clip):
            continue
        enabled = bytearray(final)
        available = bytearray(final)
        turning = bytearray(final)
        ready_since = None
        for k, (before, after) in enumerate(zip(frames, frames[1:])):
            start, stop = round(k*64/5), round((k+1)*64/5)
            a, b = before["units"][seat], after["units"][seat]
            active = (before["t"] >= buy and a[2] > 0 and clip[k+1]["guns"][seat] == "weapon_awp")
            if active:
                available[start:stop] = b"\x01" * (stop-start)
            heading, end, node = after["aim"][seat]
            # A short pause between moves should not blink the scope on screen.
            moved = math.dist(a[:2], b[:2])*4.4 > 12
            swing = abs((end-heading+180)%360-180) > 14
            if moved or swing:
                turning[start:stop] = b"\x01" * (stop-start)
            if (active and node is not None and seat not in after.get("moving_preaim", ())
                    and not moved and not swing and not b[3]):
                if ready_since is None:
                    ready_since = start
                if stop-ready_since >= 32:
                    enabled[ready_since:stop] = b"\x01" * (stop-ready_since)
            else:
                ready_since = None

        # Merge close shots into one sequence, leaving native unzoom and
        # recovery to the game. A moving camera receives a shorter lead-in.
        previous = None
        for t, actor, _ in shots:
            if actor != seat:
                continue
            lead = 10 if any(turning[max(0, t-20):t]) else 20
            start = max(0, t-lead)
            if previous is not None and t-previous <= 128 and sum(turning[previous:t]) <= 25:
                start = previous
            stop = min(t+14, final)
            enabled[start:stop] = b"\x01" * (stop-start)
            available[t] = 1
            previous = t

        # Avoid toggling for one missing aim sample. Equipment changes and
        # grenade animations always split an interval.
        if last:
            available[last] |= available[last-1]
            enabled[last] |= enabled[last-1]
        for cue in first.get("utility", ()):
            if cue["owner"] == seat and cue["start"] >= 0:
                before = max((t+2 for t, i, _ in shots if i == seat and t <= cue["start"]), default=0)
                after = min((t-2 for t, i, _ in shots if i == seat and t > cue["start"]), default=final)
                a, b = max(before, cue["start"]-19), min(after, cue["start"]+15)
                if b > a:
                    available[a:b] = bytes(b-a)
        previous = None
        for t in range(final):
            if not available[t]:
                enabled[t] = 0
                previous = None
            elif enabled[t]:
                if previous is not None and 1 < t-previous <= 20:
                    enabled[previous:t] = b"\x01" * (t-previous)
                previous = t
        for t, state in enumerate(enabled):
            if state != (enabled[t-1] if t else 0):
                # A cut may begin on an already zoomed view or on a shot.
                tick = -16 if t == 0 and first["guns"][seat] == "weapon_awp" else t
                changes.append([tick, seat, bool(state)])
    changes.sort()


def scope_track(frames, clip, header=None):
    """A frame ends an action. Scope changes take effect at the start of that action."""
    if not any("scoped" in f or "shot_scoped" in f for f in frames):
        if header is not None and uses_auto_zoom(header):
            presentation_track(frames, clip, header)
        # Legacy recordings without explicit zoom stay unknown.
        return
    if not all("scoped" in f and "shot_scoped" in f for f in frames):
        raise ValueError("Incomplete recorded scope state")
    commands = clip[0]["scopeCommands"] = []
    shots = clip[0]["scopeShots"] = []
    previous = set()
    for k, frame in enumerate(frames):
        if len(frame["shot_scoped"]) != len(frame["shots"]):
            raise ValueError(f"Missing per-shot scope state at turn {frame['t']}")
        active = set(frame["scoped"])
        if any(type(i) is not int or not 0 <= i < 10 or
               frame["kit"][i][1] != "awp" or not frame["units"][i][2] for i in active):
            raise ValueError(f"Invalid scoped seat at turn {frame['t']}")
        # A cut can start scoped, even with a shot on tick zero. Initialize
        # the view in the existing SourceTV preroll, before the first action.
        tick = ((k-1)*64+2)//5 if k else -16
        if k:
            for shot, enabled in zip(clip[k-1]["fire"], frame["shot_scoped"], strict=True):
                if type(enabled) is not bool or (enabled and shot[3] != "weapon_awp"):
                    raise ValueError(f"Invalid shot scope at turn {frame['t']}")
                if shot[3] == "weapon_awp":
                    shots.append([shot[0], shot[1], enabled])
        # A player can shoot and die in one decision window. Death clears
        # the native view on its own, not at the beginning of that window.
        wanted = active | {i for i in previous if not frame["units"][i][2]}
        for seat in sorted(wanted ^ previous):
            commands.append([tick, seat, seat in wanted])
        previous = active


def stage_lateral_misses(clip):
    """Stage the V3 AWP view on the demo clock, never on the referee clock."""
    first = clip[0]
    if "lateralAwp" in first:
        return first["lateralAwp"]
    scoped = {(t, seat) for t, seat, on in first.get("scopeShots", ()) if on}
    if not scoped:
        return []
    damage = {(t, seat) for f in clip for t, _, seat, *_ in f.get("health", ())}
    plans = {}
    last = {}
    for j, frame in enumerate(clip):
        for t, seat, _, weapon, target, hit, point, *_ in frame.get("fire", ()):
            previous = last.pop(seat, None)
            key = (t, seat)
            if hit or weapon != "weapon_awp" or key not in scoped or key in damage:
                continue
            if target is None or not 0 <= target < len(frame["p"]) or seat // 5 == target // 5:
                continue
            shooter, victim = frame["p"][seat], frame["p"][target]
            dx, dy = victim[0]-shooter[0], victim[1]-shooter[1]
            distance = math.hypot(dx, dy)
            # Preserve suppression toward a distant sound and avoid a zero
            # length aim vector. Close duels still get the short zoom.
            if not victim[5] or distance < 1 or math.dist(victim[:2], point[:2]) > 48:
                continue
            before = clip[max(0, j-1)]["p"][target]
            lateral = (dx*(victim[1]-before[1])-dy*(victim[0]-before[0]))/distance
            repeat = False
            if abs(lateral) > 3:
                sign = -1 if lateral > 0 else 1
                kind, width = "trailing", 22 + t % 3
            else:
                drift = (shooter[4]-math.degrees(math.atan2(dy, dx))+180) % 360-180
                repeat = (previous and previous[0] == target and t-previous[1] <= 100
                          and math.dist(previous[2][:2], point[:2]) < 8)
                sign = previous[3] if repeat else (1 if drift > 0 else -1)
                kind, width = "side", max(19, previous[4]-6) if repeat else 25 + t % 3
            last[seat] = (target, t, point, sign, width)
            # Limit the angle in close duels, but leave room to clear the hull.
            reach = max(20, round(distance * .09))
            planned = width + (4 if kind == "side" and not repeat and
                               first.get("scopeSource") == "presentation" else 0)
            plans[key] = [t, seat, sign*min(planned, reach), kind]

    if first.get("scopeSource") == "presentation":
        _cue_awp_pulls(clip, scoped, plans)
    first["lateralAwp"] = list(plans.values())
    return first["lateralAwp"]


def _cue_awp_pulls(clip, scoped, plans):
    """Delay an inferred zoom entry or cancel a pending native auto-resume."""
    commands = clip[0]["scopeCommands"]
    previous = {}
    for tick, seat in sorted(scoped):
        last = previous.get(seat)
        previous[seat] = tick
        plan = plans.get((tick, seat))
        gap = tick-last if last is not None else None
        # 1450 ms rounds to either 92 or 93 ticks. For a normal hit at
        # this cadence CS2 would re-scope just one tick before firing.
        if not plan and gap not in (92, 93):
            continue
        active = max((c for c in commands if c[1] == seat and c[0] <= tick),
                     key=lambda c: c[0], default=None)
        if active is None or not active[2]:
            continue
        follow = last is not None and active[0] <= last
        repeat = follow and gap <= 100 and (last, seat) in plans
        lead = (9 if repeat else 11) if plan else 26
        start = tick-lead
        if follow:
            # Do not cancel a real weapon change or the interval around utility.
            if start-3 <= last or any(f["guns"][seat] != "weapon_awp"
                                      for f in clip[last*5//64:tick*5//64+1]):
                continue
            # Cancel before automatic recovery even for a delayed second shot.
            cancel = min(last+93, tick)-lead-3
            commands.extend([[cancel, seat, False], [start, seat, True]])
        elif plan:
            # First shot of a hold, including after equipment changes. Move the
            # existing entry, never insert a visible off/on blink or open early.
            if start > active[0] and start >= 0:
                active[0] = start
            lead = max(1, min(lead, tick-active[0]))
        if plan:
            plan.append(lead)
    commands.sort()


def audit_scopes(clip, log: Path):
    """Read the actual pawn state immediately before each native command."""
    first = clip[0]
    known = "scopeCommands" in first
    expected = {(t, i): flag for t, i, flag in first.get("scopeShots", ())}
    views, actual = [], {}
    for line in log.read_text("utf8").splitlines():
        if line.startswith(("awp_view ", "awp_shot ")):
            kind, t, i, flag, level = line.split()
            row = dict(tick=int(t), seat=int(i), scoped=bool(int(flag)), level=int(level))
            if kind == "awp_view":
                views.append(row)
            else:
                actual[int(t), int(i)] = row
    checks = []
    for t, i in sorted(expected.keys() | actual.keys()):
        state = actual.get((t, i), {})
        requested = expected.get((t, i))
        ok = (requested is not None and state.get("scoped") == requested and
              state.get("level") == int(requested)) if known else None
        checks.append(dict(tick=t, seat=i, requested=requested, native=state.get("scoped"),
                           level=state.get("level"), matched=ok))
    return dict(source=first.get("scopeSource", "recorded" if known else "unknown"), changes=first.get("scopeCommands", []),
                views=views, shots=checks, mismatches=sum(s["matched"] is False for s in checks))

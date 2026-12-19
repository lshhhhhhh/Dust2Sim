"""Plan SourceTV zoom, preserve explicit older decisions and audit native playback."""
import math
from pathlib import Path


def uses_auto_zoom(header):
    """Only infer zoom for revisions without a gameplay zoom action."""
    if header.get("rules_revision") in ("1.1.4-recovery-index", "1.1.7-dev.1"):
        return True
    parts = str(header.get("rules_revision", "")).split(".")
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

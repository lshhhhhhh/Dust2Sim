"""Translate referee zoom decisions to SourceTV ticks and audit the native view."""
from pathlib import Path


def scope_track(frames, clip):
    """A frame ends an action. Scope changes take effect at the start of that action."""
    if not any("scoped" in f or "shot_scoped" in f for f in frames):
        # A legacy recording cannot distinguish holding an angle from zooming.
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
    return dict(source="recorded" if known else "unknown", changes=first.get("scopeCommands", []),
                views=views, shots=checks, mismatches=sum(s["matched"] is False for s in checks))

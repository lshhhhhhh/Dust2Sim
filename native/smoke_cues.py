"""Turn referee smoke landings into native cloud cues, including repeated throws on one spot."""

def recording_frames(frames, start, seconds):
    """Include real round history when smoke needs to be prepared before the in-point."""
    end = None if seconds is None else start + seconds
    selected = [i for i, frame in enumerate(frames)
                if start <= frame["t"]*.2 and (end is None or frame["t"]*.2 < end)]
    if not selected:
        raise ValueError("Expected recorded frames in the requested time range")
    first, last = selected[0], selected[-1]
    # The stock throw needs 101 engine ticks of preparation (8 referee steps).
    # Walk back to a clear interval, including any overlapping older clouds.
    # Keeping actual player frames here also preserves any action before the take.
    while first > 0 and any(f.get("smoke") or any(e.get("kind") == "smoke" for e in f.get("area_events", ()))
                             for f in frames[first:min(first+8, last+1)]):
        first -= 1
    return frames[first:last+1]


def smoke_preroll(windows, tick, rate):
    """Seconds to play before a take so the client witnesses every current cloud."""
    starts = [a for a,b in windows if a <= tick < b]
    return (tick-min(starts))/rate + 2 if starts else 0


def native_smoke_cues(frames, nodes):
    first = frames[0]["t"]
    previous_clouds = set()
    cues = []
    clouds = {}

    def cue(tick, position, node):
        x, y = position
        row = [(tick - first) * 64 // 5, round(-2476 + 4.4*x, 2),
               round(3239 - 4.4*y, 2), round(4.4*node[2] + 1, 2)]
        cues.append(row)
        clouds.setdefault((round(x,1),round(y,1)), []).append(row)

    for frame in frames:
        landed = set()
        active = set()
        for event in frame.get("area_events", ()):
            if event.get("kind") == "smoke":
                node = nodes[event["node"]]
                pos = event.get("pos") or node[:2]
                cue(frame["t"], pos, node)
                landed.add(tuple(round(v, 1) for v in pos))
        for pos in frame.get("smoke", ()):
            key = tuple(round(v, 1) for v in pos)
            if key not in previous_clouds and key not in landed and key not in active:
                # Legacy recordings and a clip starting inside an existing cloud.
                node = min(nodes, key=lambda n: (n[0]-pos[0])**2 + (n[1]-pos[1])**2)
                cue(frame["t"], pos, node)
            active.add(key)
        for key in previous_clouds - active:
            for row in clouds.pop(key, []):
                row.append(round((frame["t"]-first)*64/5))
        previous_clouds = active
    return cues


def verify_smoke_timing(cues, lines):
    """Match detonation events by position, including simultaneous and repeated throws.

    All ticks here are relative to the recorder's FirstTick. A stock projectile
    can move one or two engine ticks either way. A delayed helper or missing
    cloud is a failed recording, not an acceptable change to the timetable.
    """
    from collections import Counter
    import math
    import re

    observed = []
    for line in lines:
        if line.startswith("smoke_helper_missing"):
            raise RuntimeError(line)
        if line.startswith("smoke_detonate "):
            m = re.fullmatch(r"smoke_detonate tick=(-?\d+) pos=\(([^)]+)\)", line)
            if not m:
                raise RuntimeError(f"Malformed smoke event: {line}")
            observed.append((int(m[1]), tuple(map(float,m[2].split(",")))))
    counts = Counter(cue[0] for cue in cues)
    report = []
    for planned, x, y, z, *_ in cues:
        expected = (x,y,z+6)
        # The source log is rounded to one decimal place per coordinate.
        matches = [(abs(t-planned), index) for index,(t,p) in enumerate(observed)
                   if math.dist(p,expected) <= .15]
        if not matches:
            raise RuntimeError(f"Missing native smoke at tick {planned}, position {expected}")
        delta,index = min(matches)
        actual,_ = observed.pop(index)
        # In the ten-way stress test all ten projectiles snapped together,
        # but the server emitted their events over 5 ticks. Keep every actual
        # time. A serial-helper slip (up to 28 ticks) is still a hard error.
        if delta > max(2, (counts[planned]+1)//2 + 1):
            raise RuntimeError(f"Late or early native smoke at {expected}: expected {planned}, got {actual}")
        report.append(dict(planned=planned, actual=actual, offset=actual-planned))
    if observed:
        raise RuntimeError(f"Unexpected native smoke: {observed[0]}")
    return report

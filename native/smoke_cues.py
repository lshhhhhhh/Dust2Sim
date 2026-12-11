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

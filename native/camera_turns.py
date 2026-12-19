"""Presentation-only timing for small turns in a staged 64 Hz SourceTV tape."""

# Median of 64 horizontal camera moves in the 8–12 degree development sample.
# The 17 knots and seven-tick duration are the values used in the reviewed take.
PROFILE = {
    "name": "pro_turn_v1",
    "duration": 109.375,
    "curve": [0, .040660, .082979, .133930, .199059, .264480, .336826, .430085,
              .518786, .596400, .678821, .767802, .841513, .901195, .950291, .975132, 1],
}
GUARD_TICKS = 5


def stage_turns(clip):
    """Mark complete player intervals. Leave source bearings and event tracks intact."""
    if not clip or "camera" not in clip[0] or "fire" not in clip[0]:
        return

    # Match sightline's floor((tick + .5) * 5 / 64), including both sides of
    # frame boundaries. A single protected tick excludes the entire 200 ms turn.
    protected = set()
    for item in clip:
        for tick, seat, *_ in item["fire"]:
            for t in range(tick - GUARD_TICKS, tick + GUARD_TICKS + 1):
                protected.add(((2*t + 1)*5 // 128, seat))

    clip[0]["turnProfile"] = PROFILE
    for index, (item, following) in enumerate(zip(clip, clip[1:])):
        for seat, key in enumerate(item["camera"]):
            _, delta, duration, pitch, end_pitch, *focus = key
            size = abs(delta)
            if (focus or not 8 <= size < 12 or abs(end_pitch - pitch) > size / 2
                    or not 0 < duration <= PROFILE["duration"]
                    or not item["p"][seat][5] or not following["p"][seat][5]
                    or (index, seat) in protected):
                continue
            item.setdefault("proTurns", []).append(seat)


def turn_report(clip):
    profile = clip[0].get("turnProfile")
    if not profile:
        return {"profile": "legacy", "applied": 0}
    counts = [0] * 10
    for item in clip:
        for seat in item.get("proTurns", ()):
            counts[seat] += 1
    return {"profile": profile["name"], "duration_ms": profile["duration"],
            "guard_ticks": GUARD_TICKS, "applied": sum(counts), "by_seat": counts}

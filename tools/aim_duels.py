"""Fixed rifle duels. Run one map per process with a built referee on PYTHONPATH."""
import argparse
import csv
import math
import os
import random
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("level", choices=("dust2", "inferno"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--count", type=int, default=10000)
    parser.add_argument("--fixed-ten", action="store_true",
                        help="Keep the target standing and count hits at each of ten shot indices.")
    args = parser.parse_args()
    os.environ["CS2SIM_MAP"] = os.environ["DUST2SIM_MAP"] = args.level
    import aim_ray
    import cs2_map as nav
    import league
    import pro_aim
    import runner
    import target_clock
    print(args.level, aim_ray.__file__, flush=True)

    def world(x, y, z):
        ox, oy = nav.PACK.origin
        return (x-ox)/nav.SCALE, (oy-y)/nav.SCALE, z/nav.SCALE

    # The open lanes were selected by distance and seven clear damage samples.
    if args.level == "dust2":
        lanes = [("open350", 3408, 792), ("open800", 9437, 4672), ("open1500", 8274, 6596),
                 ("lower", 1076, 786)]
    else:
        lanes = [("open350", 7163, 4300), ("open800", 3756, 7519), ("open1500", 2505, 2685),
                 ("coffins", 1856, 4947), ("pit", 6795, 4334), ("box", 3765, 3865)]

    with args.output.open("w", newline="", encoding="utf8") as out:
        write = csv.writer(out).writerow
        if args.fixed_ten:
            write(("map", "lane", "gun", "bullet", "exposure_points", "distance",
                   "shots", "hits", "head_hits"))
        else:
            write(("map", "lane", "gun", "trial", "exposure_points", "distance", "shots", "hits",
                   "head_hits", "first_group", "kill_group", "delay_ms", "elapsed_ms", "high50",
                   "low50", "wide50"))
        for lane, source, target in lanes:
            for side in (0, 1):
                g = runner.SeatGame(10, 47)
                for _ in range(league.BUY_TICKS):
                    g.step({})
                u, v = g.units[4], g.units[7]
                for p in g.units:
                    p["hp"] = 0
                for p, node in ((u, source), (v, target)):
                    p.update(pos=node, hp=100, speed=0., speed_ups=0., steadiness=100)
                    g.coordinate(p)
                if lane == "lower":
                    g.coords[7] = (306.94865375690705, 473.58440657747934, -8.860798197983348)
                if lane == "box":
                    g.coords[4] = world(1959.2059, -1.9310256, 174.03125)
                    g.coords[7] = world(2013.9963, 502.98587, 160.03125)
                for p, q in ((u, v), (v, u)):
                    p["yaw"] = g.point_heading(p, g.coordinate(q))
                g.prepare_actions({}, [])
                u.update(gun="rifle", primary_side=side)
                v.update(gun="pistol", secondary_side=1)
                assert g.sees_player(u, v) and g.uses_visual_ray(u, v, None)
                exposure = len(g.player_points(u, v))
                distance = math.dist(g.coordinate(u)[:2], g.coordinate(v)[:2])*nav.SCALE
                delay = target_clock.delay(pro_aim.TIMING, 0., distance, "rifle")
                name = g.model_name(u)
                cycle = league.WEAPONS["rifle"].cycle_ms[side]
                magazine = league.magazine("rifle", side)
                by_index = [[0, 0] for _ in range(10)] if args.fixed_ten else None
                for trial in range(args.count):
                    # Reset each duel independently so an early kill cannot
                    # shift every subsequent random draw between builds.
                    start = 20000 + trial*10000
                    g._aim_stream[4] = random.Random(f"{args.level}:{lane}:{side}:{trial}")
                    g.aim_clock.focus[4] = target_clock.Focus(
                        7, start, 0., distance, start+delay, start, "fresh", gun="rifle")
                    u["ammo"]["rifle"] = magazine
                    v.update(hp=100, armor=100, helmet=True)
                    hits = heads = kill = high = low = wide = 0
                    for j in range(len(by_index) if args.fixed_ten else magazine):
                        g.shot_clock = start + delay + j*cycle
                        g.turn = g.shot_clock // league.TICK_MS
                        damage = {}
                        if not g.fire_bullet(u, v, damage):
                            raise RuntimeError("fixture could not fire")
                        group = g.shot_hitgroups[-1] or 0
                        if args.fixed_ten:
                            # Keep aim and weapon history intact. The target takes no
                            # damage so even a first-shot headshot leaves a full burst.
                            by_index[j][0] += bool(group)
                            by_index[j][1] += group == 1
                            v["armor"] = 100
                            continue
                        if not j:
                            first = group
                        else:
                            x, z = g._aim_last[4][3:5]
                            high += z > 50
                            low += z < -50
                            wide += abs(x) > 50
                        hits += bool(group)
                        heads += group == 1
                        v["hp"] -= damage.get(7, 0)
                        if v["hp"] <= 0:
                            kill = group
                            break
                    if not args.fixed_ten:
                        write((args.level, lane, name, trial, exposure, round(distance, 2), j+1, hits,
                               heads, first, kill, delay, j*cycle, high, low, wide))
                    if trial % 100 == 0:
                        for attr in ("shots","shot_hitgroups","shot_points","shot_floor","smoke_axes"):
                            getattr(g, attr).clear()
                if args.fixed_ten:
                    for bullet, (hits, heads) in enumerate(by_index, 1):
                        write((args.level, lane, name, bullet, exposure, round(distance, 2),
                               args.count, hits, heads))
                print(lane, name, exposure, round(distance), args.count, flush=True)


if __name__ == "__main__":
    main()

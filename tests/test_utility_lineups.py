"""Public seat query, two-stage validation, actual effects and replay timing."""
import json
import unittest

from league import (FLASH_TICKS, SMOKE_TRAVEL_TICKS, THROW_WINDUP, area_path,
                    flash_path, TRAVEL_TICKS)
from map_dust2 import SPAWNS, SITES, WALK_GOAL, XYZ
from native.utility_tape import utility_track
from seats import SeatGame
from team_buy import BUY_TICKS
from utility_lineups import LINEUPS, find_lineup, lineups_from


def place(game, seat, node):
    unit = game.units[seat]
    unit["pos"] = node
    game.coordinate(unit)
    return unit


def prepare(game, action, move=None):
    frames = [game.frame(), game.step({0: game.decode(0, json.dumps(dict(action=action)))})]
    orders = {} if move is None else {0: dict(action=["move", move])}
    frames.extend(game.step(orders) for _ in range(THROW_WINDUP-1))
    return frames


class LineupTests(unittest.TestCase):
    def setUp(self):
        self.game = SeatGame(10, 31)
        self.table = json.loads(self.game.encode(0))["board"]["utility"]["lineups"]
        self.game.turn = BUY_TICKS

    def test_script_can_find_car_fire_by_name_on_both_sides(self):
        row = self.table["A_CAR_FIRE"]
        self.assertEqual((row["kind"], row["target"], row["travel_ticks"]), ("fire", 4854, 10))
        for seat in (0, 6):
            for node in (485, 6578, 2954, 7317, 7350, 3899, 8184):
                place(self.game, seat, node)
                obs = json.loads(self.game.encode(seat))
                self.assertNotIn("board", obs)
                self.assertIn("A_CAR_FIRE", obs["me"]["lineups"])
                self.assertIn(obs["me"]["node"], row["sources"])
        self.assertFalse(any(lineups_from(n) for side in SPAWNS for n in side))
        self.assertNotIn("A_CAR_FIRE", lineups_from(5885))  # outside the doors
        self.assertNotIn("A_CAR_FIRE", lineups_from(7615))  # short

    def test_table_is_executable_and_preserves_requested_targets(self):
        self.assertEqual(set(self.table), set(LINEUPS))
        for name, row in LINEUPS.items():
            with self.subTest(name=name):
                self.assertIn(row.target, row.targets)
                self.assertTrue(row.sources.isdisjoint(row.targets))
                self.assertEqual(self.table[name]["sources"], sorted(row.sources))
                self.assertEqual(self.table[name]["targets"], sorted(row.targets))
                for node in row.sources:
                    self.assertEqual(WALK_GOAL[node], node)
                    self.assertEqual(find_lineup(row.kind, node, row.target), name)
                start = min(row.sources)
                for goal in row.targets:
                    self.assertEqual(find_lineup(row.kind, start, goal), name)
                game = SeatGame(10, 31)
                game.turn = BUY_TICKS
                place(game, 0, start)[row.kind] = 1
                frames = prepare(game, [row.kind, row.target])
                release, = frames[-1]["throw_events"]
                self.assertEqual(release["lineup"], name)
                self.assertEqual(release["travel_ticks"], row.travel_ticks)
                self.assertFalse(game.units[0][row.kind])
                frames.extend(game.step({}) for _ in range(row.travel_ticks))
                event, = frames[-1]["area_events"] + frames[-1]["bursts"]
                self.assertEqual((event["lineup"], event["node"]), (name, row.target))
                self.assertEqual(frames[-1]["t"]-release["at"], event["travel_ticks"])
                job, = utility_track(dict(header=game.header(), frames=frames), frames, XYZ)
                self.assertTrue(job["landed"])
                self.assertEqual(job["end"], round((THROW_WINDUP+row.travel_ticks)*64/5))

    def test_running_throw_from_r05_approach_hits_car_without_showing(self):
        g = self.game
        u = place(g, 0, 6578)
        u["fire"] = True
        guard = place(g, 6, 4854)
        row = self.table["A_CAR_FIRE"]
        for i in range(THROW_WINDUP):
            action = [row["kind"], row["target"]] if not i else ["move", 7350]
            frame = g.step({0: dict(action=action)})
            self.assertFalse(g.player_points(guard, u, ignore_smoke=True))
        self.assertGreater(u["speed_ups"], 0)
        self.assertEqual(frame["throw_events"][0]["phase"], "release")
        for _ in range(row["travel_ticks"]-1):
            g.step({})
        self.assertEqual(guard["hp"], 100)
        g.step({})
        self.assertIn(4854, g.fires)
        self.assertEqual(guard["hp"], 93)

    def test_smoke_still_extinguishes_a_standard_fire(self):
        g = self.game
        place(g, 0, 485)["fire"] = True
        g.smoke[4854] = g.turn+80
        prepare(g, ["fire", 4826])
        for _ in range(10):
            frame = g.step({})
        self.assertFalse(g.fires)
        self.assertEqual(frame["area_events"][0]["node"], 4826)
        self.assertEqual(frame["area_events"][1]["kind"], "extinguish")

    def test_recheck_after_leaving_region_and_retain_item_on_failure(self):
        u = place(self.game, 0, 251)
        u["fire"] = True
        frames = prepare(self.game, ["fire", 4854], move=5885)
        self.assertEqual(frames[1]["throw_events"][0]["phase"], "prepare")
        self.assertEqual(frames[-1]["throw_events"][0]["phase"], "cancel")
        self.assertTrue(u["fire"])
        self.assertFalse(self.game.airborne)

    def test_recheck_uses_release_clock_when_ordinary_throw_is_possible(self):
        g = self.game
        place(g, 0, 267)["smoke"] = True
        self.assertEqual(find_lineup("smoke", 267, 4854), "A_CAR_SMOKE")
        frames = prepare(g, ["smoke", 4854], move=6578)
        self.assertNotIn("lineup", frames[-1]["throw_events"][0])
        self.assertEqual(g.airborne[0]["lands"]-g.turn, SMOKE_TRAVEL_TICKS)

    def test_ordinary_throws_and_legacy_helpers(self):
        self.assertEqual(area_path(485, 9791, kind="fire")[-1], XYZ[9791][:2])
        self.assertFalse(area_path(485, 4854, kind="he"))
        self.assertFalse(area_path(5885, 4854, kind="fire"))
        self.assertFalse(area_path(485, SITES["A"], kind="fire"))
        self.assertFalse(flash_path(485, 4854))
        self.assertEqual(len(area_path(485, 4854, TRAVEL_TICKS["fire"])), 11)
        self.assertEqual(len(area_path(485, 9031, SMOKE_TRAVEL_TICKS)), 26)
        self.assertEqual(len(flash_path(8489, 5202)), FLASH_TICKS+1)
        self.assertEqual(len(area_path(7350, 7350, kind="smoke")), SMOKE_TRAVEL_TICKS+1)
        self.assertFalse(self.game.valid_action("fire", ["A_CAR_FIRE"]))

    def test_partial_native_tape_preserves_full_flight_time(self):
        g = self.game
        place(g, 0, 7065)["smoke"] = True
        frames = prepare(g, ["smoke", 9984])
        frames.extend(g.step({}) for _ in range(12))
        job, = utility_track(dict(header=g.header(), frames=frames), frames, XYZ)
        self.assertFalse(job["landed"])
        self.assertEqual(job["end"], round((THROW_WINDUP+42)*64/5))
        self.assertLess(job["path"][-1][0], job["end"])


if __name__ == "__main__":
    unittest.main()

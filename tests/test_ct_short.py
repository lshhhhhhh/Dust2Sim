"""CT spawn to A Short on Dust II, including old navigation and native playback."""
import hashlib
import json
from pathlib import Path
import sys
import unittest

from locomotion import Rail, clear_jump
from map_dust2 import ENTRANCES, NAV, SITES, SPAWNS, XYZ, directions
from seats import SeatGame
from team_buy import BUY_TICKS
import window_route as route

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "native"))
from record_demo import stage_round


def start_round():
    game = SeatGame(10, 423)
    for _ in range(BUY_TICKS):
        game.step({})
    return game


class CTShortTests(unittest.TestCase):
    def test_legacy_graph_unchanged(self):
        raw = (ROOT / "dust2/navigation.json").read_bytes()
        prior = route.graph(raw, include_ct_short=False)
        sha = hashlib.sha256(json.dumps(prior, separators=(",", ":")).encode())
        self.assertEqual(sha.hexdigest(), "58ac77c2b848d32911badc36c4fb59f6a7c5b82ff9f2d722f06a8f20efd1c2d9")
        self.assertEqual(prior["nodes"], NAV["nodes"])
        self.assertEqual(prior["walk_goal"], NAV["walk_goal"])
        for a, b in (*route.CT_LINKS, (4321, 8880), (8880, 4321)):
            self.assertNotIn(b, prior["links"][a])
            self.assertEqual(NAV["links"][a].count(b), 1)

    def test_single_runner_from_each_spawn_and_native_jump_plan(self):
        platform = 1587
        for seat, node in enumerate(SPAWNS[1], start=5):
            with self.subTest(seat=seat):
                game = start_round()
                self.assertEqual(game.units[seat]["pos"], node)
                frames = [game.frame()]
                for _ in range(40):  # The detour used to take 66+ decisions.
                    frames.append(game.step({seat: {"action": ["move", platform]}}))
                    if game.coords[seat] == tuple(XYZ[platform]):
                        break
                self.assertEqual(game.coords[seat], tuple(XYZ[platform]))
                self.assertEqual(game.header()["navigation"], "dust2/" + route.GRAPH_FILE)
                row = dict(header=game.header(), frames=frames, round_score=[0, 0], reason="probe")
                clip, _, _ = stage_round(dict(teams=["A", "B"], rounds=[row]), 1, 0, None, {},
                                         source_frames=frames)
                jumps = clip[0]["jumpCommands"]
                self.assertEqual([j[1] for j in jumps], [seat] * 4)
                self.assertEqual([j[-1] == "duck" for j in jumps], [True, True, False, True])
                for job, node in zip(jumps, route.CT_SHORT[1:]):
                    for actual, expected in zip((job[2], job[3], job[6]), route.FEET[node]):
                        self.assertAlmostEqual(actual, expected, delta=.01)
                for before, after in zip(jumps, jumps[1:]):
                    self.assertGreaterEqual(after[0] - before[4], 9)

    def test_ramp_and_short_remain_distinct_choices(self):
        def path(start, goal):
            forward = directions(goal)
            nodes = [start]
            while nodes[-1] != goal:
                node = forward[nodes[-1]]
                self.assertNotIn(node, nodes)
                nodes.append(node)
            return nodes
        for start in SPAWNS[1]:
            direct = path(start, SITES["A"])
            self.assertNotIn(route.CT_SHORT[-1], direct)
            self.assertGreater(max(XYZ[n][0] for n in direct), 870)  # A ramp
            for goal in (1587, ENTRANCES["short"]):
                trail = path(start, goal)
                self.assertEqual(tuple(n for n in trail if n in route.CT_SHORT), route.CT_SHORT)
        # Once committed, finish the climb rather than backtracking.
        for start in route.CT_SHORT[1:-1]:
            self.assertIn(route.CT_SHORT[-1], path(start, SITES["A"]))

    def test_team_reaches_ledge_without_stalling_on_ramp(self):
        # The three-runner case used to wedge the rear pair on the ramp.
        for count, action in ((3, "move"), (5, "move"), (5, "walk")):
            with self.subTest(count=count, action=action):
                game = start_round()
                orders = {i: {"action": [action, ENTRANCES["short"]]} for i in range(5, 5 + count)}
                crossed = set()
                for _ in range(85):
                    frame = game.step(orders)
                    crossed.update(i for i in orders if frame["units"][i][4] == route.CT_SHORT[-1])
                    if len(crossed) == count:
                        break
                self.assertEqual(crossed, set(orders))

    def test_cannot_launch_through_an_occupied_landing(self):
        for a, b in route.CT_LINKS:
            with self.subTest(edge=(a, b)):
                states = {5: Rail(a, a, 0., 0.), 6: Rail(b, b, 0., 0.)}
                self.assertFalse(clear_jump((a, b), 5, states, [5, 6]))
                self.assertTrue(clear_jump((a, b), 5, states, [5]))


if __name__ == "__main__":
    unittest.main()

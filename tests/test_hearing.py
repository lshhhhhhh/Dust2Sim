"""The audio channel reports actual shots, never private shot targets."""
import json
import math
import unittest
from unittest.mock import patch

from cs2_map import SCALE, SITES, XYZ
from league import bearing, gunshot_cue
from loadout import WEAPONS
from seats import SeatGame
from team_buy import BUY_TICKS


def place(game, seat, node):
    unit = game.units[seat]
    unit["pos"] = node
    game.coordinate(unit)
    return unit


class HearingTests(unittest.TestCase):
    def setUp(self):
        g = self.game = SeatGame(10, 47)
        for _ in range(BUY_TICKS):
            g.step({})
        self.s = place(g, 0, 3977)
        self.t = place(g, 5, 9479)
        self.s.update(gun="rifle", yaw=bearing(3977, 9479))
        self.s["ammo"]["rifle"] = 30
        self.t["yaw"] = self.s["yaw"]  # Attacker behind the CT.

    def test_cs2_event_ranges_and_three_dimensional_distance(self):
        g = self.game
        board = g.header()
        h = board["hearing"]
        self.assertEqual(h["sound_build"], 2000955)
        self.assertAlmostEqual(board["movement"]["step_radius"] * SCALE, 1100)
        self.assertAlmostEqual(h["defuse_radius"] * SCALE, 2000)
        self.assertEqual(h["gunshot_sectors"], 16)
        names = {name for gun in WEAPONS.values() for name in gun.names}
        self.assertEqual(names, set(h["gunshot_radius"]))
        for name in names:
            with self.subTest(name=name):
                dist = 1400 if name == "USP-S" else 9000
                self.assertAlmostEqual(h["gunshot_radius"][name] * SCALE, dist)
                at = lambda d: gunshot_cue(name, (d/SCALE, 0, 0), (0, 0, 0))
                self.assertEqual(at(799)["range"], "near")
                self.assertEqual(at(801)["range"], "mid")
                self.assertIsNotNone(at(dist-1))
                self.assertIsNone(at(dist))
                if name != "USP-S":
                    end = 2800 if name == "AWP" else 2500
                    self.assertEqual(at(end-1)["range"], "mid")
                    self.assertEqual(at(end+1)["range"], "far")
        self.assertIsNone(gunshot_cue("USP-S", (300, 0, 150), (0, 0, 0)))
        self.assertIsNone(gunshot_cue("AWP", (0, 0, 5), (0, 0, 0))["yaw"])

    def test_back_turned_misses_are_audible_once_but_cannot_be_targeted(self):
        g = self.game
        fire = {0: dict(action=["shoot", 5])}
        self.assertFalse(g.step(fire)["shots"])  # Acquiring the target.
        self.assertEqual(g.observe(5)["gunshots"], [])
        with patch.object(g.rng, "random", return_value=1.):
            frame = g.step(fire)
        self.assertGreater(len(frame["shots"]), 1)
        self.assertFalse(any(s[-1] for s in frame["shots"]))
        self.assertEqual(self.t["hp"], 100)
        self.assertEqual(g.observe(0)["gunshots"], [])
        self.assertEqual(g.observe(1)["gunshots"], [])
        expected = [dict(weapon="AK-47", yaw=158, range="near")]
        state = g.rng.getstate()
        obs = json.loads(g.encode(5))
        self.assertEqual(obs["gunshots"], expected)
        self.assertFalse(obs["footsteps"])
        self.assertFalse(any(c["id"] == 0 for c in obs["contacts"]))
        self.assertFalse(g.can_target(self.t, self.s))
        self.assertEqual(g.state(1)["allies"][0]["gunshots"], expected)
        self.assertEqual(g.rng.getstate(), state)
        self.assertFalse(g.step({5: dict(action=["shoot", 0])})["shots"])
        self.assertEqual(g.observe(5)["gunshots"], [])

    def test_sound_is_local_to_the_listener_and_frozen_at_emission(self):
        g = self.game
        a = place(g, 6, 357)  # Through a wall, ~1061 units.
        b = place(g, 7, 63)   # Through a wall, ~1596 units.
        self.s.update(gun="pistol", secondary_side=1)
        self.assertFalse(g.sees_player(a, self.s))
        g.record_gunshot(self.s)
        cue = g.observe(6)["gunshots"]
        self.assertEqual(len(cue), 1)
        self.assertEqual(cue[0]["weapon"], "USP-S")
        self.assertEqual(cue[0]["range"], "mid")
        self.assertEqual(g.observe(7)["gunshots"], [])
        self.assertFalse(g.can_target(a, self.s))
        place(g, 0, 63)
        self.s["hp"] = 0
        self.s["secondary_side"] = 0
        g.observe(6)["gunshots"][0]["yaw"] = -1
        self.assertEqual(g.observe(6)["gunshots"], cue)
        self.assertEqual(g.observe(7)["gunshots"], [])
        a["hp"] = 0
        self.assertEqual(g.observe(6)["gunshots"], [])
        self.assertTrue(b["hp"])

    def test_two_actual_guns_with_same_direction_do_not_collapse(self):
        g = self.game
        ally = place(g, 1, self.s["pos"])
        ally.update(gun="rifle", primary_side=1)  # Recovered CT gun.
        place(g, 6, 334)
        for u in (self.s, ally, self.s):
            g.record_gunshot(u)
        cues = g.observe(6)["gunshots"]
        self.assertEqual({e["weapon"] for e in cues}, {"AK-47", "M4A4"})
        self.assertEqual(len(cues), 2)
        self.assertEqual(cues[0]["yaw"], cues[1]["yaw"])
        self.assertTrue(all(e["range"] == "far" for e in cues))

    def test_steps_and_defuse_use_independent_limits(self):
        g = self.game
        g.footstep_nodes[0] = self.s["pos"]
        self.assertTrue(g.heard_steps(place(g, 6, 357), set()))
        self.assertFalse(g.heard_steps(place(g, 6, 294), set()))
        g.plant(g.units[g.c4_carrier], "B")
        site = SITES["B"]
        place(g, 5, site)
        for seat, node in ((1, 397), (2, 255)):
            place(g, seat, node)
            self.assertEqual(math.dist(XYZ[site], XYZ[node])*SCALE < 2000, seat == 1)
        g.step({5: dict(action=["use"])})
        self.assertTrue(g.observe(1)["defuse_sounds"])
        self.assertFalse(g.observe(2)["defuse_sounds"])
        self.assertFalse(g.observe(1)["gunshots"])
        self.assertFalse(g.can_target(g.units[1], self.t))  # Wall still blocks the shot.


if __name__ == "__main__":
    unittest.main()

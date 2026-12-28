"""Public kill events and team radar at the seat wire boundary."""
import json
import unittest
from unittest.mock import patch

from league import bearing
from loadout import new_half
from locomotion import Rail
from map_dust2 import SITES, XYZ
from seats import SeatGame
from team_buy import BUY_TICKS


def place(g, seat, node):
    g.units[seat]["pos"] = node
    g.rails[seat] = Rail(node, node, 0., 0.)
    g.coords[seat] = XYZ[node]


class PublicInformation(unittest.TestCase):
    def setUp(self):
        self.g = SeatGame(10, 47, [new_half(800), new_half(800)])
        for _ in range(BUY_TICKS):
            self.g.step({})

    def test_team_radar_is_live_without_sight(self):
        g = self.g
        self.assertTrue(g.header()["teammate_yaw"])
        g.units[0]["blind_until"] = g.turn + 5
        for i in (0, 5):
            g.units[i + 1]["yaw"] = 182.75
            g.units[i + 2]["hp"] = 0
            for hp in (100, 0):
                g.units[i]["hp"] = hp
                obs = json.loads(g.encode(i))
                self.assertEqual([p["id"] for p in obs["teammates"]], [i+1, i+3, i+4])
                self.assertEqual(obs["teammates"][0], dict(id=i+1, yaw=182.75, hp=100,
                                 node=g.units[i+1]["pos"], pos=list(g.coordinate(g.units[i+1])[:2])))
                self.assertTrue(all("yaw" not in c for c in obs["contacts"]))
            g.units[i + 1]["yaw"] = 15
            self.assertEqual(g.observe(i)["teammates"][0]["yaw"], 15)

    def test_headshot_goes_to_all_seats_once(self):
        g = self.g
        self.assertTrue(g.header()["killfeed"])
        self.assertEqual(g.observe(0)["killfeed"], [])
        place(g, 0, 1053)
        place(g, 5, 708)
        g.units[0]["hp"] = 1
        g.units[5].update(yaw=bearing(708, 1053), secondary_side=0)
        g.units[8]["hp"] = 0
        targets = [c for c in json.loads(g.encode(5))["contacts"] if c["id"] == 0]
        self.assertTrue(targets)
        self.assertNotIn("hp", targets[0])
        from cs2_map import SCALE
        target = g.coordinate(g.units[0])
        head = (*target[:2], target[2]+64/SCALE)
        with patch("aim_ray.fire", return_value=head):
            for _ in range(24):
                frame = g.step({5: {"action": ["shoot", 0]}})
                if not g.units[0]["hp"]:
                    break
        expected = [dict(killer=5, victim=0, weapon="pistol", name="Glock-18",
                         headshot=True, teamkill=False)]
        self.assertEqual(frame["killfeed"], expected)
        g.observe(0)["killfeed"][0]["killer"] = 99
        for i in range(10):
            obs = json.loads(g.encode(i))
            self.assertEqual(obs["killfeed"], expected)
            self.assertEqual(obs["radio"], [])
            self.assertEqual(obs["me"]["distracted_until"], 0)
        g.step({})
        self.assertEqual(g.observe(8)["killfeed"], [])
        self.assertEqual(frame["killfeed"], expected)

    def test_credit_follows_referee_and_no_nonlethal_events(self):
        g = self.g
        g.apply_combat_damage(g.units[7], {(0, "fire"): 1})
        self.assertEqual(g.observe(3)["killfeed"], [])
        g.apply_combat_damage(g.units[7], {(1, "he"): 60, (0, "fire"): 60})
        g.apply_combat_damage(g.units[4], {(2, "he"): 110})
        g.apply_combat_damage(g.units[2], {(2, "he"): 110})
        events = g.observe(9)["killfeed"]
        self.assertEqual([(e["killer"], e["victim"], e["weapon"], e["teamkill"]) for e in events],
                         [(0, 7, "fire", False), (2, 4, "he", True), (2, 2, "he", False)])
        self.assertTrue(all(not e["headshot"] for e in events))
        self.assertEqual(g.units[0]["cash"], 1100)

    def test_bomb_has_no_shooter(self):
        g = self.g
        place(g, 0, SITES["A"])
        g.plant(g.units[g.c4_carrier], "A")
        g.fuse = g.turn + 1
        f = g.step({})
        self.assertIn(dict(killer=None, victim=0, weapon="c4", name="C4",
                           headshot=False, teamkill=False), f["killfeed"])
        self.assertEqual(g.observe(0)["killfeed"], f["killfeed"])
        self.assertEqual(g.step({})["killfeed"], [])

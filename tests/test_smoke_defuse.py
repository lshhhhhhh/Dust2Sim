"""A defuse tap is a fixed sound position, even when its owner is hidden."""
import unittest
from unittest.mock import patch

from game import SMOKE_TICKS
from league import DEFUSE_SOUND_TICKS, SMOKE_SOUND_HIT_CAP, bearing
from locomotion import Rail
from map_dust2 import SITES, XYZ
from seats import SeatGame
from team_buy import BUY_TICKS


SHOOTER, MIDDLE, SITE = 1623, 9698, SITES["B"]


def place(game, seat, node):
    game.units[seat]["pos"] = node
    game.rails[seat] = Rail(node, node, 0., 0.)
    game.coords[seat] = XYZ[node]


def defuse(cloud=None, weapon="rifle"):
    game = SeatGame(10, 47)
    for _ in range(BUY_TICKS):
        game.step({})
    game.plant(game.units[game.c4_carrier], "B")
    place(game, 0, SHOOTER)
    place(game, 5, SITE)
    u, v = game.units[0], game.units[5]
    u.update(gun=weapon, yaw=bearing(SHOOTER, SITE))
    u["ammo"][weapon] = 5
    if cloud is not None:
        game.smoke[cloud] = game.turn + 90
    game.step({5: dict(action=["use"])})
    return game, u, v


def contact(game):
    return next((c for c in game.observe(0)["contacts"] if c["id"] == 5), None)


class SmokeDefuseTests(unittest.TestCase):
    def test_limit_for_both_ends_and_between_them(self):
        for cloud in (SHOOTER, MIDDLE, SITE):
            for gun in ("pistol", "deagle", "smg", "rifle", "awp"):
                with self.subTest(cloud=cloud, gun=gun):
                    g, u, v = defuse(cloud, gun)
                    self.assertFalse(g.sees_player(u, v))
                    self.assertTrue(g.can_target(u, v))
                    c = contact(g)
                    self.assertEqual((c["source"], c["exposure"]), ("defuse_sound", 0))
                    self.assertEqual(c["hit_pct"], 1)
                    self.assertEqual(g.heard_defuses(u)[0]["hit_pct"], c["hit_pct"])
                    self.assertEqual(g.body_chance(u, v, None, ignore_smoke=True), .01)
                    # Even a model that always predicts a hit cannot remove smoke.
                    with patch("pro_aim.probability", return_value=.99), \
                            patch.object(g.rng, "random", return_value=.011):
                        frame = g.step({0: dict(action=["shoot", 5]), 5: dict(action=["use"])})
                    self.assertTrue(frame["shots"])
                    self.assertFalse(any(s[4] for s in frame["shots"]))
                    self.assertEqual(v["hp"], 100)
                    self.assertLess(u["ammo"][gun], 5)

    def test_blind_hit_is_possible_but_not_guaranteed(self):
        g, u, v = defuse(SHOOTER, "awp")
        self.assertEqual(g.header()["hearing"]["smoke_hit_cap_pct"], 1)
        self.assertEqual(g.limit_sound_chance(u, XYZ[SITE], .002), .002)
        with patch.object(g.rng, "random", return_value=SMOKE_SOUND_HIT_CAP / 2):
            frame = g.step({0: dict(action=["shoot", 5])})
        self.assertTrue(frame["shots"][0][4])
        self.assertLess(v["hp"], 100)

    def test_visible_shoulder_uses_visual_aim_even_during_tap(self):
        # This cloud covers the tap, but one of the four samples is visible.
        g, u, v = defuse(1811)
        self.assertEqual(len(g.player_points(u, v)), 1)
        self.assertEqual(g.heard_defuses(u)[0]["hit_pct"], 1)
        exposed = contact(g)
        self.assertNotIn("source", exposed)
        self.assertEqual(exposed["exposure"], 25)
        self.assertGreater(exposed["hit_pct"], 1)
        g.defuse_sounds[0].clear()
        self.assertEqual(contact(g), exposed)

    def test_smoke_changes_after_sound_and_does_not_extend_it(self):
        g, u, v = defuse()
        clear = contact(g)
        self.assertNotIn("source", clear)
        self.assertGreater(clear["hit_pct"], 1)
        g.smoke[MIDDLE] = g.turn + 90
        self.assertEqual(contact(g)["hit_pct"], 1)
        # A cloud still exists after its opaque volume has disappeared.
        g.smoke[MIDDLE] = g.turn + SMOKE_TICKS - 105
        self.assertEqual(contact(g), clear)
        g.smoke[MIDDLE] = g.turn + 90
        for _ in range(DEFUSE_SOUND_TICKS):
            g.step({5: dict(action=["use"])})
        self.assertEqual(g.heard_defuses(u), [])
        self.assertIsNone(contact(g))
        self.assertFalse(g.step({0: dict(action=["shoot", 5])})["shots"])

    def test_sound_ray_cannot_bypass_cap_via_a_visible_body(self):
        g, u, v = defuse(SITE)
        place(g, 6, 1828)
        self.assertTrue(g.sees_player(u, g.units[6]))
        self.assertEqual([p["id"] for p in g.shot_line(u, v, sound_node=SITE)], [6, 5])
        with patch.object(g.rng, "random", return_value=.02):
            frame = g.step({0: dict(action=["shoot", 5])})
        self.assertTrue(frame["shots"])
        self.assertFalse(any(s[4] for s in frame["shots"]))
        self.assertFalse(frame["penetrations"])

    def test_sound_stays_at_tap_when_ct_moves(self):
        g, u, v = defuse(SHOOTER)
        before = g.heard_defuses(u)
        place(g, 5, 1655)
        self.assertEqual(g.heard_defuses(u), before)
        self.assertEqual(g.shot_aim(u, v), SITE)
        self.assertEqual(g.shot_line(u, v, sound_node=SITE), [])
        with patch.object(g.rng, "random", return_value=0):
            frame = g.step({0: dict(action=["shoot", 5])})
        self.assertTrue(frame["shots"])
        self.assertEqual(v["hp"], 100)

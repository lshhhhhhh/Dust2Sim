"""A defuse tap is a fixed sound position, even when its owner is hidden."""
import math
import unittest
from unittest.mock import patch

import cover
from game import SMOKE_TICKS
from league import DEFUSE_SOUND_TICKS, SCALE, bearing, smoke_sound_chance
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
    def test_linear_rule_in_cs_units(self):
        for d, expected in [(0,25),(100,22.5),(200,20),(400,15),(600,10),(800,5),(950,5)]:
            self.assertAlmostEqual(smoke_sound_chance(d)*100, expected)
        board = defuse(SITE)[0].header()["hearing"]
        self.assertEqual(board["defuse_sound_ticks"], 20)
        self.assertEqual(board["smoke_hit_cap_pct"], 25)
        self.assertEqual(board["smoke_hit_floor_pct"], 5)
        self.assertEqual(board["smoke_hit_range_cs"], 800)

    def test_single_roll_for_every_gun_and_smoke_location(self):
        for cloud in (SHOOTER, MIDDLE, SITE):
            for gun in ("pistol", "deagle", "smg", "rifle", "awp"):
                for delta in (-.00001, .00001):
                    with self.subTest(cloud=cloud, gun=gun, delta=delta):
                        g, u, v = defuse(cloud, gun)
                        self.assertFalse(g.sees_player(u,v))
                        state = g.rng.getstate()
                        c = contact(g)
                        self.assertEqual((c["source"], c["exposure"]), ("defuse_sound", 0))
                        dist = math.dist(g.coordinate(u), XYZ[SITE])*SCALE
                        p = .25 - dist/4000
                        self.assertGreater(p, .05)
                        self.assertEqual(c["hit_pct"], round(100*p))
                        self.assertEqual(g.heard_defuses(u)[0]["hit_pct"], c["hit_pct"])
                        self.assertEqual(g.rng.getstate(), state)
                        with patch.object(type(g), "_body_chance", side_effect=AssertionError("visual reroll")), \
                                patch.object(g.rng, "random", return_value=p+delta):
                            frame = g.step({0: dict(action=["shoot", 5]), 5: dict(action=["use"])})
                        self.assertTrue(frame["shots"])
                        self.assertEqual(frame["shots"][0][4], delta<0)
                        self.assertEqual(v["hp"]<100, delta<0)
                        self.assertLess(u["ammo"][gun], 5)

    def test_visible_shoulder_uses_visual_aim_even_during_tap(self):
        # This cloud covers the tap, but one of the four samples is visible.
        g, u, v = defuse(1811)
        self.assertEqual(len(g.player_points(u, v)), 1)
        self.assertGreater(g.heard_defuses(u)[0]["hit_pct"], 1)
        exposed = contact(g)
        self.assertNotIn("source", exposed)
        self.assertEqual(exposed["exposure"], 25)
        self.assertGreater(exposed["hit_pct"], 1)
        self.assertEqual(set(g.visual_profile(u,v)[0]),{5})
        g.defuse_sounds[0].clear()
        self.assertEqual(contact(g), exposed)
        g.smoke.clear()
        self.assertEqual(len(g.visual_profile(u,v)[0]),7)

    def test_visual_penetration_follows_one_ray(self):
        g,u,v = defuse()
        place(g,6,1828)
        g.units[6]["hp"] = v["hp"] = 1
        u["ammo"]["rifle"] = 1
        chest = g.visual_profile(u,v)[0][2]
        with patch.object(g.rng,"random",return_value=0.), \
             patch.object(g.rng,"choices",return_value=[2]) as choose:
            f = g.step({0:dict(action=["shoot",5])})
        self.assertEqual(choose.call_count,1)
        self.assertEqual(f["shot_points"],[chest])
        self.assertEqual([(p["target"],p["hitgroup"]) for p in f["penetrations"][0]["hits"]],
                         [(6,1),(5,2)])
        self.assertEqual([(k["victim"],k["headshot"]) for k in f["killfeed"]],[(6,True),(5,False)])

    def test_smoke_changes_after_sound_and_does_not_extend_it(self):
        g, u, v = defuse()
        clear = contact(g)
        self.assertNotIn("source", clear)
        self.assertGreater(clear["hit_pct"], 1)
        g.smoke[MIDDLE] = g.turn + 90
        self.assertEqual(contact(g)["source"], "defuse_sound")
        self.assertLess(contact(g)["hit_pct"], clear["hit_pct"])
        # A cloud still exists after its opaque volume has disappeared.
        g.smoke[MIDDLE] = g.turn + SMOKE_TICKS - 105
        self.assertEqual(contact(g), clear)
        g.smoke[MIDDLE] = g.turn + 90
        for _ in range(DEFUSE_SOUND_TICKS):
            g.step({5: dict(action=["use"])})
        self.assertEqual(g.heard_defuses(u), [])
        self.assertIsNone(contact(g))
        self.assertFalse(g.step({0: dict(action=["shoot", 5])})["shots"])

    def test_sound_ray_cannot_bypass_curve_via_a_visible_body(self):
        for roll in (.01,.26):
            g,u,v=defuse(SITE)
            place(g,6,1828)
            self.assertTrue(g.sees_player(u,g.units[6]))
            self.assertEqual([p["id"] for p in g.shot_line(u,v,sound_node=SITE)], [6,5])
            with patch.object(g.rng, "random", return_value=roll):
                f=g.step({0:dict(action=["shoot",5])})
            self.assertEqual(f["shots"][0][4],roll<.25)
            self.assertEqual(f["shots"][0][1],6)
            self.assertEqual(g.units[6]["hp"]<100,roll<.25)
            if roll>.25:
                self.assertFalse(f["penetrations"])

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

    def test_magazine_only_on_request_and_no_tracking_after_a_feint(self):
        g, u, v = defuse(SHOOTER)
        u["ammo"]["rifle"] = 30
        place(g, 5, 1655)
        for _ in range(3):
            self.assertFalse(g.step({})["shots"])
        points = []
        with patch.object(g.rng, "random", return_value=0.):
            for _ in range(15):
                f = g.step({0: dict(action=["shoot", 5])})
                points.extend(f["shot_points"])
        self.assertEqual(len(points),30)
        self.assertEqual(u["ammo"]["rifle"],0)
        self.assertEqual(v["hp"],100)
        self.assertTrue(all(math.dist(p, cover.eye(XYZ[SITE]))<1e-5 for p in points))

    def test_approach_updates_distance_and_smoke_alone_never_grants_target(self):
        g,u,v=defuse(SITE)
        far = contact(g)["hit_pct"]
        place(g,0,MIDDLE)
        self.assertGreater(contact(g)["hit_pct"],far)
        g.defuse_sounds[0].clear()
        self.assertFalse(g.sees_player(u,v))
        self.assertIsNone(contact(g))
        self.assertFalse(g.step({0: dict(action=["shoot",5])})["shots"])

    def test_wall_blocks_remembered_tap(self):
        g, u, v = defuse(SITE)
        place(g, 0, 1430)
        u["yaw"] = bearing(1430, SITE)
        self.assertTrue(g.node_in_view(u, SITE))
        self.assertFalse(g.can_aim_at_sound(u, SITE))
        self.assertEqual(g.heard_defuses(u)[0]["hit_pct"], 0)
        self.assertFalse(g.step({0: dict(action=["shoot", 5])})["shots"])

    def test_only_a_new_tap_updates_the_memory(self):
        g, u, v = defuse(SITE)
        original = g.heard_defuses(u)
        g.step({5: dict(action=["use"])})
        self.assertEqual(g.heard_defuses(u), original)
        g.step({})
        place(g, 5, 2054)
        self.assertEqual(g.heard_defuses(u), original)
        g.step({5: dict(action=["use"])})
        updated, = g.heard_defuses(u)
        self.assertEqual(updated["node"], 2054)
        self.assertEqual(updated["until"], g.turn + DEFUSE_SOUND_TICKS)

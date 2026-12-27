"""End-to-end seat protocol, round outcome, item ownership and economy."""
import json
import unittest
from unittest.mock import patch

from game import C4_DETONATED, ROUND_TIME_EXPIRED
from league import POST_ROUND_TICKS, bearing
from loadout import new_half, weapon_side
from locomotion import Rail
from map_dust2 import XYZ, SITES
from seats import SeatGame
from team_buy import BUY_TICKS


def live(shop=None):
    game = SeatGame(10, 47, [new_half(8000), new_half(8000)])
    game.step({i: dict(action=["buy", item]) for i, item in (shop or {}).items()})
    while game.turn < BUY_TICKS:
        game.step({})
    return game


def place(game, seat, node):
    game.units[seat]["pos"] = node
    game.rails[seat] = Rail(node, node, 0., 0.)
    game.coords[seat] = XYZ[node]


def order(game, i, *action):
    return {i: game.decode(i, json.dumps(dict(action=action)))}


class WeaponLoot(unittest.TestCase):
    def test_last_kill_walk_over_ak_save_and_give(self):
        g = live({0: "rifle"})
        t, ct = g.units[0], g.units[5]
        t["ammo"]["rifle"], t["reserve"]["rifle"] = 9, 31
        place(g, 0, 1053)
        place(g, 5, 708)
        ct["yaw"] = bearing(708, 1053)
        for ally in g.units[1:5]:
            ally["hp"] = 0
        for _ in range(24):
            event = g.step(order(g, 5, "shoot", 0))
            if g.winner is not None:
                break
        self.assertEqual(g.winner, 1)
        self.assertFalse(g.done)
        self.assertEqual(event["post_round"]["ticks_left"], 25)
        self.assertEqual(event["weapon_events"][0]["kind"], "drop")
        self.assertEqual(g.observe(0)["ground_weapons"], [])
        self.assertEqual(g.observe(5)["ground_weapons"][0]["name"], "AK-47")
        for _ in range(25):
            frame = g.step(order(g, 5, "move", 1053))
            if ct["primary"]:
                break
        self.assertEqual(ct["primary"], "rifle")
        self.assertTrue(frame["weapon_events"][0]["auto"])
        self.assertEqual((ct["ammo"]["rifle"], ct["reserve"]["rifle"]), (9, 31))
        self.assertEqual((g.model_name(ct), ct["side"], frame["gun_sides"][5]), ("AK-47", 1, 0))
        self.assertFalse(g.ground_weapons)
        while not g.done:
            g.step({})
        self.assertEqual(g.turn - g.won_at, POST_ROUND_TICKS)
        self.assertEqual(g.result()["score"], [0, 1])
        nxt = SeatGame(10, 48, g.result()["accounts"])
        self.assertFalse(nxt.ground_weapons)
        self.assertEqual(nxt.model_name(nxt.units[5]), "AK-47")
        nxt.step(order(nxt, 5, "give", 6, "rifle"))
        self.assertIsNone(nxt.units[5]["primary"])
        self.assertEqual(nxt.model_name(nxt.units[6]), "AK-47")
        self.assertEqual(nxt.units[6]["reserve"]["rifle"], 90)
        nxt.step(order(nxt, 5, "buy", "rifle"))
        self.assertEqual(nxt.model_name(nxt.units[5]), "M4A4")

    def test_explicit_swap_keeps_both_magazines(self):
        g = live({0: "rifle", 5: "rifle"})
        t, ct = g.units[0], g.units[5]
        place(g, 0, 1053)
        place(g, 5, 1053)
        t["ammo"]["rifle"], t["reserve"]["rifle"] = 2, 16
        ct["ammo"]["rifle"], ct["reserve"]["rifle"] = 7, 95
        g.take_damage(ct, 999)
        g.take_damage(ct, 999)
        g.step({})
        self.assertEqual(g.model_name(t), "AK-47")
        self.assertEqual(len(g.ground_weapons), 1)
        item = g.observe(0)["ground_weapons"][0]
        self.assertTrue(item["in_reach"])
        self.assertEqual(item["name"], "M4A4")
        g.step(order(g, 0, "knife"))
        frame = g.step(order(g, 0, "pickup", item["id"]))
        self.assertEqual(g.model_name(t), "M4A4")
        self.assertFalse(t.get("knife"))
        self.assertEqual((t["ammo"]["rifle"], t["reserve"]["rifle"]), (7, 95))
        self.assertEqual([e["kind"] for e in frame["weapon_events"]], ["swap", "pickup"])
        old, = g.ground_weapons.values()
        self.assertEqual((old["name"], old["ammo"], old["reserve"]), ("AK-47", 2, 16))
        self.assertNotEqual(item["id"], old["id"])
        g.step(order(g, 0, "pickup", item["id"]))
        self.assertEqual(len(g.ground_weapons), 1)

    def test_draw_starts_at_pickup_or_first_actual_equip(self):
        for mode in ("auto", "swap", "knife", "pistol", "sidearm"):
            with self.subTest(mode=mode):
                shop = {0: "deagle" if mode=="sidearm" else "rifle"}
                if mode == "swap":
                    shop[5] = "rifle"
                g = live(shop)
                ct = g.units[5]
                for i in (0,5):
                    place(g, i, 708)
                place(g, 1, 1053)
                ct["yaw"] = bearing(708, 1053)
                if mode == "knife":
                    g.step(order(g, 5, "knife"))
                if mode == "pistol":
                    ct["ammo"]["pistol"] -= 3
                g.take_damage(g.units[0], 999)
                cmd = {"swap": ("pickup", 1), "sidearm": ("pickup", 1),
                       "pistol": ("reload",)}.get(mode, ("wait",))
                g.step(order(g, 5, *cmd))
                start = g.turn
                if mode in ("knife", "pistol"):
                    self.assertTrue(ct["undrawn_primary"])
                    for _ in range(11):
                        g.step({})
                    start = g.turn
                    g.step(order(g, 5, "switch"))
                    self.assertNotIn("undrawn_primary", ct)
                self.assertEqual(g.header()["pickup"]["draw_ticks"], 5)
                self.assertEqual(g.observe(5)["me"]["ready"], start+5)
                self.assertEqual(g.model_name(ct), "Desert Eagle" if mode=="sidearm" else "AK-47")
                while g.turn < start+5:
                    act = {1:("switch",), 2:("knife",), 3:("hold",1053)}.get(g.turn-start, ("shoot", 1))
                    self.assertFalse(g.step(order(g, 5, *act))["shots"])
                self.assertFalse(ct.get("knife"))
                self.assertTrue(g.step(order(g, 5, "shoot",1))["shots"])

    def test_post_round_combat_after_picking_up_an_enemy_rifle(self):
        g = live({0: "rifle"})
        for i, node in ((0,708),(5,708),(1,1053)):
            place(g, i, node)
        ct = g.units[5]
        ct["yaw"] = bearing(708, 1053)
        g.units[1]["hp"] = 1
        g.round_ticks = g.turn+1
        g.step({})
        self.assertEqual(g.winner, 1)
        g.take_damage(g.units[0], 999)
        g.step({})
        self.assertEqual(g.model_name(ct), "AK-47")
        for _ in range(5):
            frame = g.step(order(g, 5, "shoot", 1))
            self.assertEqual(frame["shots"], [])
        cash = ct["cash"]
        while not g.done:
            g.step(order(g, 5, "shoot", 1))
        self.assertFalse(g.units[1]["hp"])
        self.assertEqual(g.reason, ROUND_TIME_EXPIRED)
        self.assertEqual(ct["cash"]-cash, 300+3250)
        self.assertEqual(g.result()["accounts"][1]["players"][0]["primary_side"], 0)

    def test_contested_and_hidden(self):
        g = live({0: "awp"})
        for seat in (0, 5, 6):
            place(g, seat, 1053)
        g.take_damage(g.units[0], 999)
        with patch.object(g, "move_units", return_value=None):
            with patch("cover.clear", return_value=False):
                self.assertFalse(g.observe(5)["ground_weapons"])
                g.step(order(g, 5, "pickup", 1))
                self.assertTrue(g.ground_weapons)
            frame = g.step(order(g, 6, "pickup", 1))
        self.assertEqual(g.units[6]["primary"], "awp")
        self.assertIsNone(g.units[5]["primary"])
        self.assertFalse(g.ground_weapons)
        self.assertEqual(len(frame["weapon_events"]), 1)
        self.assertFalse(frame["weapon_events"][0]["auto"])
        for value in (False, 0, -1, "1", 1.5):
            with self.assertRaises(ValueError):
                order(g, 5, "pickup", value)

    def test_secondary_pistol_swap_and_reload(self):
        g = live({0: "deagle", 5: "rifle"})
        for seat in (0, 5):
            place(g, seat, 1053)
        g.take_damage(g.units[0], 999)
        g.step({})
        self.assertEqual(g.model_name(g.units[5]), "M4A4")
        g.step(order(g, 5, "pickup", 1))
        self.assertEqual(g.model_name(g.units[5]), "Desert Eagle")
        self.assertEqual(g.units[5]["primary"], "rifle")
        self.assertEqual(g.ground_weapons[2]["name"], "USP-S")
        place(g, 1, 1053)
        g.ground_weapons[2]["ammo"] = 5
        g.step(order(g, 1, "pickup", 2))
        self.assertEqual(g.model_name(g.units[1]), "USP-S")
        self.assertEqual(g.ground_weapons[3]["name"], "Glock-18")
        g.step({})
        while g.turn < g.units[1]["ready"]:
            g.step({})
        for _ in range(11):
            g.step(order(g, 1, "reload"))
        self.assertEqual(g.units[1]["ammo"]["pistol"], 12)
        self.assertEqual(weapon_side(g.units[1]), 1)

    def test_bomb_drops_once_and_objective_stays_locked(self):
        g = live({0: "smg"})
        place(g, 0, SITES["A"])
        g.plant(g.units[g.c4_carrier], "A")
        g.fuse = g.turn + 1
        f = g.step({})
        self.assertEqual(g.reason, C4_DETONATED)
        self.assertEqual(g.units[0]["hp"], 0)
        self.assertIn("MAC-10", [e["name"] for e in f["weapon_events"]])
        self.assertTrue(f["c4"]["damage"])
        self.assertIsNone(g.observe(5)["site"])
        for _ in range(25):
            f = g.step(order(g, 5, "use"))
            self.assertNotIn("damage", f["c4"])
        self.assertTrue(g.done)
        self.assertEqual((g.winner, g.reason), (0, C4_DETONATED))

    def test_timeout_kill_does_not_change_result_or_grant_loss_money(self):
        g = live({0: "rifle"})
        g.round_ticks = g.turn+1
        g.step({})
        self.assertEqual(g.reason, ROUND_TIME_EXPIRED)
        before = g.units[0]["cash"]
        for ct in g.units[5:]:
            g.take_damage(ct, 999)
        g.take_damage(g.units[0], 999)
        for _ in range(25):
            g.step({})
        self.assertEqual(g.result()["score"], [0, 1])
        self.assertEqual(g.result()["accounts"][0]["players"][0]["cash"], before)
        self.assertIsNone(g.result()["accounts"][0]["players"][0]["primary"])
        with self.assertRaises(ValueError):
            g.step({})

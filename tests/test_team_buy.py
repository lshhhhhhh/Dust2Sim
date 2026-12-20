import json
import unittest
from seats import SeatGame
from game import ROUND_TICKS
from league import POST_ROUND_TICKS
from loadout import new_half
from team_buy import BUY_TICKS


class TeamShop(unittest.TestCase):
    def setUp(self):
        self.g = SeatGame(10, 47, [new_half(8000), new_half(8000)])
        self.units = self.g.units

    def tick(self, actions):
        orders = {uid: self.g.decode(uid, json.dumps(dict(action=a))) for uid, a in actions.items()}
        return self.g.step(orders)

    def test_radio_and_buy_for(self):
        self.g.step({1: dict(say="need rifle")})
        self.assertEqual(self.g.observe(0)["radio"][0]["text"], "need rifle")
        self.units[1]["cash"] = 0
        self.assertEqual(self.g.observe(0)["teammates"][0]["cash"], 0)
        self.tick({0: ["buy_for", 1, "rifle"]})
        self.assertEqual((self.units[0]["cash"], self.units[1]["cash"], self.units[1]["gun"]), (5300, 0, "rifle"))
        self.assertEqual(self.g.observe(1)["shop_trades"][0]["result"], "delivered")
        self.assertEqual(self.g.observe(5)["shop_trades"], [])

    def test_saved_rifle_and_ammo(self):
        self.tick({5: ["buy", "rifle"]})
        self.units[5]["ammo"]["rifle"], self.units[5]["reserve"]["rifle"] = 4, 9
        self.tick({5: ["give", 6, "rifle"]})
        self.assertEqual((self.units[5]["gun"], self.units[6]["ammo"]["rifle"], self.units[6]["reserve"]["rifle"]), ("pistol", 4, 9))
        self.assertNotIn("rifle", self.units[5]["ammo"])
        self.tick({5: ["buy", "smg"], 6: ["buy", "awp", "armor"]})
        self.assertEqual((self.units[5]["gun"], self.units[6]["gun"], self.units[6]["armor"]), ("smg", "rifle", 100))

    def test_multiple_offers_and_failed_payments(self):
        frame = self.tick({0: ["buy_for", 2, "rifle"], 1: ["buy_for", 2, "awp"]})
        by_result = {x["result"]: x for x in frame["shop_trades"]}
        self.assertEqual(set(by_result), {"delivered", "primary_filled"})
        self.assertEqual(self.units[by_result["primary_filled"]["sender"]]["cash"], 8000)
        self.units[3]["cash"] = 50
        frame = self.tick({0: ["give", 5, "rifle"], 1: ["buy_for", 1, "smg"], 3: ["buy_for", 4, "rifle"], 4: ["give", 0, "armor"]})
        self.assertCountEqual([e["result"] for e in frame["shop_trades"]], ["invalid_teammate"]*2 + ["insufficient_cash","not_transferable"])
        self.assertIsNone(self.units[4]["primary"])
        self.assertEqual(self.units[3]["cash"], 50)
        self.assertFalse(self.g.observe(5)["shop_trades"])

    def test_grenade_caps_and_no_relay(self):
        self.tick({0: ["buy", "flash", "flash"], 1: ["buy", "flash", "smoke", "he"]})
        self.tick({0: ["give", 1, "flash"], 3: ["give", 4, "he"], 2: ["buy_for", 3, "he"]})
        self.assertEqual((self.units[0]["flash"], self.units[1]["flash"], self.units[3]["he"], self.units[4]["he"]), (1,2,True,False))
        self.tick({0: ["give", 1, "flash"], 2: ["buy_for", 1, "fire"]})
        self.assertEqual((self.units[0]["flash"], self.units[1]["fire"], self.units[2]["cash"]), (1,False,7700))

    def test_freeze_and_live_clock(self):
        g = self.g
        self.assertEqual(g.header()["timing"]["buy_ticks"], BUY_TICKS)
        start = g.frame()["units"]
        for _ in range(BUY_TICKS):
            self.assertEqual(g.observe(0)["phase"], "buy")
            self.tick({0: ["move", self.units[1]["pos"]], 5: ["shoot", 0]})
        self.assertEqual(g.frame()["units"], start)
        self.assertEqual(g.observe(0)["phase"], "live")
        self.tick({0: ["buy_for", 1, "rifle"]})
        self.assertIsNone(self.units[1]["primary"])
        while not g.done:
            self.tick({})
        self.assertEqual(g.won_at, BUY_TICKS + ROUND_TICKS)
        self.assertEqual(g.turn, g.won_at + POST_ROUND_TICKS)


if __name__ == "__main__":
    unittest.main()

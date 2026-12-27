"""Desert Eagle shop, per-item recovery, damage and clock tests."""
import json
import unittest
from unittest.mock import patch

from item_state import Ledger, modifier
from loadout import HIT_LOCATIONS, WEAPONS, bullet_damage, equip_sidearm, new_half, purchase, wallet
from locomotion import RUN_SPEED
from pro_aim import MODELS, RECOVERY
from seats import SeatGame
from team_buy import BUY_TICKS
from test_ordinal import encounter


class DeagleTests(unittest.TestCase):
    def setUp(self):
        self.game = SeatGame(10, 47, [new_half(8000), new_half(8000)])
        self.units = self.game.units

    def tick(self, actions):
        return self.game.step({i: self.game.decode(i, json.dumps(dict(action=a))) for i, a in actions.items()})

    def test_either_side_can_spend_pistol_round_cash(self):
        self.units[0]["cash"], self.units[5]["cash"], self.units[6]["cash"] = 800, 700, 699
        frame = self.tick({i: ["buy", "deagle"] for i in (0, 5, 6)})
        for i in (0, 5):
            me = self.game.observe(i)["me"]
            self.assertIsNone(me["primary"])
            self.assertEqual((me["gun"], me["secondary"]), ("deagle", "deagle"))
            self.assertEqual((me["ammo"], me["reserve"]), ({"deagle": 7}, {"deagle": 21}))
            self.assertEqual(frame["kit"][i][1:3], ["deagle", 7])
        self.assertEqual([self.units[i]["cash"] for i in (0, 5, 6)], [100, 0, 699])
        self.assertEqual(self.units[6]["secondary"], "pistol")
        self.assertEqual(frame["buy_receipts"][-1]["items"], [["deagle", "insufficient_cash"]])
        self.assertEqual(self.game.header()["shop"]["slots"]["deagle"], "secondary")
        self.assertIn("deagle", self.game.header()["shop"]["transferable"])
        self.assertEqual(self.game.header()["weapons"]["deagle"], ("Desert Eagle",)*2)

    def test_native_replay_stages_paid_and_free_sidearms(self):
        import sys
        from pathlib import Path
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "native"))
        try:
            from record_demo import stage_round
        finally:
            sys.path.pop(0)
        frames = [self.game.frame(), self.tick({0:["buy","deagle"], 5:["buy","deagle"]})]
        frames.extend(self.tick({}) for _ in range(BUY_TICKS))
        row = dict(header=self.game.header(), frames=frames, round_score=[0,0], reason="test")
        clip, _, _ = stage_round(dict(teams=["T","CT"],rounds=[row]), 1, 0, None, {}, source_frames=frames)
        self.assertEqual(clip[-1]["guns"], ["weapon_deagle"] + ["weapon_glock"]*4
                         + ["weapon_deagle"] + ["weapon_usp_silencer"]*4)

    def test_order_independence_and_switch(self):
        frame = self.tick({0: ["buy", "deagle", "rifle", "deagle"], 1: ["buy", "rifle", "deagle"]})
        self.assertEqual(frame["buy_receipts"][0]["items"][-1], ["deagle", "secondary_filled"])
        for u in self.units[:2]:
            self.assertEqual((u["cash"], u["primary"], u["secondary"], u["gun"]), (4600, "rifle", "deagle", "rifle"))
        for _ in range(BUY_TICKS-1):
            self.tick({})
        self.assertEqual(self.tick({0: ["switch"]})["kit"][0][1:3], ["deagle", 7])
        self.assertEqual(self.tick({0: ["switch"]})["kit"][0][1:3], ["deagle", 7])
        while self.game.turn < self.units[0]["ready"]:
            self.tick({})
        self.assertEqual(self.tick({0: ["switch"]})["kit"][0][1:3], ["rifle", 30])

    def test_handoff_ammo_and_primary_survive(self):
        self.tick({0: ["buy", "rifle", "deagle"], 2: ["buy", "awp"]})
        self.units[0]["ammo"].update(deagle=3, rifle=8)
        self.units[0]["reserve"]["deagle"] = 9
        frame = self.tick({0: ["give", 1, "deagle"], 1: ["give", 2, "deagle"]})
        self.assertCountEqual([t["result"] for t in frame["shop_trades"]], ["delivered", "not_owned"])
        self.assertEqual(self.units[0]["ammo"], {"rifle":8, "pistol":20})
        self.assertEqual(self.units[0]["gun"], "rifle")
        self.tick({1:["buy", "rifle"]})
        self.assertEqual((self.units[1]["ammo"]["deagle"], self.units[1]["reserve"]["deagle"]), (3,9))
        frame = self.tick({3:["buy_for",2,"deagle"], 4:["buy_for",2,"deagle"]})
        self.assertCountEqual([t["result"] for t in frame["shop_trades"]], ["delivered","secondary_filled"])
        self.assertEqual(self.units[3]["cash"] + self.units[4]["cash"], 15300)
        self.assertEqual(self.units[2]["gun"], "awp")
        stock = next(t for t in self.game.observe(0)["teammates"] if t["id"] == 2)
        self.assertEqual(stock["secondary"], "deagle")
        self.tick({2:["give", 3, "awp"]})
        self.assertEqual(self.units[2]["gun"], "deagle")

    def test_save_death_and_reset(self):
        account = new_half(5000)
        bare = dict(account["players"][0], side=1)
        self.assertTrue(purchase(bare, ["deagle", "rifle"]))
        self.assertEqual(bare["ammo"], {"rifle":30, "deagle":7})
        self.tick({5:["buy","rifle","deagle"], 6:["buy","deagle"]})
        self.units[5]["ammo"]["deagle"] = 1
        self.units[6]["hp"] = 0
        account["players"][:2] = list(map(wallet, self.units[5:7]))
        other = SeatGame(10, 48, [new_half(),account])
        self.assertEqual(other.units[5]["ammo"], {"rifle":30,"deagle":7})
        self.assertEqual(other.units[6]["ammo"], {"pistol":12})
        self.assertEqual(other.units[0]["ammo"], {"pistol":20})

    def test_damage_and_fitted_recovery(self):
        name = "Desert Eagle"
        model = MODELS[name]
        self.assertGreater(model["train_n"], model["train_hits"])
        counts = model["train_hitgroups"]
        self.assertEqual(sum(counts), model["train_hits"])
        self.assertEqual(HIT_LOCATIONS["deagle"],
                         {i:(n+.5)/(sum(counts)+.5*len(counts)) for i,n in enumerate(counts,1)})
        self.assertEqual(WEAPONS["deagle"].reward, 300)
        self.assertEqual(RUN_SPEED["deagle"], (230,230))
        for side in range(2):
            self.assertEqual(bullet_damage("deagle", side, 1, 500, 100, True), (163,5))
            self.assertLess(bullet_damage("deagle", side, 1, 2400, 100, True)[0],100)
        ledger = Ledger(RECOVERY)
        key = (3,"deagle")
        ledger.commit(key, name, 0)
        def delta(ms):
            return modifier(RECOVERY["model"], name, ledger.read(key, name, ms), 800)
        for axis in (0,1):
            self.assertLess(delta(225)[axis], delta(251)[axis])
            self.assertLess(delta(251)[axis], delta(600)[axis])
            self.assertLess(delta(600)[axis], delta(2000)[axis])
        self.assertEqual(ledger.read((4,"deagle"), name, 250), (0.,0.))

    def test_first_shot_deadline_reaches_the_live_round(self):
        for gun,expected in (("pistol",309),("deagle",345)):
            game, u, _ = encounter()
            if gun=="deagle":
                equip_sidearm(u,gun)
            start = game.turn * 200
            with patch.object(game.rng, "random", return_value=.999999):
                self.assertFalse(game.step({0:dict(action=["shoot",5])})["shot_offsets_ms"])
                frame=game.step({0:dict(action=["shoot",5])})
            self.assertEqual(frame["shot_offsets_ms"], [expected-200])
            self.assertEqual(game.aim_clock.focus[0].deadline, start+expected)

    def test_seven_shots_across_ticks_and_reload(self):
        game, u, _ = encounter()
        equip_sidearm(u, "deagle")
        self.assertEqual(game.model_name(u), "Desert Eagle")
        times = []
        with patch.object(game.rng, "random", return_value=.999999):
            for _ in range(15):
                now = game.turn*200
                frame = game.step({0:dict(action=["shoot",5])})
                times.extend(now+off for off in frame["shot_offsets_ms"])
        self.assertEqual(len(times),7)
        self.assertEqual([b-a for a,b in zip(times,times[1:])], [225]*6)
        self.assertEqual(game.sequence.ledger.records[0,"deagle"][1], times[-1])
        self.assertEqual(u["ammo"]["deagle"], 0)
        game.step({0:dict(action=["reload"])})
        for _ in range(10):
            game.step({})
        self.assertEqual((u["ammo"]["deagle"], u["reserve"]["deagle"]), (7,14))


if __name__ == "__main__":
    unittest.main()

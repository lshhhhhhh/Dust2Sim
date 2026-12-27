"""Movement-only knife must not add a gun to snapshots, inventory or wallets."""
import json
import sys
import unittest
from pathlib import Path

from loadout import new_half
from seats import SeatGame
from team_buy import BUY_TICKS
from test_ordinal import encounter


class KnifeTest(unittest.TestCase):
    def test_stow_and_draw(self):
        game,u,v=encounter()
        node=v["pos"]
        original=u["ammo"].copy()
        def step(action):
            return game.step({0:game.decode(0,json.dumps({"action":action}))})
        self.assertEqual(game.header()["movement"]["knife_speed_ups"],250)
        self.assertEqual(step(["knife"])["knives"],[0])
        self.assertTrue(game.observe(0)["me"]["knife"])
        self.assertFalse(step(["shoot",5])["shots"])
        self.assertFalse(step(["hold",node])["shots"])
        self.assertEqual(u["ammo"],original)
        self.assertNotIn("knives",step(["switch"]))
        self.assertFalse(u.get("knife"))
        self.assertEqual(u["gun"],"pistol")
        for _ in range(10):
            if step(["shoot",5])["shots"]:
                break
        self.assertLess(u["ammo"]["pistol"], original["pistol"])

    def test_awp_inventory_and_tape(self):
        game=SeatGame(10,31,[new_half(8000),new_half(8000)])
        frames=[game.frame(),game.step({0:dict(action=["buy","awp"])})]
        for _ in range(BUY_TICKS-1):
            frames.append(game.step({}))
        for op in ("knife","switch","switch","wait","wait","wait","wait","switch","switch"):
            frames.append(game.step({0:dict(action=[op])}))
        self.assertEqual([f["kit"][0][1] for f in frames[-9:]],["awp"]*8+["pistol"])
        self.assertEqual(game.units[0]["primary"],"awp")
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"native"))
        try:
            from record_demo import stage_round
        finally:
            sys.path.pop(0)
        row=dict(header=game.header(),frames=frames,round_score=[0,0],reason="test")
        clip,_,_=stage_round(dict(teams=["T","CT"],rounds=[row]),1,0,None,{},source_frames=frames)
        self.assertEqual([f["guns"][0] for f in clip[-9:]],["weapon_knife"]+["weapon_awp"]*7+["weapon_glock"])

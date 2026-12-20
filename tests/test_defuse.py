"""One interaction slot, from the referee through the native replay."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from game import DEFUSE_TICKS, KIT_DEFUSE_TICKS, PLANT_TICKS, Game
from map_dust2 import SITES, SPAWNS
from seats import SeatGame
from team_buy import BUY_TICKS

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "native"))
from record_demo import stage_round


class DefuseTest(unittest.TestCase):
    def setUp(self):
        g = self.g = SeatGame(10, 47)
        for _ in range(BUY_TICKS):
            g.step({})
        g.plant(g.units[g.c4_carrier], "A")
        for i in (5, 7, 9):
            g.units[i].update(pos=SITES["A"], defuse_kit=i == 9)
            g.coordinate(g.units[i])
        # Fix only the positions, so contact resolution cannot move a contender.
        movement = patch.object(g, "move_units", return_value=None)
        movement.start()
        self.addCleanup(movement.stop)
        self.frames = [g.frame()]

    def tick(self, *seats):
        f = self.g.step({i: dict(action=["use"]) for i in seats})
        self.frames.append(f)
        self.assertLessEqual(sum(p[3] > 0 for p in f["units"][5:]), 1)
        return [p[3] for p in f["units"][5:]]

    def test_map2_r2_no_parallel_bar_tap_or_bonus(self):
        # 42 observed decisions, with a second request from decision 18 on.
        # The final eight decisions are conditional on both continuing.
        g = self.g
        before = [g.units[i]["cash"] for i in (5, 9)]
        for i in range(42):
            progress = self.tick(5) if i < 17 else self.tick(5, 9)
        self.assertEqual(progress, [42, 0, 0, 0, 0])
        self.assertFalse(g.done)
        for _ in range(DEFUSE_TICKS - 42):
            self.tick(5, 9)
        self.assertEqual(g.winner, 1)
        self.assertFalse(g.done)
        self.assertEqual([g.units[i]["cash"] for i in (5, 9)], before)
        won_at = g.turn
        for _ in range(25):
            self.tick(5, 9)
        self.assertTrue(g.done)
        self.assertEqual(g.won_at, won_at)
        self.assertEqual([g.units[i]["cash"] - v for i,v in zip((5,9),before)], [3800,3500])
        starts = [s for f in self.frames for s in f["events"] if "开始拆包" in s]
        self.assertEqual(len(starts), 1)
        row = dict(header=g.header(), frames=self.frames, result=g.result(), reason=g.reason)
        data = json.loads(json.dumps(dict(teams=["A", "B"], rounds=[row])))
        clip = stage_round(data, 1, 0, None, {})[0]
        self.assertEqual(clip[0]["defuseTaps"], [[0,5]])
        self.assertEqual(clip[0]["bomb"]["defuser"], 5)
        self.assertEqual(clip[-1]["decisionTick"], (DEFUSE_TICKS*64+4)//5)
        self.assertEqual(clip[-1]["outroTicks"], 32)

    def test_replay_uses_real_gun_from_the_pickup_frame_onward(self):
        g = self.g
        victim = g.units[0]
        victim.update(pos=SITES["A"], primary="rifle", gun="rifle")
        victim["ammo"]["rifle"], victim["reserve"]["rifle"] = 9, 31
        g.coordinate(victim)
        g.take_damage(victim, 999)
        self.frames.append(g.step({5:dict(action=["pickup",1])}))
        self.frames.append(g.step({}))
        row = dict(header=g.header(), frames=self.frames)
        data = json.loads(json.dumps(dict(teams=["A","B"], rounds=[row])))
        clip = stage_round(data, 1, 0, None, {})[0]
        self.assertEqual(clip[0]["guns"][5], "weapon_usp_silencer")
        self.assertEqual(clip[1]["pickups"], [5])
        self.assertEqual(clip[1]["guns"][5], "weapon_ak47")
        self.assertNotIn("roundEnd", clip[-1])

    def test_defuser_dies_during_outro(self):
        g = self.g
        before = g.units[5]["cash"]
        for _ in range(DEFUSE_TICKS):
            self.tick(5)
        g.take_damage(g.units[5], 999)
        for _ in range(25):
            self.tick(9)
        self.assertTrue(g.done)
        self.assertEqual(g.result()["score"], [0, 1])
        self.assertEqual(g.units[5]["cash"]-before, 3800)
        self.assertEqual(g.c4_frame()["state"], "defused")
        self.assertEqual(g.units[9]["progress"], 0)

    def test_map2_r15_same_tick_takeover_after_elimination(self):
        for _ in range(3):
            self.tick(5)
        self.assertEqual(self.tick(5,7), [4,0,0,0,0])
        with patch.object(self.g, "resolve_fire", side_effect=lambda *_: self.g.units[5].update(hp=0)):
            self.assertEqual(self.tick(5,7), [0,0,1,0,0])
        self.assertEqual(self.tick(7), [0,0,2,0,0])
        with patch.object(self.g, "resolve_fire", side_effect=lambda *_: self.g.units[7].update(hp=0)):
            self.assertEqual(self.tick(7), [0]*5)

    def test_tie_release_and_incumbent(self):
        self.assertEqual(self.tick(9,5), [1,0,0,0,0])
        self.assertEqual(self.tick(9), [0,0,0,0,1])
        self.assertEqual(self.g.units[9]["use_ticks"], KIT_DEFUSE_TICKS)
        self.assertEqual(self.tick(5,9), [0,0,0,0,2])
        self.assertEqual(self.tick(), [0]*5)
        self.assertEqual(self.tick(5), [1,0,0,0,0])

    def test_out_of_range(self):
        self.tick(5)
        self.g.units[5]["pos"] = SPAWNS[1][0]
        self.assertEqual(self.tick(5,9), [0,0,0,0,1])

    def test_last_tick_counts(self):
        self.g.fuse = self.g.turn + KIT_DEFUSE_TICKS
        for _ in range(KIT_DEFUSE_TICKS):
            self.tick(9)
        self.assertEqual(self.g.winner, 1)

    def test_plant_cannot_share_the_completion_tick(self):
        g = Game(2,47)
        for i in (0,5,9):
            g.units[i]["pos"] = SITES["A"]
        for _ in range(PLANT_TICKS):
            g.step({0:{0:["use"]},1:{5:["use"],9:["use"]}})
        self.assertEqual((g.site, g.units[5]["progress"], g.units[9]["progress"]), ("A",0,0))

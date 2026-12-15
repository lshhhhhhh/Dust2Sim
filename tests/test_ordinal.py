"""End-to-end Dust2Sim checks, run from an unpacked ordinal build."""
import math
import unittest
from unittest.mock import patch
import cover
import pro_aim
from loadout import HIT_LOCATIONS
from locomotion import Rail
from league import bearing
from map_dust2 import XYZ
from seats import SeatGame
from team_buy import BUY_TICKS
from shot_profile import Sequence,adjust,profile,weights,tracking_gap

SPEC=pro_aim.PROFILE


def encounter():
    game=SeatGame(10,47)
    for _ in range(BUY_TICKS):
        game.step({})
    for seat,node in ((0,1053),(5,5183)):
        game.units[seat]["pos"]=node
        game.rails[seat]=Rail(node,node,0.,0.)
        game.coords[seat]=XYZ[node]
    u,v=game.units[0],game.units[5]
    u["yaw"]=bearing(1053,5183)
    return game,u,v


class OrdinalTests(unittest.TestCase):
    def test_history_crosses_tick_and_target_only_resets_tracking(self):
        s=Sequence(250)
        key=(0,"a")
        self.assertEqual(s.read(key,199,5),(1,1))
        s.commit(key,199,5)
        self.assertEqual(s.read(key,200,5),(2,2))
        s.commit(key,310,5)
        self.assertEqual(s.read(key,495,6),(3,1))
        s.commit(key,495,6)
        self.assertEqual(s.read(key,745,6),(4,2))
        self.assertEqual(s.read(key,746,6),(1,1))
        self.assertEqual(s.read((1,"a"),500,6),(1,1))
        self.assertEqual(s.read((0,"b"),500,6),(1,1))
        self.assertEqual(Sequence(250).read(key,500,6),(1,1))

    def test_profile_domain(self):
        for item in SPEC["profiles"]:
            values=[profile(SPEC,item,n,1200) for n in range(1,10)]
            self.assertEqual(len(set(values)),9)
            self.assertEqual(values[-1],profile(SPEC,item,42,1200))
            for hit,head in values:
                self.assertEqual(adjust(0.,hit),0.)
                self.assertEqual(adjust(1.,hit),1.)
                self.assertLess(adjust(.3,hit),adjust(.7,hit))
                self.assertTrue(0<adjust(.2,head)<1)
        self.assertEqual(profile(SPEC,"AWP",1,800),(0.,0.))
        self.assertEqual(profile(SPEC,"unknown",5,500),(0.,0.))
        self.assertNotEqual(profile(SPEC,"Glock-18",2,1000),profile(SPEC,"USP-S",2,1000))

    def test_body_mix_and_weight_sum(self):
        for w in HIT_LOCATIONS.values():
            for delta in (-.7,.3):
                changed=weights(w,delta)
                self.assertAlmostEqual(sum(changed.values()),sum(w.values()))
                self.assertAlmostEqual(changed[1]/sum(w.values()),adjust(w[1]/sum(w.values()),delta))
                self.assertEqual(list(w),list(changed))
                for g in w:
                    if g!=1:
                        self.assertAlmostEqual(w[g]/w[2],changed[g]/changed[2])

    def test_same_target_only(self):
        for enabled in (False,True):
            spec=dict(SPEC,tracking_enabled=enabled)
            self.assertEqual(tracking_gap(spec,"Glock-18",1,1400,0.),0.)
            self.assertEqual(tracking_gap(spec,"Glock-18",2,1400,0.),0.)
            self.assertEqual(tracking_gap(spec,"Glock-18",4,1400,12.),12.)
            self.assertEqual(tracking_gap(spec,"Glock-18",4,748,0.),0.)
            self.assertIsNone(tracking_gap(spec,"Glock-18",4,1400,None))
            self.assertEqual(tracking_gap(spec,"Glock-18",4,1400,0.)>0,enabled)

    def test_read_only_observation_and_no_ammo(self):
        game,u,v=encounter()
        with patch.object(game.rng,"random",return_value=.999999):
            seen=0
            for _ in range(10):
                frame=game.step({0:dict(action=["shoot",5])})
                self.assertFalse(any(shot[4] for shot in frame["shots"]))
                seen+=len(frame["shots"])
                if seen:
                    self.assertEqual(game.sequence.last[0,"pistol"][1],seen)
                else:
                    self.assertNotIn((0,"pistol"),game.sequence.last)
            self.assertGreater(seen,4)
        before=game.sequence.last.copy()
        state=game.rng.getstate()
        for _ in range(3):
            self.assertGreaterEqual(game.hit_chance(u,v),0.)
            self.assertEqual(game.observe(0)["me"]["steadiness"],u["steadiness"])
        self.assertEqual(state,game.rng.getstate())
        self.assertEqual(game.sequence.last,before)
        u["ammo"]["pistol"]=0
        frame=game.step({0:dict(action=["shoot",5])})
        self.assertFalse(frame["shots"])
        self.assertEqual(game.sequence.last,before)

    def test_body_and_head_share_same_index(self):
        game,u,v=encounter()
        t=game.turn*200
        key=(0,"pistol")
        game.shot_clock=t
        game.sequence.commit(key,t-150,9)
        game.last_fire[key]=t-150
        self.assertEqual(game.shot_state(u,v),(2,1))
        d=math.dist(game.coordinate(u)[:2],game.coordinate(v)[:2])*cover.SCALE
        hit,head=profile(SPEC,game.model_name(u),2,d)
        if not pro_aim.TIMING["apply_profile"]:
            hit=head=0.
        original=HIT_LOCATIONS["pistol"]
        with patch("pro_aim.probability",return_value=.37):
            self.assertAlmostEqual(game.body_chance(u,v,None),adjust(.37,hit))
            self.assertLessEqual(game.body_chance(u,v,None,ignore_smoke=True),.37)
            u["distracted_until"]=game.turn+1
            self.assertAlmostEqual(game.body_chance(u,v,None),.8*adjust(.37,hit))
        self.assertEqual(game.shot_locations(u,v),weights(original,head))
        self.assertIs(game.shot_locations(u,v,ignore_smoke=True),original)
        self.assertIs(game.shot_locations(u,game.units[1]),original)

    def test_preaim_still_matters(self):
        game,u,v=encounter()
        with patch.object(game,"shot_angles",return_value=("held_tracked",.1,.1)):
            p=game.hit_chance(u,v)
        with patch.object(game,"shot_angles",return_value=("unheld_new",12.,25.)):
            q=game.hit_chance(u,v)
        self.assertGreater(p,q)


if __name__=="__main__":
    unittest.main()

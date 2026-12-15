"""Behavioural tests for both experimental game builds."""
import copy
import math
import unittest
from unittest.mock import patch
from test_ordinal import encounter
from pro_aim import RECOVERY,ItemSequence,PROFILE
from loadout import WEAPONS,HIT_LOCATIONS
from shot_profile import profile,weights
from item_state import ZERO,advance,consume,Ledger,modifier,check
from locomotion import Rail
from map_dust2 import XYZ
import league


def retarget(node,first_gone=False):
    """A controlled simulated switch. Record all timestamps with results disabled."""
    game,u,v=encounter()
    game.units[6]["pos"]=node
    game.rails[6]=Rail(node,node,0.,0.)
    game.coords[6]=XYZ[node]
    assert game.sees_player(u,v) and game.sees_player(u,game.units[6])
    key=0,u["gun"]
    item=game.model_name(u)
    times=[]
    base=game.turn*league.TICK_MS
    with patch.object(game.rng,"random",return_value=.999999):
        for _ in range(5):
            now=game.turn*league.TICK_MS
            frame=game.step({0:dict(action=["shoot",5])})
            assert not any(s[4] for s in frame["shots"])
            times.extend(now+dt for dt in frame["shot_offsets_ms"])
        start=game.turn*league.TICK_MS
        initial=game.aim_clock.focus[0]
        _,last,after=game.sequence.ledger.records[key]
        assert initial.deadline==times[0] and last==times[-1]
        if first_gone:
            v["hp"]=0
        for _ in range(6):
            now=game.turn*league.TICK_MS
            frame=game.step({0:dict(action=["shoot",6])})
            if not frame["shots"]:
                continue
            stamp=now+frame["shot_offsets_ms"][0]
            focus=game.aim_clock.focus[0]
            assert frame["shots"][0][:2]==[0,6] and focus.cause=="switch"
            assert stamp==focus.deadline and stamp==game.sequence.ledger.records[key][1]
            carried=advance(RECOVERY["items"][item],after,stamp-last)
            assert game.sequence.ledger.records[key][2]==consume(carried)
            return dict(item=item,initial=times[0]-base,actions=[t-base for t in times],
                        switch=start-base,gap=focus.gap,distance=focus.distance,
                        wait=stamp-start,elapsed=stamp-last,after=after,before=carried)
    raise AssertionError("No second contact")


class RecoveryTest(unittest.TestCase):
    def test_switch_deadline_and_item_are_concurrent(self):
        near,wide=[retarget(k) for k in (5184,10111)]
        for node,stats in zip((5184,10111),(near,wide)):
            self.assertEqual(stats,retarget(node,first_gone=True))
            self.assertGreater(stats["elapsed"],250)
            self.assertGreater(min(stats["before"]),0.)
        self.assertEqual(near["actions"],wide["actions"])
        self.assertLess(near["wait"],wide["wait"])
        for v,w in zip(near["before"],wide["before"]):
            self.assertGreater(v,w)

    def test_no_opponent_reset_and_no_recharge_twice(self):
        s=ItemSequence(250)
        for when in (0,100,200,300):
            s.commit((0,"rifle"),when,5)
        name=WEAPONS["rifle"].names[0]
        before=s.ledger.read((0,"rifle"),name,625)
        self.assertEqual(s.read((0,"rifle"),625,6),(1,1))
        self.assertGreater(before[0],0.)
        self.assertGreater(before[1],0.)
        self.assertEqual(before,advance(RECOVERY["items"][name],(4.,s.ledger.records[0,"rifle"][2][1]),325))
        s.commit((0,"rifle"),625,6)
        self.assertEqual(s.ledger.records[0,"rifle"][2],consume(before))

    def test_independent_seats_and_slots(self):
        bank=Ledger(RECOVERY)
        bank.commit((0,"a"),"Glock-18",27)
        for key in ((1,"a"),(0,"b")):
            self.assertEqual(bank.read(key,"Glock-18",50),ZERO)
        self.assertEqual(bank.read((0,"a"),"USP-S",50),ZERO)
        self.assertEqual(bank.read((0,"a"),"Glock-18",10000),ZERO)
        with self.assertRaises(ValueError):
            bank.read((0,"a"),"Glock-18",26)
        self.assertEqual(Ledger(RECOVERY).read((0,"a"),"Glock-18",28),ZERO)
        bank.commit((1,"a"),"AWP",30)
        self.assertNotIn((1,"a"),bank.records)

    def test_elapsed_clock_continuous_across_old_threshold(self):
        for name,item in RECOVERY["items"].items():
            at=lambda ms:advance(item,(7.2,2.4),ms)
            values=[at(t) for t in range(0,1250,5)]
            for a,b in zip(values,values[1:]):
                self.assertGreaterEqual(a[0],b[0])
                self.assertGreaterEqual(a[1],b[1])
                self.assertGreaterEqual(min(b),0.)
            for axis in range(2):
                self.assertAlmostEqual(at(250-.000001)[axis],at(250+.000001)[axis],places=6)
                self.assertGreater(at(270)[axis],0.)
            self.assertEqual(at(0),(7.2,2.4))
            self.assertEqual(at(20000),ZERO)
            a=modifier(RECOVERY["model"],name,at(250-.000001),750.)
            b=modifier(RECOVERY["model"],name,at(250+.000001),750.)
            self.assertLess(math.dist(a,b),1.e-6)

    def test_nominal_clock_matches_compatibility_table(self):
        for gun in WEAPONS.values():
            for side,name in enumerate(gun.names):
                if name=="AWP":
                    self.assertEqual(modifier(RECOVERY["model"],name,ZERO,1000),(0.,0.))
                    continue
                bank=Ledger(RECOVERY)
                for i in range(9):
                    t=i*gun.cycle_ms[side]
                    live=bank.read(0,name,t)
                    for d in (80.,748.,2500.):
                        self.assertEqual(profile(PROFILE,name,i+1,d),modifier(RECOVERY["model"],name,live,d))
                    bank.commit(0,name,t)

    def test_ledger_ignores_queries_and_cancellations(self):
        game,u,v=encounter()
        bank=game.sequence.ledger
        self.assertFalse(bank.records)
        with patch.object(game.rng,"random",return_value=.999999):
            for _ in range(6):
                game.step({0:dict(action=["shoot",5])})
        self.assertTrue(bank.records)
        old=copy.deepcopy(bank.records)
        for _ in range(2):
            game.hit_chance(u,v)
            game.observe(0)
            game.shot_locations(u,v)
        self.assertEqual(old,bank.records)
        u["ammo"]["pistol"]=0
        game.step({0:dict(action=["shoot",5])})
        self.assertEqual(old,bank.records)

    def test_head_and_hit_read_same_live_state_after_pause(self):
        game,u,v=encounter()
        when=game.turn*200
        game.shot_clock=when
        for dt in (795,645,495,345):
            game.sequence.commit((0,"pistol"),when-dt,7)
        game.last_fire[0,"pistol"]=when-345
        self.assertEqual(game.shot_state(u,v),(1,1))
        self.assertGreater(game.recovery_state(u)[0],0.)
        name=game.model_name(u)
        d=math.dist(game.coordinate(u)[:2],game.coordinate(v)[:2])*4.4
        offset=modifier(RECOVERY["model"],name,game.recovery_state(u),d)
        self.assertNotEqual(offset,profile(PROFILE,name,1,d))
        with patch("pro_aim.probability",return_value=.5):
            self.assertAlmostEqual(game.body_chance(u,v,None),1/(1+math.exp(-offset[0])))
        self.assertEqual(game.shot_locations(u,v),weights(HIT_LOCATIONS["pistol"],offset[1]))

    def test_reject_invalid_artifact(self):
        names=RECOVERY["items"].keys()
        for bad in (-.1,0.,math.inf,math.nan):
            malformed=copy.deepcopy(RECOVERY)
            malformed["items"]["MP9"]["rates"][0]=bad
            with self.assertRaises(ValueError):
                check(malformed,names)
        wrong=copy.deepcopy(RECOVERY)
        wrong["model"]["weights"]["MP9"].pop()
        with self.assertRaises(ValueError):
            check(wrong,names)


if __name__=="__main__":
    unittest.main()

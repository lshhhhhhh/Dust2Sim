"""Regression tests for the game-side tracking state. Run inside the local test builds."""
import math
import unittest
from unittest.mock import patch
from collections import deque
from test_ordinal import encounter
from pro_aim import TRACKER,TIMING
from tracking import distribution
from tracking_state import Tracker,displacement


def samples(last=1000,dx=1.):
    out=deque()
    for t in range(0,last+1,25):
        p=((0,0,0),0,True,False)
        q=((100,t/100*dx,0),0,True,False)
        out.append((t,[p,q,q],()))
    return out


def fire(state,t,b=1,gun="x",number=2,done=True):
    state.start()
    value=state.values(samples(),t,0,b,gun,number,900,[3.])
    state.finish(0,done)
    return value


class ErrorTests(unittest.TestCase):
    def test_wrapped_geometry_and_missing(self):
        self.assertIsNone(displacement(samples(),25,0,1,100))
        self.assertEqual(displacement(samples(dx=0),500,0,1,100),0.)
        self.assertAlmostEqual(displacement(samples(dx=-1),500,0,1,100),
                               -displacement(samples(),500,0,1,100))
        self.assertLess(displacement(samples(),500,0,1,100),0.)
        self.assertAlmostEqual(displacement(samples(last=500),500,0,1,100),
                               displacement(samples(),500,0,1,100))

    def test_replay_seed_and_cancel(self):
        a,b=Tracker(TRACKER,90),Tracker(TRACKER,90)
        fire(a,250,done=False)
        self.assertFalse(a.last)
        for t in (260,390,490):
            self.assertEqual(fire(a,t),fire(b,t))
        self.assertEqual(a.last,b.last)

    def test_preview_does_not_sample(self):
        state=Tracker(TRACKER,1)
        self.assertEqual(state.values(samples(),250,0,1,"x",2,900,[3.]),[3.])
        self.assertFalse(state.random)
        self.assertFalse(state.last)

    def test_target_item_gap_and_sequence(self):
        for changed in (dict(b=2),dict(gun="other"),dict(number=1)):
            state=Tracker(TRACKER,41)
            fire(state,250)
            fire(state,350,**changed)
            self.assertFalse(state.last[0][-1])
        state=Tracker(TRACKER,41)
        fire(state,250)
        fire(state,500)
        self.assertTrue(state.last[0][-1])
        fire(state,751)
        self.assertFalse(state.last[0][-1])
        state.start()
        state.finish(0,True)
        self.assertNotIn(0,state.last)

    def test_symmetry_and_history(self):
        a=distribution(TRACKER,4,750,2.,(10.,-4.))
        b=distribution(TRACKER,4,750,-2.,(-10.,4.))
        self.assertEqual(len(a),20)
        self.assertEqual(a,sorted(a))
        self.assertEqual(a,[-x for x in reversed(b)])
        if TRACKER["mode"]=="history":
            self.assertNotEqual(a,b)
        else:
            self.assertEqual(a,b)

    def test_game_stores_only_completed_actions(self):
        g,u,v=encounter()
        self.assertFalse(g.tracker.last)
        for i in range(10):
            g.observe(0)
            g.hit_chance(u,v)
        self.assertFalse(g.tracker.random)
        self.assertFalse(g._aim_stream)
        with patch("aim_ray.path", return_value=[]):
            for _ in range(5):
                g.step({0:dict(action=["shoot",5])})
        self.assertEqual(g._aim_last[0][0],5)
        self.assertEqual(g._aim_last[0][2],g.last_fire[0,"pistol"])
        before=g._aim_last.copy()
        seed=g._aim_stream[0].getstate()
        g.observe(0)
        g.hit_chance(u,v)
        self.assertEqual(before,g._aim_last)
        self.assertEqual(seed,g._aim_stream[0].getstate())
        self.assertEqual(TIMING["model"],"interaction")

"""Dedicated server tagging, including live seat movement and repeated hits."""
import math
import unittest
from unittest.mock import patch

import tagging
from cs2_map import XYZ, SCALE
from game import TICK_MS
from loadout import issue_ammo
from locomotion import Rail
from test_ordinal import encounter


class TaggingTests(unittest.TestCase):
    def test_measured_velocity_curves(self):
        # (shooter's weapon, target's full speed, first reduced speed)
        for gun,limit,first in [("rifle",215,50.64),("rifle",250,79.11),
                                ("pistol",215,64.02),("deagle",215,50.64),
                                ("smg",215,41.24),("awp",215,44.06)]:
            with self.subTest(gun=gun,limit=limit):
                tag=tagging.hit(None,0,gun,limit)
                self.assertAlmostEqual(tagging.ratio(tag,31.25)*limit,first,delta=.01)
                self.assertEqual(tagging.ratio(tag,2200),1.)
        tag=tagging.hit(None,0,"rifle",215)
        self.assertAlmostEqual(tagging.ratio(tag,312.5)*215,81.34,delta=.01)
        self.assertAlmostEqual(tagging.ratio(tag,1000)*215,140.4695,delta=.01)

    def test_burst_floor_and_partial_recovery(self):
        tag=tagging.hit(None,0,"rifle",215)
        for interval,expected in [(9,41.24),(65,41.24),(90,42.84),(105,48.77),(118,50.64)]:
            again=tagging.hit(tag,interval*1000/64,"rifle",215)
            self.assertAlmostEqual(again.minimum*215,expected,delta=.06)
        for n in range(1,20):
            tag=tagging.hit(tag,100*n,"rifle",215)
            self.assertAlmostEqual(tag.minimum*215,41.24,delta=.01)

    def test_only_a_real_hit_schedules_a_slowdown(self):
        for roll in [0.,1.]:
            g,u,v=encounter()
            u.update(gun="rifle",primary="rifle")
            issue_ammo(u)
            g.prepare_actions({},[])
            g.shot_clock=g.turn*TICK_MS+183
            damage={}
            with patch("aim_ray.path", return_value=[] if roll else [(v,2)]):
                self.assertTrue(g.fire_bullet(u,v,damage))
            g.resolve_damage(damage)
            self.assertEqual(bool(g.pending_tags),roll==0.)
            if roll==0.:
                self.assertEqual(g.pending_tags[0],(g.shot_clock,5,"rifle",240))

    @staticmethod
    def move(kind, action="move", offset=0):
        g,_,u=encounter()
        # CT carrying a picked-up AK, already at cruising speed on a flat edge.
        speed=215 if action=="move" else 111.8
        u.update(pos=680,gun="rifle",primary="rifle",primary_side=0,speed_ups=speed)
        issue_ammo(u)
        g.rails[5]=Rail(680,3316,0.,speed)
        g.coords[5]=XYZ[680]
        g.shot_clock=g.turn*TICK_MS+offset
        if kind:
            g.apply_combat_damage(u,{(0,kind):10})
        frame=g.step({5:{"action":[action,3316]}})
        return g,frame,math.dist(g.coords[5],XYZ[680])*SCALE

    def test_ground_motion_and_replay(self):
        base,plain,dry=self.move(None)
        self.assertAlmostEqual(dry,43.,delta=.01)
        for kind in ["fire","he"]:
            g,f,d=self.move(kind)
            self.assertEqual(f["ground_steps"],plain["ground_steps"])
            self.assertEqual(d,dry)
        g,f,d=self.move("rifle")
        self.assertEqual(f["ground_steps"][0],plain["ground_steps"][0])
        self.assertAlmostEqual(d,15.966,delta=.30)
        self.assertAlmostEqual(g.units[5]["speed_ups"],71.67,delta=.01)
        self.assertAlmostEqual(g.units[5]["speed"],71.67/215,delta=.001)
        walking,_,w=self.move("rifle","walk")
        self.assertAlmostEqual(w,d*.52,delta=.01)
        self.assertNotIn(5,walking.footstep_nodes)
        self.assertAlmostEqual(walking.units[5]["speed_ups"],71.67*.52,delta=.01)

    def test_boundary_hit_does_not_rewrite_the_preceding_move(self):
        g,_,distance=self.move("rifle",offset=198)
        self.assertAlmostEqual(distance,43.,delta=.01)
        g.step({5:{"action":["move",3316]}})
        self.assertIn(5,g.tags)
        for _ in range(10):
            g.step({})
        self.assertFalse(g.tags or g.pending_tags)
        self.assertEqual(g.units[5]["speed_ups"],0)


if __name__=="__main__":
    unittest.main()

"""Live directional fire and its read-only contact estimate, Dust II."""
import math
import unittest
from unittest.mock import patch

import aim_ray
import cover
import league
import pro_aim
import target_clock
from loadout import bullet_damage
from seats import SeatGame


def lane(gun="rifle", side=0, seed=47):
    game = SeatGame(10,seed)
    for _ in range(league.BUY_TICKS):
        game.step({})
    u,v = game.units[1],game.units[7]
    for q in game.units:
        if q is not u and q is not v:
            q["hp"]=0
            continue
        q.update(pos=1076 if q is u else 786,hp=100,armor=100,helmet=gun!="pistol",
                 speed=0.,speed_ups=0.,steadiness=100)
        game.coordinate(q)
    # Original CT position on the edge, not the centre of navigation cell 786.
    game.coords[7]=(306.94865375690705,473.58440657747934,-8.860798197983348)
    for actor,other in ((u,v),(v,u)):
        actor["yaw"]=game.point_heading(actor,game.coordinate(other))
    game.prepare_actions({},[])
    u.update(gun=gun,primary_side=side,secondary_side=side)
    return game,u,v


class VisualRayTests(unittest.TestCase):
    def test_lower_contact_and_live_first_shots(self):
        for gun,side in (("pistol",0),("pistol",1),("rifle",0),("rifle",1),
                         ("smg",0),("smg",1),("deagle",0),("awp",1)):
            with self.subTest(gun=gun,side=side):
                g,u,v=lane(gun,side)
                d=math.dist(g.coordinate(u)[:2],g.coordinate(v)[:2])*cover.SCALE
                self.assertAlmostEqual(d,494.07,delta=.02)
                self.assertEqual(len(g.player_points(u,v)),1)
                delay=target_clock.delay(pro_aim.TIMING,0.,d,gun)
                hits=0
                groups=set()
                count=800
                for i in range(count):
                    now=20000+10000*i
                    g.turn=now//200
                    g.shot_clock=now
                    u["ammo"][gun]=1
                    v.update(hp=100,armor=100)
                    g.aim_clock.focus[1]=target_clock.Focus(7,now-delay,0.,d,now,now,"fresh",gun=gun)
                    if i==0:
                        contact=next(c for c in g.observe(1)["contacts"] if c["id"]==7)
                        self.assertEqual(contact["exposure"],25)
                        pct=contact["hit_pct"]
                        self.assertEqual(pct,round(100*g.hit_chance(u,v)))
                    damage={}
                    self.assertTrue(g.fire_bullet(u,v,damage))
                    ray=aim_ray.path(g,u,g.shot_points[-1])
                    self.assertEqual(g.shot_hitgroups[-1],ray[0][1] if ray else None)
                    self.assertEqual(bool(ray),bool(damage))
                    if ray:
                        groups.add(ray[0][1])
                        hits+=1
                self.assertAlmostEqual(hits/count,pct/100,delta=.10)
                if gun=="rifle" or (gun=="pistol" and not side):
                    self.assertGreater(hits/count,.45)
                    self.assertIn(1,groups)
                    self.assertGreater(len(groups),1)

    def test_preview_never_advances_rng_or_changes_the_burst(self):
        def play(preview):
            g,u,v=lane()
            u["ammo"]["rifle"]=12
            g.turn=10
            for i in range(12):
                g.shot_clock=2000+100*i
                if preview:
                    before=g._aim_last.copy()
                    for _ in range(2):
                        g.observe(1)
                        g.hit_chance(u,v)
                    self.assertEqual(before,g._aim_last)
                self.assertTrue(g.fire_bullet(u,v,{}))
                self.assertEqual(g._aim_last[1][:3],(7,0,g.shot_clock))
            rng=g._aim_stream[1].getstate()
            self.assertFalse(g.fire_bullet(u,v,{}))
            self.assertEqual(rng,g._aim_stream[1].getstate())
            return g.shot_points,g.shot_hitgroups,rng
        self.assertEqual(play(False),play(True))

    def test_blocked_limb_cannot_send_a_nonexistent_core_to_the_mesh(self):
        g,u,v=lane()
        start=cover.eye(g.coordinate(u))
        x,y,z=g.coordinate(v)
        def blocked(a,b):
            self.assertLess(math.dist(a,b)*cover.SCALE,600)
            return False
        with patch("cover.clear",side_effect=blocked) as check:
            for i in range(-15,16):
                for h in range(0,75,2):
                    p=(x,y+i/cover.SCALE,z+h/cover.SCALE)
                    self.assertEqual(aim_ray.path(g,u,p),[])
            self.assertGreater(check.call_count,0)

    def test_neck_is_independent_and_uses_chest_damage(self):
        for armor,helmet in ((0,False),(100,False),(100,True)):
            def loss(group):
                return bullet_damage("rifle",0,group,494.,armor,helmet)
            self.assertEqual(loss(8),loss(2))
            self.assertLess(loss(8)[0],loss(1)[0])

    def test_flash_recovery_uses_separate_fit(self):
        g,u,v=lane()
        u["ammo"]["rifle"]=1
        u["blind_until"]=g.turn-1
        u["flash_fade_until"]=g.turn+1
        with patch("aim_ray.fire",side_effect=AssertionError("unexpected visual fit")):
            self.assertAlmostEqual(g.hit_chance(u,v),g.body_chance(u,v,None))
            self.assertTrue(g.fire_bullet(u,v,{}))
            self.assertFalse(g._aim_stream)

"""Live directional fire and its read-only contact estimate, Dust II."""
import math
from itertools import cycle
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
    def test_gaussian_uses_both_axes_and_preserves_the_cross_term(self):
        g,u,v = lane()
        g.shot_clock = 20000
        # Probe a circle in standard-normal space with a fixed unlinked shot.
        # Four spread draws must still be consumed on the native path.
        def offset(r,theta):
            values = iter([-math.expm1(-.5*r*r),theta,0.,0.,0.,0.])
            class Stream:
                random = staticmethod(values.__next__)
            g._aim_stream[1] = Stream()
            aim_ray.native_aim(g,u,v)
            self.assertIsNone(next(values,None))
            return g._aim_last[1][3:5]
        x,z = offset(0.,0.)
        x1,z1 = offset(1.,0.)
        x2,z2 = offset(1.,.25)
        x3,z3 = offset(2.,.5)
        self.assertGreater(x1,x)
        self.assertAlmostEqual(x2,x)
        self.assertGreater(z2,z)
        self.assertLess(z1,z)  # Rifle first-shot covariance is negative.
        self.assertAlmostEqual(x3-x,-2.*(x1-x))
        self.assertAlmostEqual(z3-z,-2.*(z1-z))

    def test_native_and_referee_share_pre_spread_tracking(self):
        for side in (0, 1):
            a,u,v = lane(side=side)
            b,s,t = lane(side=side)
            different = reduced = 0
            for i in range(600):
                now = 20000 + i//10 * 2000 + i%10 * 100
                for g in (a,b):
                    g.shot_clock = now
                    g.turn = now//200
                # Only the referee applies the two weapon scatter disks.
                end = aim_ray.fire(a,u,v)
                crosshair, raw = aim_ray.native_aim(b,s,t)
                self.assertEqual(a._aim_last, b._aim_last)
                different += end != crosshair
                z = a._aim_last[1][4]
                if i%10 == 0 or raw <= 0:
                    self.assertEqual(raw, z)
                if z != raw:
                    self.assertLess(z, raw)
                    reduced += 1
                if i%10:
                    self.assertLessEqual(z, 15.23)
                for g in (a,b):
                    g.sequence.commit((1,"rifle"),now,7,g.model_name(g.units[1]))
            self.assertGreater(reduced, 0)
            self.assertGreater(different, 0)
            self.assertEqual(a._aim_stream[1].getstate(),b._aim_stream[1].getstate())

    def test_only_linked_rifles_limit_upward_errors(self):
        # Inject an extreme residual, not a hit or a target point. Cover the
        # same-target clock boundary independently of the weapon burst clock.
        class Extreme:
            def __init__(self):
                self.random = cycle((1.-2.**-53,.25,0.,0.,0.,0.)).__next__
        for gun,side in (("rifle",0),("rifle",1),("pistol",0),("smg",0),("awp",1)):
            g,u,v = lane(gun,side)
            g._aim_stream[1] = Extreme()
            g.shot_clock = 20000
            aim_ray.native_aim(g,u,v)
            old = g._aim_last[1]
            key = (1,gun)
            g.sequence.commit(key,20000,7,g.model_name(u))
            for gap,other in ((100,7),(100,8),(250,7),(251,7)):
                g.shot_clock = 20000 + gap
                # A previous upward miss plus an extreme vertical draw must
                # still exercise the limiter after robust scale calibration.
                g._aim_last[1] = (other, old[1], 20000, 0., 12., 0.)
                _,raw = aim_ray.native_aim(g,u,v)
                z = g._aim_last[1][4]
                if gun=="rifle" and gap<=250 and other==7:
                    self.assertGreater(raw,50.)
                    self.assertLessEqual(z,15.23)
                else:
                    self.assertEqual(z,raw)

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

    def test_first_visible_tick_uses_normal_ray_even_with_legacy_fade(self):
        g,u,v=lane()
        u["ammo"]["rifle"]=1
        u["blind_until"]=g.turn
        # An old snapshot may still carry the former visual fade deadline.
        clean=g.hit_chance(u,v)
        fallback=g.body_chance(u,v,50)
        u["flash_fade_until"]=g.turn+16
        self.assertAlmostEqual(g.body_chance(u,v,50),fallback)
        with patch("aim_ray.fire",wraps=aim_ray.fire) as fire, \
             patch("pro_aim.probability",side_effect=AssertionError("unexpected second fit")):
            self.assertEqual(g.hit_chance(u,v),clean)
            self.assertTrue(g.fire_bullet(u,v,{}))
            fire.assert_called_once_with(g,u,v)

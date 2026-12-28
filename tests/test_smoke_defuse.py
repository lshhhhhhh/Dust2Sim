"""A defuse tap is a fixed sound position, even when its owner is hidden."""
import math
import unittest
from unittest.mock import patch

import cover
import league
from bodies import bullet_entry, box_entry
from game import SMOKE_TICKS
from league import DEFUSE_SOUND_TICKS, SCALE, bearing, smoke_sound_chance
from locomotion import Rail
from map_dust2 import SITES, XYZ
from seats import SeatGame
from team_buy import BUY_TICKS


SHOOTER, MIDDLE, SITE = 1623, 9698, SITES["B"]


def place(game, seat, node):
    game.units[seat]["pos"] = node
    game.rails[seat] = Rail(node, node, 0., 0.)
    game.coords[seat] = XYZ[node]


def defuse(cloud=None, weapon="rifle"):
    game = SeatGame(10, 47)
    for _ in range(BUY_TICKS):
        game.step({})
    game.plant(game.units[game.c4_carrier], "B")
    place(game, 0, SHOOTER)
    place(game, 5, SITE)
    u, v = game.units[0], game.units[5]
    u.update(gun=weapon, yaw=bearing(SHOOTER, SITE))
    u["ammo"][weapon] = 5
    if cloud is not None:
        game.smoke[cloud] = game.turn + 90
    game.step({5: dict(action=["use"])})
    return game, u, v


def contact(game):
    return next((c for c in game.observe(0)["contacts"] if c["id"] == 5), None)


class SmokeDefuseTests(unittest.TestCase):
    def test_linear_rule_in_cs_units(self):
        for d, expected in [(0,25),(100,22.5),(200,20),(400,15),(600,10),(800,5),(950,5)]:
            self.assertAlmostEqual(smoke_sound_chance(d)*100, expected)
        board = defuse(SITE)[0].header()["hearing"]
        self.assertEqual(board["smoke_spread"],"sound_spray_v2")
        self.assertEqual(board["smoke_hit_pct"],"legacy_distance_hint")
        self.assertEqual(board["defuse_sound_ticks"], 20)
        self.assertEqual(board["smoke_hit_cap_pct"], 25)
        self.assertEqual(board["smoke_hit_floor_pct"], 5)
        self.assertEqual(board["smoke_hit_range_cs"], 800)

    def test_sound_hint_never_rolls_a_hit_or_changes_the_real_ray(self):
        for cloud in (SHOOTER, MIDDLE, SITE):
            for gun in ("pistol", "deagle", "smg", "rifle", "awp"):
                with self.subTest(cloud=cloud, gun=gun):
                    results = []
                    for hint in (0., 1.):
                        g,u,v = defuse(cloud,gun)
                        state = g.rng.getstate()
                        c = contact(g)
                        self.assertEqual((c["source"],c["exposure"]),("defuse_sound",0))
                        self.assertEqual(c["hit_pct"],g.heard_defuses(u)[0]["hit_pct"])
                        self.assertEqual(g.rng.getstate(),state)
                        self.assertFalse(g.sound_sprays)
                        with patch.object(league,"smoke_sound_chance",return_value=hint), \
                             patch.object(type(g),"_body_chance",side_effect=AssertionError("visual reroll")), \
                             patch.object(g.rng,"random",side_effect=AssertionError("hit lottery")):
                            f=g.step({0:dict(action=["shoot",5]),5:dict(action=["use"])})
                        self.assertTrue(f["shots"])
                        self.assertEqual(len(f["smoke_axes"]),len(f["shots"]))
                        self.assertLess(u["ammo"][gun],5)
                        results.append((f["shot_points"],f["smoke_axes"],f["shots"],v["hp"]))
                    self.assertEqual(*results)

    def test_visible_shoulder_uses_visual_aim_even_during_tap(self):
        # This cloud covers the tap, but one of the four samples is visible.
        g, u, v = defuse(1811)
        self.assertEqual(len(g.player_points(u, v)), 1)
        self.assertGreater(g.heard_defuses(u)[0]["hit_pct"], 1)
        exposed = contact(g)
        self.assertNotIn("source", exposed)
        self.assertEqual(exposed["exposure"], 25)
        self.assertGreater(exposed["hit_pct"], 1)
        self.assertEqual(set(g.visual_profile(u,v)[0]),{5})
        g.defuse_sounds[0].clear()
        self.assertEqual(contact(g), exposed)
        g.smoke.clear()
        self.assertEqual(len(g.visual_profile(u,v)[0]),7)

    def test_visual_penetration_follows_one_ray(self):
        g,u,v = defuse()
        place(g,6,1828)
        g.units[6]["hp"] = v["hp"] = 1
        u["ammo"]["rifle"] = 1
        # At 55 units above the feet, this ray intersects the front head and rear chest.
        chest = (*g.coordinate(v)[:2], g.coordinate(v)[2]+55/SCALE)
        with patch("aim_ray.fire",return_value=chest) as choose:
            f = g.step({0:dict(action=["shoot",5])})
        choose.assert_called_once_with(g,u,v)
        self.assertEqual(f["shot_points"],[chest])
        self.assertEqual([(p["target"],p["hitgroup"]) for p in f["penetrations"][0]["hits"]],
                         [(6,1),(5,2)])
        self.assertEqual([(k["victim"],k["headshot"]) for k in f["killfeed"]],[(6,True),(5,False)])

    def test_smoke_changes_after_sound_and_does_not_extend_it(self):
        g, u, v = defuse()
        clear = contact(g)
        self.assertNotIn("source", clear)
        self.assertGreater(clear["hit_pct"], 1)
        g.smoke[MIDDLE] = g.turn + 90
        self.assertEqual(contact(g)["source"], "defuse_sound")
        self.assertLess(contact(g)["hit_pct"], clear["hit_pct"])
        # A cloud still exists after its opaque volume has disappeared.
        g.smoke[MIDDLE] = g.turn + SMOKE_TICKS - 105
        self.assertEqual(contact(g), clear)
        g.smoke[MIDDLE] = g.turn + 90
        for _ in range(DEFUSE_SOUND_TICKS):
            g.step({5: dict(action=["use"])})
        self.assertEqual(g.heard_defuses(u), [])
        self.assertIsNone(contact(g))
        self.assertFalse(g.step({0: dict(action=["shoot", 5])})["shots"])

    def test_sound_ray_uses_the_same_spread_with_a_visible_body_in_front(self):
        g,u,v=defuse(SITE)
        control,_,_=defuse(SITE)
        place(g,6,1828)
        self.assertTrue(g.sees_player(u,g.units[6]))
        self.assertEqual([p["id"] for p in g.shot_line(u,v,sound_node=SITE)], [6,5])
        u["ammo"]["rifle"]=control.units[0]["ammo"]["rifle"]=1
        f=g.step({0:dict(action=["shoot",5])})
        clear=control.step({0:dict(action=["shoot",5])})
        self.assertEqual(f["shot_points"],clear["shot_points"])
        self.assertEqual(f["smoke_axes"],clear["smoke_axes"])
        self.assertEqual(g.units[6]["hp"]<100, f["shots"][0][4] and f["shots"][0][1]==6)

    def test_individual_parts_survive_penetration_and_killfeed(self):
        g,u,v=defuse(SITE)
        place(g,6,1828)
        g.units[6]["hp"]=v["hp"]=1
        x,y,h=XYZ[SITE]
        end=(x,y,h+45/SCALE)
        with patch.object(league,"smoke_shot_point",return_value=(end,end)):
            f=g.step({0:dict(action=["shoot",5])})
        self.assertEqual(f["shot_hitgroups"],[1])
        self.assertEqual([(a["target"],a["hitgroup"]) for a in f["penetrations"][0]["hits"]],[(6,1),(5,2)])
        self.assertEqual([(k["victim"],k["headshot"]) for k in f["killfeed"]],[(6,True),(5,False)])

    def test_missed_tap_can_still_hit_a_bystander(self):
        g,u,v=defuse(SITE)
        place(g,1,1828)
        u["ammo"]["rifle"]=1
        x,y,h=XYZ[SITE]
        end=(x+20/SCALE,y,h+35/SCALE)
        with patch.object(league,"smoke_shot_point",return_value=(end,end)):
            f=g.step({0:dict(action=["shoot",5])})
        self.assertEqual(v["hp"],100)
        self.assertEqual(f["shots"][0][1],1)
        self.assertLess(g.units[1]["hp"],100)
        self.assertEqual(f["friendly_fire"][0]["aimed_at"],5)

    def test_sound_stays_at_tap_when_ct_moves(self):
        g, u, v = defuse(SHOOTER)
        before = g.heard_defuses(u)
        place(g, 5, 1655)
        self.assertEqual(g.heard_defuses(u), before)
        self.assertEqual(g.shot_aim(u, v), SITE)
        self.assertEqual(g.shot_line(u, v, sound_node=SITE), [])
        with patch.object(g.rng, "random", return_value=0):
            frame = g.step({0: dict(action=["shoot", 5])})
        self.assertTrue(frame["shots"])
        self.assertEqual(v["hp"], 100)

    def test_magazine_only_on_request_and_no_tracking_after_a_feint(self):
        g, u, v = defuse(SHOOTER)
        u["ammo"]["rifle"] = 30
        place(g, 5, 1655)
        for _ in range(3):
            self.assertFalse(g.step({})["shots"])
        points = []
        with patch.object(g.rng, "random", return_value=0.):
            for _ in range(15):
                f = g.step({0: dict(action=["shoot", 5])})
                points.extend(f["shot_points"])
        self.assertEqual(len(points),30)
        self.assertEqual(u["ammo"]["rifle"],0)
        self.assertEqual(v["hp"],100)
        self.assertEqual(len(set(map(tuple,points))),30)
        self.assertEqual(len(g.sound_sprays),1)
        self.assertEqual(next(iter(g.sound_sprays.values())).count,30)
        self.assertTrue(all(math.isfinite(a) for p in points for a in p))

    def test_773_glancing_line_does_not_touch_the_standing_body(self):
        start=(0.,0.,60/SCALE)
        direction=league._ray(start,(-195.98/SCALE,-374.8511/SCALE,88/SCALE))
        feet=(0.,-32/SCALE,0.)
        self.assertIsNotNone(box_entry(start,direction,(-16/SCALE,-48/SCALE,0.),
                                        (16/SCALE,-16/SCALE,72/SCALE),math.inf))
        self.assertIsNone(bullet_entry(start,direction,feet))

    def test_first_shot_lateral_falloff_and_distance(self):
        from sound_spray import SoundSpray
        start=(0.,0.,60/SCALE)
        rates=[]
        for d in (100,400,800):
            tap=(d/SCALE,0.,0.)
            counts=[0,0,0]
            for seed in range(2000):
                spray=SoundSpray(seed,start,tap)
                axis,p=spray.shoot(start,"rifle",0,0,100)
                ray=league._ray(start,p)
                for j,offset in enumerate((0,24,64)):
                    body=(tap[0],offset/SCALE,0.)
                    counts[j]+=int(bullet_entry(start,ray,body) is not None)
            self.assertGreater(counts[0],counts[1])
            self.assertGreater(counts[1],counts[2])
            rates.append(counts[0])
        self.assertGreater(rates[0],rates[1])
        self.assertGreater(rates[1],rates[2])

    def test_motion_is_continuous_and_recovery_does_not_reset_the_tap(self):
        from sound_spray import SoundSpray, weapon_profile
        from spray_profile import TRACKS, PULL
        from statistics import median
        start,tap=(0.,0.,60/SCALE),(400/SCALE,0.,0.)
        # A 100 ms interval, even across a splice, cannot move the hand
        # faster than the steepest recorded stroke. The axis also includes
        # the uncorrected portion of the change in horizontal recoil.
        sweep_limit=max(100*abs(x)/dt for track in TRACKS for dt,x,_ in track)
        recoil=[weapon_profile("rifle",0,i)[0] for i in range(20)]
        delta=[]
        for seed in range(128):
            spray=SoundSpray(seed,start,tap)
            fixed=spray.anchor
            seq=[spray.shoot(start,"rifle",0,100*i,100,i) for i in range(20)]
            angles=[math.degrees(math.atan2(a[1],a[0])) for a,_ in seq]
            for i,(x,y) in enumerate(zip(angles,angles[1:])):
                rest=(1-PULL[0])*(recoil[i+1]-recoil[i])
                self.assertLessEqual(abs(y-x+rest),sweep_limit+1e-8)
                delta.append(abs(y-x))
            self.assertTrue(all(a!=b for a,b in seq))
            axis,_=spray.shoot(start,"rifle",0,3000,100,0)
            self.assertEqual(axis,seq[0][0])
            self.assertEqual(fixed,spray.anchor)
        self.assertTrue(.1<median(delta)<1.8)

    def test_a_feint_never_modifies_pre_spread_aim_or_rays(self):
        pairs=[]
        for moved in (False,True):
            g,u,v=defuse(SHOOTER)
            if moved:
                place(g,5,1655)
            f=g.step({0:dict(action=["shoot",5])})
            pairs.append((f["smoke_axes"],f["shot_points"]))
        self.assertEqual(*pairs)

    def test_shot_clock_includes_both_bullets_and_uses_existing_recovery(self):
        from sound_spray import SoundSpray
        g,u,v=defuse(SHOOTER)
        start=cover.eye(g.coordinate(u))
        base=g.turn*200
        # A fresh AK uses the same remembered cue for two shots 100 ms apart.
        f=g.step({0:dict(action=["shoot",5])})
        self.assertEqual(f["shot_offsets_ms"],[0,100])
        key=next(iter(g.sound_sprays))
        reference=SoundSpray(f"cs2sim-sound:{g.sound_seed}:{key}",start,XYZ[SITE])
        for j in range(2):
            axis,point=reference.shoot(start,"rifle",0,base+j*100,100,j)
            self.assertEqual(f["shot_points"][j],point)
            self.assertEqual(f["smoke_axes"][j],axis)
        self.assertEqual(g.sound_sprays[key].last_ms,base+100)

    def test_return_to_visible_aim_stops_using_spray(self):
        g,u,v=defuse(SHOOTER)
        u["ammo"]["rifle"]=1
        first=g.step({0:dict(action=["shoot",5])})
        self.assertTrue(first.get("smoke_axes"))
        g.smoke.clear()
        v["hp"]=100
        u["ammo"]["rifle"]=1
        for _ in range(5):
            f=g.step({0:dict(action=["shoot",5])})
            if f["shots"]:
                break
        self.assertTrue(f["shots"])
        self.assertNotIn("smoke_axes",f)

    def test_new_tap_relocalizes_and_expiry_discards_state(self):
        g,u,v=defuse(SITE)
        u["ammo"]["rifle"]=1
        g.step({0:dict(action=["shoot",5])})
        initial=next(iter(g.sound_sprays.values())).anchor
        v["hp"]=100
        g.step({5:dict(action=["use"])})
        u["ammo"]["rifle"]=1
        g.step({0:dict(action=["shoot",5])})
        self.assertEqual(len(g.sound_sprays),2)
        self.assertNotEqual(initial,list(g.sound_sprays.values())[-1].anchor)
        for _ in range(DEFUSE_SOUND_TICKS):
            g.step({})
        self.assertEqual(g.sound_sprays,{})

    def test_approach_updates_distance_and_smoke_alone_never_grants_target(self):
        g,u,v=defuse(SITE)
        far = contact(g)["hit_pct"]
        place(g,0,MIDDLE)
        self.assertGreater(contact(g)["hit_pct"],far)
        g.defuse_sounds[0].clear()
        self.assertFalse(g.sees_player(u,v))
        self.assertIsNone(contact(g))
        self.assertFalse(g.step({0: dict(action=["shoot",5])})["shots"])

    def test_wall_blocks_remembered_tap(self):
        g, u, v = defuse(SITE)
        place(g, 0, 1430)
        u["yaw"] = bearing(1430, SITE)
        self.assertTrue(g.node_in_view(u, SITE))
        self.assertFalse(g.can_aim_at_sound(u, SITE))
        self.assertEqual(g.heard_defuses(u)[0]["hit_pct"], 0)
        self.assertFalse(g.step({0: dict(action=["shoot", 5])})["shots"])

    def test_only_a_new_tap_updates_the_memory(self):
        g, u, v = defuse(SITE)
        original = g.heard_defuses(u)
        g.step({5: dict(action=["use"])})
        self.assertEqual(g.heard_defuses(u), original)
        g.step({})
        place(g, 5, 2054)
        self.assertEqual(g.heard_defuses(u), original)
        g.step({5: dict(action=["use"])})
        updated, = g.heard_defuses(u)
        self.assertEqual(updated["node"], 2054)
        self.assertEqual(updated["until"], g.turn + DEFUSE_SOUND_TICKS)

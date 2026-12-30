"""Projection, sightlines, time-dependent smoke and the recorded decision clock."""
import math
import unittest
from unittest.mock import patch

import cover
from game import SMOKE_TICKS
from league import HALF_FOV, TURN_SPEED, bearing, delta_angle, in_view, smoke_radius
from map_dust2 import SMOKE_RADIUS, SMOKE_SPOTS, XYZ, smoke_blocks, smoke_landing
from native.smoke_cues import native_smoke_cues
from seats import SeatGame
from team_buy import BUY_TICKS


class VisionTests(unittest.TestCase):
    def setUp(self):
        self.reset_game()

    def reset_game(self):
        g = self.g = SeatGame(10, 47)
        for _ in range(BUY_TICKS):
            g.step({})
        self.u, self.v = g.units[0], g.units[5]
        self.place(3977, 9479)

    def place(self, a, b):
        self.u.update(pos=a, yaw=bearing(a,b))
        self.v.update(pos=b)
        self.g.coordinate(self.u)
        self.g.coordinate(self.v)

    def contacts(self):
        return [p for p in self.g.observe(0)["contacts"] if p["id"] == 5]

    @patch.object(SeatGame, "uses_visual_ray", return_value=False)
    def test_impaired_fit_uphill_aim_records_the_first_hit_on_the_actual_ray(self, _fallback):
        from unittest.mock import patch
        self.place(2,14)
        g,u,v = self.g,self.u,self.v
        g.prepare_actions({},[])
        g.shot_clock = g.turn*200
        points,weights,share = g.visual_profile(u,v)
        self.assertEqual(share,1.)
        self.assertEqual(g.bullet_path(u,points[1])[0],(v,2))
        # Three different draws within the same head weight. The lowest
        # ray still hits the chest. The first body draw must stay a body hit.
        p = weights[1]/sum(weights.values())
        for roll in (p/6, p/2, p*5/6, p+.001):
            g.shot_clock += 3000
            with patch.object(g.rng,"random",side_effect=[0.,roll]):
                self.assertTrue(g.fire_bullet(u,v,{}))
            self.assertEqual(g.bullet_path(u,g.shot_points[-1])[0],
                             (v,g.shot_hitgroups[-1]))
        self.assertEqual(g.shot_hitgroups,[2,1,1,2])
        self.assertEqual(g.shot_points[0],points[1])
        self.assertLess(g.shot_points[1][2],g.shot_points[2][2])
        self.assertEqual(g.shot_points[-1],points[2])

    def test_uphill_samples_respect_walls_and_live_smoke(self):
        class Plume:
            def blocks(self,start,end):
                return end[2] > eye[2]
        g,u,v = self.g,self.u,self.v
        for a,b,count in ((2,14,2), (142,6074,1), (840,3642,0)):
            self.place(a,b)
            start = cover.eye(g.coordinate(u))
            feet = g.coordinate(v)
            eye = cover.eye(feet)
            self.assertTrue(cover.clear(start,eye))
            self.assertEqual(len(cover.uphill_points(start,feet,())),count)
            self.assertFalse(cover.uphill_points(start,feet,(Plume(),)))

    @patch.object(SeatGame, "uses_visual_ray", return_value=False)
    def test_impaired_fit_uphill_upper_body_uses_actual_first_contact(self, _fallback):
        from unittest.mock import patch
        self.place(19,13)
        g,u,v = self.g,self.u,self.v
        g.prepare_actions({},[])
        g.shot_clock = g.turn*200
        points,weights,share = g.visual_profile(u,v)
        self.assertEqual(set(cover.damage_points(tuple(XYZ[19]),tuple(XYZ[13]),())),{1})
        self.assertEqual(set(points),{1,2})
        self.assertEqual(share,1.)
        damage = {}
        with patch.object(g.rng,"random",side_effect=[0.,.999]):
            self.assertTrue(g.fire_bullet(u,v,damage))
        self.assertEqual(g.shot_hitgroups,[2])
        self.assertEqual(g.bullet_path(u,g.shot_points[-1])[0],(v,2))
        self.assertGreater(damage[5],0)

    def test_visible_impact_points_and_weapon_profile(self):
        g,u,v = self.g,self.u,self.v
        points,weights,share = g.visual_profile(u,v)
        self.assertEqual(share,1.)
        self.assertEqual(weights,g.shot_locations(u,v))
        self.assertEqual(set(points),set(range(1,8)))
        for group,point in points.items():
            self.assertEqual(g.bullet_path(u,point)[0],(v,group))

        # At a corner, seeing one arm does not make the head a larger target.
        self.place(3977,10157)
        points,weights,share = g.visual_profile(u,v)
        open_weights = g.shot_locations(u,v)
        self.assertEqual(share,1.)
        self.assertEqual(set(points),{1,4})
        self.assertEqual(set(weights),{1,4})
        self.assertAlmostEqual(weights[1]/sum(weights.values()),
                               open_weights[1]/sum(open_weights.values()))

    @patch.object(SeatGame, "uses_visual_ray", return_value=False)
    def test_impaired_fit_only_visible_arm_takes_damage(self, _fallback):
        from unittest.mock import patch
        g,u,v = self.g,self.u,self.v
        self.place(1053,5183)
        g.prepare_actions({},[])
        g.shot_clock = g.turn*200
        points,weights,share = g.visual_profile(u,v)
        self.assertEqual(set(weights),{4})
        self.assertEqual(share,1.)
        self.assertEqual(g.hit_chance(u,v),g._body_chance(u,v,None))
        damage = {}
        with patch.object(g.rng,"random",return_value=0.):
            self.assertTrue(g.fire_bullet(u,v,damage))
        self.assertEqual(g.shot_hitgroups,[4])
        self.assertEqual(g.shot_points,[points[4]])
        self.assertGreater(damage[5],0)

    @patch.object(SeatGame, "uses_visual_ray", return_value=False)
    def test_impaired_fit_lower_stairs_at_continuous_match_coordinates(self, _fallback):
        from unittest.mock import patch
        # CT stands part way along an edge, not at the nav centre.
        self.place(1076,786)
        g,u,v = self.g,self.u,self.v
        g.coords[v["id"]] = (306.94865375690705,473.58440657747934,-8.860798197983348)
        u["yaw"] = g.point_heading(u,g.coordinate(v))
        v.update(armor=100,helmet=False)
        g.prepare_actions({},[])
        g.shot_clock = g.turn*200
        samples = [(g.coordinate(q),q["yaw"],True,False) for q in g.units]
        for t in range(g.shot_clock-600,g.shot_clock+1,25):
            g.view_samples.append((t,samples,()))
        self.assertEqual(g.player_points(u,v),(cover.eye(g.coordinate(v)),))
        self.assertIsNone(g.high_cover(v,u))
        points,weights,share = g.visual_profile(u,v)
        self.assertEqual(set(points),{1,2})
        self.assertEqual(share,1.)
        self.assertAlmostEqual(weights[1],.6592710676)
        self.assertAlmostEqual(g.hit_chance(u,v),.2542550696)
        obs = next(c for c in self.contacts() if c["id"] == v["id"])
        self.assertEqual((obs["exposure"],obs["hit_pct"]),(25,25))
        self.assertEqual(g.bullet_path(u,points[2])[0],(v,2))
        with patch.object(g.rng,"random",side_effect=[0.,.99]):
            damage = {}
            g.fire_bullet(u,v,damage)
            self.assertEqual(damage,{v["id"]:11})
            self.assertEqual(g.shot_hitgroups,[2])

    def test_high_cover_does_not_cache_players_or_smoke(self):
        from unittest.mock import patch
        self.place(1076,786)
        g,u,v = self.g,self.u,self.v
        point = g.high_cover(u,v)[1]
        start = cover.eye(g.coordinate(u))
        self.assertIs(g.bullet_path(u,point)[0][0],v)
        other = g.units[1]
        old = g.coordinate(other)
        g.coords[1] = tuple((x+y)/2 for x,y in zip(g.coordinate(u),g.coordinate(v)))
        self.assertIs(g.bullet_path(u,point)[0][0],other)
        g.coords[1] = old
        self.assertIs(g.bullet_path(u,point)[0][0],v)
        class Plume:
            def blocks(self,origin,end):
                return origin == start and end == point
        g.smoke = {786:g.turn+80}
        with patch.object(g,"optical_smoke",return_value=(Plume(),)):
            self.assertIsNone(g.high_cover(u,v))
            self.assertEqual(set(g.visual_profile(u,v)[0]),{1})
        g.smoke.clear()
        self.assertEqual(g.high_cover(u,v)[1],point)

    @patch.object(SeatGame, "uses_visual_ray", return_value=False)
    def test_impaired_fit_dust2_head_only_cover_stops_body_hits(self, _fallback):
        from unittest.mock import patch
        # A real, smoke-free Dust II sightline. Reverse direction sees all four samples.
        self.place(2064,8979)
        g,u,v = self.g,self.u,self.v
        g.prepare_actions({},[])
        g.shot_clock = g.turn*200
        self.assertEqual(g.player_points(u,v),(cover.eye(XYZ[8979]),))
        self.assertEqual(len(g.player_points(v,u)),4)
        self.assertEqual(set(g.visual_profile(u,v)[0]),{1})
        for gun in ("pistol","smg","rifle","deagle","awp"):
            with self.subTest(gun=gun):
                u["gun"] = gun
                u["ammo"][gun] = 2
                points,profile,share = g.visual_profile(u,v)
                self.assertEqual(set(points),{1})
                if gun == "awp":
                    self.assertAlmostEqual(share,profile[1]/sum(profile.values()))
                else:
                    self.assertEqual((share,profile),(1.,{1:1.}))
                p = g._body_chance(u,v,None)*share
                self.assertGreater(p,0.)
                self.assertAlmostEqual(g.hit_chance(u,v),p)
                c = self.contacts()[0]
                self.assertEqual((c["exposure"],c["hit_pct"]),(25,round(100*p)))
                damage = {}
                # Only the AWP retains the separate location roll into solid cover.
                with patch.object(g.rng,"random",side_effect=[0.,.999] if gun=="awp" else [min(1.,p+.001)]):
                    self.assertTrue(g.fire_bullet(u,v,damage))
                    self.assertFalse(damage)
                    self.assertIsNone(g.shot_hitgroups[-1])
                    if gun=="awp":
                        self.assertFalse(cover.clear(cover.eye(g.coordinate(u)),g.shot_points[-1]))
                g.shot_clock += 2000
                with patch.object(g.rng,"random",return_value=0.):
                    self.assertTrue(g.fire_bullet(u,v,damage))
                    self.assertGreater(damage[5],0)
                    self.assertEqual(g.shot_hitgroups[-1],1)
                    self.assertEqual(g.shot_points[-1],cover.eye(XYZ[8979]))
                self.assertEqual(u["ammo"][gun],0)
                g.shot_clock += 2000

    def flash(self, origin, target, *, smoke=True, back=False):
        self.reset_game()
        self.place(origin, target)
        if back:
            self.u["yaw"] = (self.u["yaw"] + 180) % 360
        g = self.g
        if smoke:
            g.smoke[target] = g.turn + SMOKE_TICKS - 8
        g.flashes.append(dict(id=77, owner=5, start=g.turn, path=[target]*3, first_seen={}))
        g.step({})
        cues = g.observe(0)["me"]["cues"]
        burst = g.step({})["bursts"][0]
        me = g.observe(0)["me"]
        return cues, burst, (me["blind_until"], me["flash_fade_until"])

    def test_smoke_hides_cue_but_not_burst(self):
        cues, burst, duration = self.flash(7000, 7003, smoke=False)
        self.assertTrue(cues)
        self.assertGreater(burst["affected"][0], 0)
        hidden, through, actual = self.flash(7000, 7003)
        self.assertFalse(hidden)
        self.assertNotIn(0, through["notice"])
        self.assertEqual(actual, duration)
        self.assertEqual(through["affected"][0], burst["affected"][0])
        self.assertEqual(self.flash(7000, 7003, back=True)[1]["affected"][0], 0)

    def test_solid_cover_still_blocks_flash(self):
        _, burst, duration = self.flash(1053, 5183)
        self.assertNotIn(0, burst["affected"])
        self.assertEqual(duration, (0, 0))

    def test_flash_blocks_only_full_white_then_restores_contacts_and_shooting(self):
        _, burst, duration = self.flash(7000, 7003, smoke=False)
        g, u, v = self.g, self.u, self.v
        end = g.turn + burst["affected"][0]
        self.assertGreater(end, g.turn)
        self.assertEqual(duration, (end, end))
        ally = next(a for a in g.state(0)["allies"] if a["id"] == 0)
        self.assertEqual(ally["flash_fade_until"], end)
        shoot = {0:dict(action=["shoot", 5])}
        ammo = u["ammo"]["pistol"]
        while g.turn < end:
            self.assertFalse(self.contacts())
            self.assertEqual(g.hit_chance(u, v), 0.)
            self.assertFalse(g.step(shoot)["shots"])
        self.assertEqual(u["ammo"]["pistol"], ammo)
        self.assertTrue(self.contacts())
        self.assertTrue(g.uses_visual_ray(u, v, None))
        self.assertGreater(g.hit_chance(u, v), 0.)
        self.assertTrue(any(g.step(shoot)["shots"] for _ in range(4)))

    def test_zero_white_does_not_reset_aim_or_invent_a_lockout(self):
        _, burst, duration = self.flash(7000, 7003, smoke=False, back=True)
        self.assertEqual(burst["affected"][0], 0)
        self.assertEqual(duration, (0, 0))
        self.assertFalse(self.g.view_samples[-1][1][0][3])

    def test_weaker_flash_does_not_cancel_existing_white_or_extend_it_by_fade(self):
        _, burst, duration = self.flash(7000, 7003, smoke=False)
        g = self.g
        end = g.turn + burst["affected"][0]
        self.u["yaw"] = (self.u["yaw"] + 180) % 360
        g.flashes.append(dict(id=78, owner=5, start=g.turn, path=[7003]*2, first_seen={}))
        self.assertEqual(g.step({})["bursts"][0]["affected"][0], 0)
        self.assertGreater(end, g.turn)
        me = g.observe(0)["me"]
        self.assertEqual((me["blind_until"], me["flash_fade_until"]), (end, end))

    def test_screen_edges_and_yaw_wrap(self):
        # 1920x1080, focal length 720. Both edge pixels are inside.
        self.assertAlmostEqual(self.g.header()["horizontal_fov_deg"], 106.260204708)
        for sign in (-1,1):
            self.assertTrue(in_view((0,0),360,(720,sign*960)))
            self.assertFalse(in_view((0,0),0,(720,sign*961)))
        self.assertTrue(in_view((0,0),359,(10,1)))
        self.assertTrue(in_view((1,1),190,(1,1)))

    def test_commands_cannot_target_something_only_the_old_view_saw(self):
        g, u, v = self.g, self.u, self.v
        yaw = u["yaw"]
        u["yaw"] = yaw + HALF_FOV
        self.assertTrue(self.contacts())
        self.assertTrue(g.perceives(u,v["pos"]))
        u["yaw"] = yaw + 65
        g.footstep_nodes[5] = v["pos"]
        g.edge_markers[5] = v["pos"]
        g.defuse_sounds[0][5] = (v["pos"], g.turn+4)
        self.assertFalse(self.contacts())
        self.assertFalse(g.perceives(u,v["pos"]))
        self.assertFalse(g.smoke_cues(u))
        self.assertFalse(g.can_target(u,v))
        obs = g.observe(0)
        self.assertEqual(obs["defuse_sounds"][0]["hit_pct"], 0)
        self.assertEqual(obs["footsteps"][0]["id"], 5)
        f = g.step({0:dict(action=["shoot",5])})
        self.assertFalse(f["shots"])
        self.assertEqual(f["aim"][0][:2], [yaw+65,(yaw+65)%360])

    def test_location_observations_and_sound_use_the_same_direction(self):
        g, u, v = self.g, self.u, self.v
        n = v["pos"]
        g.smoke[n] = g.turn + 90
        g.defuse_sounds[0][5] = (n,g.turn+3)
        self.assertFalse(g.sees_player(u,v))
        self.assertEqual(self.contacts()[0]["source"], "defuse_sound")
        self.assertEqual(g.visible_zones(u)[0]["node"], n)
        u["yaw"] += 54
        self.assertFalse(g.visible_zones(u))
        self.assertFalse(g.can_aim_at_sound(u,n))
        u["yaw"] -= 54
        u["blind_until"] = g.turn + 1
        self.assertFalse(g.visible_zones(u))
        self.assertFalse(self.contacts())

    def test_history_does_not_track_an_offscreen_or_obscured_contact(self):
        g, u, v = self.g, self.u, self.v
        g.shot_clock = 5000
        heading = u["yaw"]
        for gap, cloud, expected in ((65,False,"unheld_new"), (0,True,"held_new"),
                                     (0,False,"held_tracked")):
            u["yaw"] = heading + gap
            g.smoke = {9479:g.turn+90} if cloud else {}
            people = [(g.coordinate(p), p["yaw"], True, False) for p in g.units]
            g.view_samples.clear()
            for t in (4800,4900):
                g.view_samples.append((t, people, g.optical_smoke()))
            g.smoke.clear()
            self.assertEqual(g.shot_angles(u,v,"history")[0], expected)

    def test_map2_r18_adjustment_after_preaim(self):
        g = self.g
        u = g.units[1]
        u.update(pos=1980, yaw=49.868715)
        g.coordinate(u)
        g.coords[1] = (826.032684,121.934883,XYZ[1980][2])
        g.gaze_nodes[1] = 5076
        first = g.step({1:dict(action=["move",9898])})
        a,b,_ = first["aim"][1]
        self.assertEqual(a,b)
        self.assertIsNone(g.gaze_nodes[1])
        second = g.step({1:dict(action=["move","right",22,5145])})
        c,d,n = second["aim"][1]
        self.assertEqual((b,n), (c,5145))
        self.assertLess(delta_angle(d,c), 0)
        self.assertLessEqual(abs(delta_angle(d,c)), TURN_SPEED+1e-9)
        third = g.step({1:dict(action=["look",90])})
        self.assertAlmostEqual(delta_angle(third["aim"][1][1],d), TURN_SPEED)

    def test_map2_r14_first_person_in_smoke_at_29_units(self):
        self.place(1053,5183)
        g = self.g
        g.coords[0] = (860.956134,425.932397,.26273)
        self.u["yaw"] = 266.791949
        self.assertTrue(self.contacts())
        self.assertAlmostEqual(math.dist(g.coords[0], XYZ[7935]), 29.32, places=2)
        g.smoke[7935] = g.turn + SMOKE_TICKS - 43
        self.assertFalse(self.contacts())
        self.assertFalse(g.can_target(self.u,self.v))
        self.assertFalse(g.perceives(self.u,5183))
        self.assertFalse(g.step({0:dict(action=["shoot",5])})["shots"])

    def test_raised_head_and_hidden_neighbors(self):
        # Recorded map samples, including a player standing above the plume.
        g = self.g
        g.smoke = dict.fromkeys([9898,9634,4769,5076], g.turn+80)
        self.assertEqual(self.contacts()[0]["exposure"], 25)
        self.assertEqual(g.player_points(self.u,self.v), (cover.eye(XYZ[9479]),))
        self.assertFalse(smoke_blocks(3977,9479,4769))
        self.place(8318,9435)
        self.assertFalse(self.contacts())
        self.assertTrue(smoke_blocks(8318,9435,4769))
        del g.smoke[9898]
        self.place(4782,10022)
        self.assertFalse(self.contacts())
        self.place(4782,9654)
        g.smoke = {5076:g.turn+80}
        self.assertTrue(self.contacts())

    def test_footprint_and_finite_rays(self):
        c = cover.Smoke((10,20,3), SMOKE_RADIUS)
        r = c.eye_radius(3)
        self.assertGreater(r,29.32)
        self.assertLess(r,34)
        p, q = (10+r-.01,20,3), (10+r+.01,20,3)
        self.assertTrue(c.contains(p))
        self.assertFalse(c.contains(q))
        self.assertFalse(c.blocks(cover.eye(q),cover.eye((100,20,3))))
        self.assertTrue(c.blocks(cover.eye(p),cover.eye(p)))
        self.assertTrue(c.blocks(cover.eye(q),cover.eye((-100,20,3))))
        self.assertFalse(c.blocks((80,20,60),(-80,20,60)))

    def test_short_smoke_lands_on_floor_in_referee_and_native_cue(self):
        g = self.g
        box, floor = 1587, 1627
        self.assertEqual(SMOKE_SPOTS["A_SHORT"], floor)
        self.assertEqual(smoke_landing(box), floor)
        self.assertEqual(smoke_landing(floor), floor)
        self.assertLess(XYZ[floor][2], XYZ[box][2])
        self.u["pos"] = 4107  # A short, with a clear arc to the floor
        g.coordinate(self.u)
        self.u["smoke"] = True
        frames = [g.frame(), g.step({0: dict(action=["smoke", box])})]
        frames.extend(g.step({}) for _ in range(22))
        event, = [e for f in frames for e in f["area_events"] if e["kind"] == "smoke"]
        self.assertEqual((event["requested_node"], event["node"]), (box, floor))
        self.assertEqual(frames[-1]["smoke"], [list(XYZ[floor][:2])])
        self.assertGreater(frames[-1]["smoke_eye_radii"][0], 32)
        cue, = native_smoke_cues(frames, XYZ)
        self.assertEqual(cue[1:4], [628.24, 2461.12, 98.08])

    def test_map2_r18_bloom_fade_and_native_clock(self):
        g = self.g
        node = 9847
        frames = [g.frame()]
        g.airborne = [dict(kind=k,owner=0,node=node,lands=g.turn+1) for k in ("fire","smoke")]
        frames.append(g.step({}))
        self.assertFalse(g.fires)
        self.assertIn("extinguish", [e["kind"] for e in frames[1]["area_events"]])
        for _ in range(SMOKE_TICKS):
            frames.append(g.step({}))
        self.assertEqual(frames[-1]["smoke"], [])
        self.assertEqual(frames[-1]["smoke_eye_radii"], [])
        r = [f["smoke_eye_radii"][0] for f in frames[1:-1]]
        self.assertEqual(r[:3],[0.,0.,0.])
        self.assertTrue(0 < r[3] < r[4] < r[5] == r[98])
        self.assertTrue(r[98] > r[100] > r[102] > 0)
        self.assertEqual(r[105:], [0.]*5)
        cue, = native_smoke_cues(frames, XYZ)
        self.assertEqual((cue[0],cue[4]), (64//5,round(111*64/5)))

    def test_map1_r15_eye_inside_until_last_fade_step(self):
        # The original POV is still obscured at 66.2 s and clear at 66.4 s.
        start = (815.525541,164.482720,21.849310)
        target = (825.455034,157.246718,21.905958)
        cloud = cover.Smoke(XYZ[9654], smoke_radius(104))
        self.assertTrue(cover.silhouette(start,target))
        self.assertFalse(cover.exposed(start,target,[cloud]))
        self.assertEqual(smoke_radius(105), 0)

    def test_refresh_and_overlapping_exits(self):
        g = self.g
        node = 9847
        g.smoke[node] = g.turn + 70
        for _ in range(2):
            g.airborne = [dict(kind="smoke",owner=0,node=node,lands=g.turn+1)]
            g.step({})
            self.assertEqual(g.optical_smoke()[0].radius, SMOKE_RADIUS)
        self.assertTrue(g.exits_smoke(XYZ[node], XYZ[9479]))
        g.smoke[9479] = g.turn + 70
        self.assertFalse(g.exits_smoke(XYZ[node],XYZ[9479]))
        self.assertEqual(smoke_radius(SMOKE_TICKS), 0)

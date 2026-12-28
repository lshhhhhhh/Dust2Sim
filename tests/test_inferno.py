"""Use a fresh interpreter: map selection is intentionally process-local."""
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless((ROOT / "inferno/c4-health.bin.gz").is_file(), "optional Inferno pack")
class InfernoTest(unittest.TestCase):
    def test_map_and_all_throws(self):
        result = subprocess.run([sys.executable, "-B", "-X", "utf8", str(Path(__file__).resolve()), "--child"],
                                cwd=ROOT, env=dict(os.environ, CS2SIM_MAP="inferno", DUST2SIM_MAP="inferno"),
                                capture_output=True, encoding="utf8", timeout=120)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__" and "--child" in sys.argv:
    import json
    import math
    from collections import Counter
    sys.path.insert(0, str(ROOT))
    from map_dust2 import (MAP_NAME, WALK_GOAL, ENTRANCES, SPAWNS, TRACKS, SITES,
                           XYZ, EDGES, routing)
    from seats import SeatGame
    from locomotion import Rail
    from map_inferno import VIP, LOW_WALL, SILL, BOILER_DOWN, B_JUMPS, B_SUPPORTS, B_TOPS, world
    from map_inferno import A_JUMPS, A_SUPPORTS, A_TOPS
    from utility_lineups import LINEUPS, RECOMMENDED, lineups_from, find_lineup, lineup_table, lineup_options
    from league import THROW_WINDUP
    from team_buy import BUY_TICKS
    from native.utility_tape import utility_track

    class Contract(unittest.TestCase):
        def test_live_high_cover_rays_and_preview(self):
            import aim_ray
            import cover
            from league import bearing
            for a,b in ((1856,4947),(4180,4947),(6795,4334),(4053,4335),
                        (1624,4020),(1468,4020)):
                for i,j in ((1,7),(7,1)):
                    with self.subTest(origin=a,target=b,actor=i):
                        g=SeatGame(10,47)
                        for _ in range(BUY_TICKS):
                            g.step({})
                        g.prepare_actions({},[])
                        u,v=g.units[i],g.units[j]
                        for body in g.units:
                            if body is not u and body is not v:
                                body["hp"]=0
                        u.update(pos=a,yaw=bearing(a,b),gun="rifle")
                        v.update(pos=b,yaw=bearing(b,a))
                        self.assertEqual(g.player_points(u,v),(cover.eye(XYZ[b]),))
                        hits=0
                        for n in range(400):
                            g.shot_clock=20000+10000*n
                            g.turn=g.shot_clock//200
                            u["ammo"]["rifle"]=1
                            if n==0:
                                c=next(p for p in g.observe(i)["contacts"] if p["id"]==j)
                                self.assertEqual(c["exposure"],25)
                                self.assertEqual(c["hit_pct"],round(100*g.hit_chance(u,v)))
                            damage={}
                            self.assertTrue(g.fire_bullet(u,v,damage))
                            line=aim_ray.path(g,u,g.shot_points[-1])
                            self.assertEqual(bool(line),bool(damage))
                            if line:
                                self.assertEqual(line[0],(v,g.shot_hitgroups[-1]))
                                hits+=1
                        self.assertGreater(hits,0)
                        self.assertAlmostEqual(hits/400,c["hit_pct"]/100,delta=.12)

        @patch.object(SeatGame, "uses_visual_ray", return_value=False)
        def test_impaired_fit_high_cover_independent_of_site_and_side(self, _fallback):
            from league import bearing
            import cover
            g = SeatGame(10,47)
            for _ in range(BUY_TICKS):
                g.step({})
            # Coffins, pit and small pit, from both open-chest and deeper angles.
            for a,b,upper in ((1856,4947,True),(4180,4947,False),
                              (6795,4334,True),(4053,4335,False),
                              (1624,4020,True),(1468,4020,False)):
                for i,j in ((1,7),(7,1)):
                    with self.subTest(origin=a,target=b,actor=i):
                        u,v = g.units[i],g.units[j]
                        u.update(pos=a,yaw=bearing(a,b),gun="rifle")
                        v.update(pos=b)
                        self.assertEqual(g.player_points(u,v),(cover.eye(XYZ[b]),))
                        points,weights,share = g.visual_profile(u,v)
                        self.assertEqual(set(points),set(weights))
                        self.assertEqual(len(points),2 if upper else 1)
                        self.assertEqual(share,1.)
                        self.assertAlmostEqual(g.hit_chance(u,v),g._body_chance(u,v,None))
                        for k,p in points.items():
                            self.assertEqual(g.bullet_path(u,p)[0],(v,k))

        def test_pit_fire_heard_from_balcony_while_facing_away(self):
            # Bronze R07, shooter at pit and listener at the balcony takeoff.
            from league import bearing
            from unittest.mock import patch
            g = SeatGame(10, 47)
            for _ in range(BUY_TICKS):
                g.step({})
            ct, t = g.units[8], g.units[1]
            ct.update(pos=4182, gun="rifle", yaw=bearing(4182, 1446))
            ct["ammo"]["rifle"] = 30
            t.update(pos=1446, yaw=210)
            self.assertFalse(g.observe(1)["gunshots"])
            self.assertTrue(g.sees_player(ct, t))
            self.assertFalse(g.sees_player(t, ct))
            with patch("aim_ray.path", return_value=[]):
                for _ in range(5):
                    frame = g.step({8: dict(action=["shoot", 1])})
                    if frame["shots"]:
                        break
                    self.assertFalse(g.observe(1)["gunshots"])
            self.assertTrue(frame["shots"])
            obs = g.observe(1)
            self.assertEqual(obs["gunshots"], [dict(weapon="M4A4", yaw=45, range="near")])
            self.assertFalse(obs["footsteps"])
            self.assertFalse(g.can_target(t, ct))
            self.assertEqual(t["yaw"], 210)
            self.assertEqual(t["hp"], 100)

        def test_graph(self):
            self.assertEqual(MAP_NAME, "de_inferno")
            self.assertEqual(len(set(SPAWNS[0]+SPAWNS[1])), 10)
            perches = {(a,b) for a,b,_,_ in B_JUMPS}
            perches.update((a,b) for a,b,*_ in A_JUMPS)
            self.assertTrue(perches <= TRACKS.keys())
            self.assertEqual(len(TRACKS), 5+len(perches))
            for (a,b), track in TRACKS.items():
                self.assertIn(b, EDGES[a])
                if (a,b) not in perches:
                    self.assertNotIn(a, EDGES[b])
                if (a,b) != VIP and (a,b) not in perches:
                    self.assertGreater(XYZ[a][2], XYZ[b][2])
                self.assertLess(math.dist(track[0],XYZ[a]), 1e-6)
                self.assertLess(math.dist(track[-1],XYZ[b]), 1e-6)
            for site,goal in SITES.items():
                toward,cost = routing(goal)
                for node in SPAWNS[0]+SPAWNS[1]+list(ENTRANCES.values()):
                    self.assertLess(cost[node]*4.4, 7500)
            self.assertLess(routing(SITES["A"])[1][ENTRANCES["balcony"]]*4.4, 1100)
            self.assertEqual(json.loads(SeatGame(10,31).encode(0))["board"]["map"],MAP_NAME)

        def test_a_perches(self):
            from cs2_map import static_visible, exposure_percent, NEW_NODES
            import cover
            for a,b,n,delay,tuck in A_JUMPS:
                track = TRACKS[a,b]
                self.assertEqual(len(track), n+1+(4 if tuck else 0))
                self.assertTrue(all(tuple(XYZ[b])==pt for pt in track[n:]))
                rise = 4.4*(XYZ[b][2]-XYZ[a][2])-tuck
                self.assertLessEqual(rise/(n/40)+400*n/40,302)
                self.assertLessEqual(4.4*math.dist(XYZ[b][:2],XYZ[a][:2])/(n-delay),5.1)
            for i,feet in A_SUPPORTS.items():
                self.assertEqual(WALK_GOAL[i],i)
                self.assertIn(i,NEW_NODES)
                self.assertLess(math.dist(world(XYZ[i]),feet),.001)
                for j in [SITES["A"],ENTRANCES["short"],ENTRANCES["pit"],ENTRANCES["moto"]]:
                    visible = cover.silhouette(tuple(XYZ[i]),tuple(XYZ[j]))
                    self.assertEqual(static_visible(i,j),bool(visible))
                    self.assertEqual(exposure_percent(i,j),25*len(visible))
            for name,goal in A_TOPS.items():
                game = SeatGame(10,31)
                self.assertEqual(json.loads(game.encode(0))["board"]["entrances"][name],goal)
                game.turn = BUY_TICKS
                i = 6
                a = SITES["A"]
                game.units[i]["pos"] = a
                game.rails[i] = Rail(a,a,0.,0.)
                game.coords[i] = tuple(XYZ[a])
                for b in (goal,a):
                    for step in range(80):
                        game.step({i:dict(action=["move", b])})
                        if math.dist(game.coords[i],XYZ[b])<.01: break
                    for _ in range(4):
                        self.assertLess(math.dist(game.coords[i],XYZ[b]),.01,(name,b,game.rails[i]))
                        game.step({})

        def test_hay_cart_to_balcony(self):
            from cs2_map import NAV
            sys.path.insert(0, str(ROOT / "native"))
            from record_demo import stage_round
            game = SeatGame(10,31)
            board = json.loads(game.encode(0))["board"]
            # The path sent to scripts and viewers must match the referee.
            self.assertNotEqual(board["navigation"], "inferno/navigation-inferno.json")
            self.assertEqual(json.loads((ROOT/board["navigation"]).read_bytes()), NAV)
            self.assertEqual(board["entrances"]["hay_cart"], 6860)
            # M01 pistol: return from the landing under balcony to balcony.
            # Require the recorded jumps in order, not just graph reachability.
            for seat,start,goal,launch in ((1,6686,1446,6686),(6,1509,ENTRANCES["balcony"],1507)):
                game = SeatGame(10,31)
                game.turn = BUY_TICKS
                game.units[seat]["pos"] = start
                game.rails[seat] = Rail(start,start,0.,0.)
                game.coords[seat] = tuple(XYZ[start])
                jumps = []
                frames = [game.frame()]
                for _ in range(25):
                    frame = game.step({seat:dict(action=["move",goal])})
                    frames.append(frame)
                    for who,offset,a,b,k in frame["sampled_motion"]:
                        if who == seat and k == 0:
                            jumps.append((a,b))
                    if math.dist(game.coords[seat],XYZ[goal])<.01: break
                self.assertEqual(jumps,[(launch,3765),(3765,6860),(6860,3882),(3882,6876)])
                self.assertLess(math.dist(game.coords[seat],XYZ[goal]),.01)
                row = dict(header=game.header(), frames=frames, round_score=[0,0], reason="probe")
                match = dict(teams=["T","CT"], rounds=[row])
                clip, _, _ = stage_round(match, 1, 0, None, {})
                jobs = clip[0]["jumpCommands"]
                self.assertEqual([job[1] for job in jobs], [seat]*4)
                for job, (a,b) in zip(jobs, jumps):
                    self.assertEqual(job[7], "follow_route")
                    self.assertAlmostEqual(job[5], XYZ[a][2]*4.4, places=2)
                    self.assertLess(math.dist([job[2],job[3],job[6]],world(XYZ[b])), .01)
                self.assertTrue(all(a[4]<=b[0] for a,b in zip(jobs,jobs[1:])))
                row["header"]["navigation"] = "inferno/../dust2/navigation.json"
                with self.assertRaisesRegex(ValueError, "Unknown Inferno navigation"):
                    stage_round(match, 1, 0, None, {})

        def test_hay_cart_single_file(self):
            game = SeatGame(10,31)
            game.turn = BUY_TICKS
            for i,start in enumerate((1355,1507)):
                game.units[i]["pos"] = start
                game.rails[i] = Rail(start,start,0.,0.)
                game.coords[i] = tuple(XYZ[start])
            reached = set()
            for _ in range(35):
                game.step({i:dict(action=["move",ENTRANCES["apartments"]]) for i in (0,1)})
                for i in (0,1):
                    if game.units[i]["pos"] == 6876:
                        reached.add(i)
            self.assertEqual(reached, {0,1})

        def test_b_perches(self):
            from cs2_map import static_visible, exposure_percent
            import cover
            for name,i in B_TOPS.items():
                self.assertEqual(ENTRANCES[name], i)
            for i,feet in B_SUPPORTS.items():
                self.assertEqual(WALK_GOAL[i], i)
                self.assertLess(math.dist(world(XYZ[i]),feet),.001)
                for j in (6970,7610,4962,2382,1852,1843):
                    if i == j: continue
                    visible = cover.silhouette(tuple(XYZ[i]),tuple(XYZ[j]))
                    self.assertEqual(static_visible(i,j), bool(visible))
                    self.assertEqual(exposure_percent(i,j), 25*len(visible))
            for goals in ((4962,2382,4773), (1935,1852,1843,4318), (1980,1843,1852,1952),
                          (4962,4947,8121), (8121,4947,2382)):
                game = SeatGame(10,31)
                game.turn = BUY_TICKS
                i = 6
                a = goals[0]
                game.units[i]["pos"] = a
                game.rails[i] = Rail(a,a,0.,0.)
                game.coords[i] = tuple(XYZ[a])
                for b in goals[1:]:
                    for step in range(40):
                        game.step({i:dict(action=["move", b])})
                        if math.dist(game.coords[i],XYZ[b])<.01: break
                    self.assertLess(math.dist(game.coords[i], XYZ[b]),.01, (goals,b,game.rails[i]))

        def test_banana_smokes_use_exact_calibrated_targets(self):
            for name,old,aim,ticks in (
                    ("B_CT_SMOKE",{7838},4653,26),("B_CT_CAR_SMOKE",{7838},4653,9),
                    ("B_COFFINS_SMOKE",{4964,2438},4947,22),("B_SITE_SMOKE",{7690},4513,13)):
                line=LINEUPS[name]
                self.assertEqual(line.targets,{aim})
                self.assertEqual((line.target,line.travel_ticks),(aim,ticks),name)
                for node in old:
                    self.assertIsNone(find_lineup("smoke",min(line.sources),node))

        def test_coffin_smoke_screens_each_height_after_bloom(self):
            import cover
            from league import smoke_radius
            from cs2_map import smoke_landing
            aim=smoke_landing(LINEUPS["B_COFFINS_SMOKE"].target)
            self.assertIn(aim,cover.baked_nodes())
            for guard in (ENTRANCES["coffins"],2438,ENTRANCES["coffins_peek"],2406,ENTRANCES["coffins_top"]):
                a,b=tuple(XYZ[guard]),tuple(XYZ[7610])
                self.assertTrue(cover.silhouette(a,b),guard)
                for t in (6,15,70,95):
                    smoke=cover.landed_smoke(aim,t,smoke_radius(t))
                    self.assertFalse(cover.exposed(a,b,[smoke]),(guard,t))
                    self.assertFalse(cover.exposed(b,a,[smoke]),(guard,t))

        @patch.object(SeatGame, "uses_visual_ray", return_value=False)
        def test_impaired_fit_coffin_lip_upper_chest_at_continuous_position(self, _fallback):
            # R917 at 18.6 s. Hold the attacker fixed and use the native
            # TracePlayer support at the front of the low coffin.
            from unittest.mock import patch
            import cover
            game = SeatGame(10,47)
            for _ in range(BUY_TICKS):
                game.step({})
            for uid,node,(x,y,z) in [(0,1670,(719.984,2281.689,136.156)),
                                     (9,4947,world(XYZ[ENTRANCES["coffins_peek"]]))]:
                game.units[uid]["pos"] = node
                game.rails[uid] = Rail(node,node,0.,0.)
                game.coords[uid] = ((x+2476)/4.4,(3239-y)/4.4,z/4.4)
            u,v = game.units[0],game.units[9]
            u["yaw"] = game.point_heading(u,game.coordinate(v))
            game.prepare_actions({},[])
            game.shot_clock = game.turn*200
            head = cover.eye(game.coords[9])
            self.assertEqual(game.player_points(u,v),(head,))
            self.assertEqual(len(game.player_points(v,u)),3)
            for gun in ("pistol","deagle","rifle","awp","smg"):
                with self.subTest(gun=gun):
                    u["gun"] = gun
                    u["ammo"][gun] = 2
                    w = game.shot_locations(u,v)
                    base = game._body_chance(u,v,None)
                    chance = game.hit_chance(u,v)
                    self.assertGreater(chance,0.)
                    pts, weights, share = game.visual_profile(u,v)
                    self.assertEqual(set(pts), {1} if gun=="awp" else {1,2})
                    self.assertEqual(share, w[1]/sum(w.values()) if gun=="awp" else 1.)
                    self.assertAlmostEqual(chance,base*share)
                    c = next(c for c in game.observe(0)["contacts"] if c["id"]==9)
                    self.assertEqual((c["exposure"],c["hit_pct"]),(25,round(100*chance)))
                    # Only the non-AWP fit uses the exposed upper chest.
                    damage = {}
                    with patch.object(game.rng,"random",side_effect=[0.,.99]):
                        self.assertTrue(game.fire_bullet(u,v,damage))
                    if gun=="awp":
                        self.assertFalse(damage)
                        self.assertIsNone(game.shot_hitgroups[-1])
                    else:
                        self.assertGreater(damage[9],0)
                        self.assertEqual(game.shot_hitgroups[-1],2)
                        self.assertEqual(game.shot_points[-1],pts[2])
                    game.shot_clock += 2000
                    with patch.object(game.rng,"random",return_value=0.):
                        self.assertTrue(game.fire_bullet(u,v,damage))
                    self.assertGreater(damage[9],0)
                    self.assertEqual(game.shot_hitgroups[-1],1)
                    self.assertEqual(game.shot_points[-1],head)
                    game.shot_clock += 2000
            # The SMG round hits the teammate first, then penetrates to the
            # exposed upper chest instead of ending at the coffin lid.
            u["gun"] = gun = "smg"
            start,end = game.coords[0],game.coords[9]
            game.coords[1] = tuple(a+.1*(b-a) for a,b in zip(start[:2],end[:2])) + (start[2],)
            u["ammo"][gun] = 1
            damage = {}
            with patch.object(game.rng,"random",return_value=0.), \
                 patch.object(game.rng,"choices",return_value=[2]):
                self.assertTrue(game.fire_bullet(u,v,damage))
            self.assertEqual(set(damage),{1,9})
            self.assertEqual([h["target"] for h in game.penetrations[-1]["hits"]],[1,9])
            self.assertGreater(damage[9],0)
            self.assertGreater(damage[1],0)
            game.coords[9] = tuple(XYZ[B_TOPS["coffins_top"]])
            self.assertEqual(len(game.visual_profile(u,v)[0]),7)

        def test_vip_and_boiler(self):
            a,b = VIP
            self.assertEqual((ENTRANCES["vip_start"], ENTRANCES["vip"]), VIP)
            for spot in (LOW_WALL, SILL):
                self.assertGreaterEqual(sum(math.dist(world(p),spot)<.01 for p in TRACKS[VIP]), 5)
            for x,y in BOILER_DOWN:
                self.assertIn(y, EDGES[x])
                self.assertIn(x, EDGES[y])
            self.assertEqual(routing(b)[0][a],b)
            self.assertLess(routing(ENTRANCES["short"])[1][b]*4.4,1100)
            # One player waits on the landing until the first one vacates it.
            game = SeatGame(10,31)
            game.turn = BUY_TICKS
            for i,node in enumerate((a,5983)):
                game.units[i]["pos"] = node
                game.rails[i] = Rail(node,node,0.,0.)
                game.coords[i] = tuple(XYZ[node])
            seen = [set(),set()]
            for step in range(45):
                orders = {i:dict(action=["move", b if step<=12+10*i else ENTRANCES["boiler_exit"]])
                          for i in (0,1)}
                if step >= 32:
                    orders[0] = dict(action=["move", ENTRANCES["short"]])
                game.step(orders)
                for i in (0,1):
                    seen[i].add(game.units[i]["pos"])
                if step == 11:
                    self.assertEqual(game.units[1]["pos"],a)
            for visited in seen:
                self.assertTrue({a,b,ENTRANCES["boiler_exit"]} <= visited)

        def test_b_stairs_after_contact(self):
            import slide_ground as ground

            # Two displaced runners, one crossing a NAV junction, one already
            # partway along the stair. Positions in the engine's scaled units.
            cases = [
                ((3122.610, 604.327, 148.638), Rail(7625,4506,.93874,110.), Rail(4506,4491,.01503,110.), (-110.,0.)),
                ((3120.175, 603.669, 149.060), Rail(4506,4491,.04390,106.), Rail(4506,4491,.14451,106.), (-105.,4.)),
            ]
            goal = 7710
            for pos, old, new, velocity in cases:
                with self.subTest(edge=(old.a, old.b)):
                    start = tuple(x / ground.SCALE for x in pos)
                    self.assertTrue(ground.supported(start, old.point()))
                    end, _ = ground.steer(start, old, new, None, goal, velocity, 225., 225., True)
                    self.assertTrue(ground.supported(end, ground.project(old, new, end).point()))
                    self.assertGreater(math.dist(start, end), 0)
                    self.assertLessEqual(math.dist(start[:2], end[:2])*ground.SCALE, 225*ground.DT)

                    game = SeatGame(10,42)
                    game.turn = BUY_TICKS
                    game.units[0]["pos"] = old.node
                    game.coords[0], game.rails[0] = start, old
                    game.slide_velocity[0] = velocity
                    game.surface_sliders = {0}
                    for _ in range(22):
                        game.step({0:dict(action=["move",goal])})
                        if math.dist(game.coords[0], XYZ[goal]) < 1e-6:
                            break
                    self.assertLess(math.dist(game.coords[0], XYZ[goal]), 1e-6)

        def test_banana_wall_direct_fire(self):
            import cover
            def feet(x,y,z):
                return ((x+2476)/4.4, (3239-y)/4.4, z/4.4)
            # M21 R05. Both sampled AK firing positions, including the final
            # three hits from the second position. The old bevel exposed arm 4.
            target=feet(759.98,2278.8158,136.156)
            for origin in (feet(464.0778,1852.7097,136.156),feet(464.5903,1853.5881,136.156)):
                self.assertFalse(cover.silhouette(origin,target))
                self.assertEqual(cover.damage_points(origin,target,()),{})
            # The earlier opponent was fully visible. Do not close the lane.
            self.assertEqual(set(cover.damage_points(feet(357.9421,1887.3924,137.156),
                feet(592.7777,1953.2078,136.156),())),set(range(1,8)))
            # M08 R08. Native CT pose samples leave just the near limbs clear.
            self.assertEqual(set(cover.damage_points(feet(353.1505,1842.4713,135.7303),
                feet(723.5062,2184.7595,136.156),())),{4,6})
            self.assertFalse(cover.MESH.is_visible((800.02,2159.988,196.156),
                                                  (587.750268,2610.441451,190.923582)))

        def test_stone_flash(self):
            import cover
            from league import throw_solution
            spec = LINEUPS["T_STONE_POP_FLASH"]
            self.assertIn(908,spec.sources)
            self.assertNotIn(908,LINEUPS["BANANA_FLASH"].sources)
            for node in spec.sources:
                name, points, _ = throw_solution("flash",node,spec.target)
                self.assertEqual((name,len(points),spec.target),("T_STONE_POP_FLASH",9,3733))
                # Test the actual airborne flash position, not the radar cue.
                for holder, expected in ((3841,[8]),(6970,[8]),(4029,[])):
                    eye=cover.eye(XYZ[holder])
                    self.assertEqual([i for i,p in enumerate(points) if cover.clear(eye,p)],expected)

        def test_lineups(self):
            book = json.loads(SeatGame(10,31).encode(0))["board"]["utility"]["lineups"]
            self.assertEqual(set(book), set(RECOMMENDED))
            self.assertLess(len(book),len(LINEUPS))
            self.assertCountEqual([n for key in book for n in lineup_options(key)],list(LINEUPS))
            complete = lineup_table()
            counts = Counter(k.kind for k in LINEUPS.values())
            for kind, previous in dict(smoke=21,flash=28,he=20,fire=28).items():
                self.assertGreaterEqual(counts[kind], previous)
            for name,row in LINEUPS.items():
                with self.subTest(name=name):
                    import cover
                    from utility_lineups import world_track
                    track=world_track(name)
                    self.assertEqual(track[0][0],0)
                    self.assertEqual(math.floor(track[-1][0]*5/64+.5),row.travel_ticks)
                    for a,b in zip(track,track[1:]):
                        self.assertGreater(b[0],a[0])
                        self.assertLessEqual(math.dist(a[1:],b[1:])*64,1100*(b[0]-a[0]))
                        self.assertTrue(cover.MESH.is_visible(a[1:],b[1:]))
                        self.assertTrue(cover.MESH.is_visible(b[1:],a[1:]))
                    # Legacy ground lineups cannot migrate onto props. A
                    # newly recorded throw may start on a reachable perch.
                    from utility_lineups import _RECORDS
                    for node in row.sources & (A_SUPPORTS.keys() | B_SUPPORTS.keys()):
                        record = _RECORDS[name]
                        self.assertIn("demo",record)
                        pos = world(XYZ[node])
                        self.assertLess(math.dist(pos,(A_SUPPORTS | B_SUPPORTS)[node]), .1)
                        self.assertLessEqual(abs(pos[2]-world(XYZ[record["anchor"]])[2]),12)
                        self.assertTrue(cover.MESH.is_visible(world(cover.eye(XYZ[node])), track[0][1:]))
                    self.assertIn(row.target, row.targets)
                    self.assertTrue(row.sources.isdisjoint(row.targets))
                    self.assertEqual(sorted(row.sources),complete[name]["sources"])
                    self.assertEqual(sorted(row.targets),complete[name]["targets"])
                    if name in book:
                        self.assertEqual(book[name],complete[name])
                    for start in row.sources:
                        self.assertEqual(WALK_GOAL[start],start)
                        self.assertIn(name, lineups_from(start))
                        self.assertEqual(find_lineup(row.kind,start,row.target),name)
                    for target in row.targets:
                        self.assertEqual(find_lineup(row.kind,min(row.sources),target),name)
                    g = SeatGame(10,31)
                    g.turn = BUY_TICKS
                    unit = g.units[0]
                    unit["pos"] = min(row.sources)
                    g.coordinate(unit)
                    unit[row.kind] = 1
                    me = g.observe(0)["me"]
                    self.assertEqual(name in me["lineups"],name in book)
                    if name not in book:
                        self.assertEqual(me["lineup_variants"][name],[row.kind,row.target,row.travel_ticks])
                    frames = [g.frame(),g.step({0:g.decode(0,json.dumps(dict(action=[row.kind,row.target])))})]
                    frames.extend(g.step({}) for _ in range(THROW_WINDUP-1))
                    release, = frames[-1]["throw_events"]
                    self.assertEqual((release["lineup"],release["travel_ticks"]), (name,row.travel_ticks))
                    self.assertFalse(g.units[0][row.kind])
                    self.assertEqual(g.local_observation(0),json.loads(g.encode(0)))
                    frames.extend(g.step({}) for _ in range(row.travel_ticks))
                    self.assertEqual(g.local_observation(0),json.loads(g.encode(0)))
                    event, = frames[-1]["area_events"] + frames[-1]["bursts"]
                    self.assertEqual((event["lineup"],event["node"]), (name,row.target))
                    self.assertEqual(frames[-1]["t"]-release["at"],row.travel_ticks)
                    job, = utility_track(dict(header=g.header(),frames=frames),frames,XYZ)
                    self.assertTrue(job["landed"])

    unittest.main(argv=[sys.argv[0]], defaultTest="Contract")
elif __name__ == "__main__":
    unittest.main()

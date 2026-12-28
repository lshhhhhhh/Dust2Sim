"""Public seat query, two-stage validation, actual effects and replay timing."""
import json
import math

import cover
import unittest

from league import (FLASH_TICKS, SMOKE_TRAVEL_TICKS, THROW_WINDUP, area_path,
                    flash_path, TRAVEL_TICKS, throw_solution)
from cs2_map import AIR_NEXT, EDGES, SCALE, SPAWNS, SITES, WALK_GOAL, XYZ, world
from native.utility_tape import utility_track
from seats import SeatGame
from team_buy import BUY_TICKS
from utility_lineups import (LINEUPS, RECOMMENDED, find_lineup, lineup_options,
                             lineup_table, lineups_from, world_track)


def place(game, seat, node):
    unit = game.units[seat]
    unit["pos"] = node
    game.coordinate(unit)
    return unit


def prepare(game, action, move=None):
    frames = [game.frame(), game.step({0: game.decode(0, json.dumps(dict(action=action)))})]
    orders = {} if move is None else {0: dict(action=["move", move])}
    frames.extend(game.step(orders) for _ in range(THROW_WINDUP-1))
    return frames


class LineupTests(unittest.TestCase):
    def setUp(self):
        self.game = SeatGame(10, 31)
        self.table = json.loads(self.game.encode(0))["board"]["utility"]["lineups"]
        self.game.turn = BUY_TICKS

    def test_script_can_find_car_fire_by_name_on_both_sides(self):
        row = self.table["A_CAR_FIRE"]
        self.assertEqual((row["kind"], row["target"], row["travel_ticks"]), ("fire", 9691, 7))
        for seat in (0, 6):
            for node in (7124, 7125, 7320, 7321):
                place(self.game, seat, node)
                obs = json.loads(self.game.encode(seat))
                self.assertNotIn("board", obs)
                self.assertIn("A_CAR_FIRE", obs["me"]["lineups"])
                self.assertIn(obs["me"]["node"], row["sources"])
        for node in (485,6578,2954,7317,7350,3899,8184):
            self.assertNotIn("A_CAR_FIRE",lineups_from(node))
        self.assertNotIn("track",row)
        self.assertNotIn("demo",row)
        self.assertNotIn("A_CAR_FIRE", lineups_from(5885))  # outside the doors
        self.assertNotIn("A_CAR_FIRE", lineups_from(7615))  # short

    def test_both_sides_can_reach_every_listed_origin(self):
        sources=set().union(*(r.sources for r in LINEUPS.values()))
        for spawns in SPAWNS:
            seen=set(spawns)
            pending=list(spawns)
            while pending:
                for n in EDGES[pending.pop()]:
                    if n not in seen:
                        pending.append(n)
                        seen.add(n)
            self.assertFalse(sources-seen)

    def test_crate_is_a_valid_recorded_landing_but_not_a_walk_or_direct_throw_goal(self):
        target = 1182
        self.assertNotEqual(WALK_GOAL[target],target)
        name = find_lineup("fire",7026,target)
        self.assertIsNotNone(name)
        self.assertEqual(throw_solution("fire",7026,target)[0], name)
        self.assertIsNone(throw_solution("fire",1247,target))
        self.assertIsNone(throw_solution("fire",7026,target,XYZ[1247]))
        place(self.game,1,7026)["fire"] = 1
        place(self.game,8,1247)
        steps = THROW_WINDUP + LINEUPS[name].travel_ticks
        self.game.step({1:self.game.decode(1,json.dumps(dict(action=["fire",target])))})
        for _ in range(steps-1):
            f = self.game.step({})
        self.assertEqual(f["fires"][0]["lineup"],name)
        self.assertEqual(f["units"][8][2],100)
        for _ in range(20):
            f = self.game.step({})
        self.assertEqual(f["units"][8][2],0)

    def test_groups_never_share_throw_permissions(self):
        self.assertEqual(set(self.table), set(RECOMMENDED))
        self.assertLess(len(self.table), len(LINEUPS))
        members = []
        for key in self.table:
            group = lineup_options(key)
            self.assertEqual(group[0], key)
            members.extend(group)
            for name in group:
                self.assertEqual(lineup_options(name), group)
                self.assertEqual(LINEUPS[name].kind, LINEUPS[key].kind)
        self.assertCountEqual(members, list(LINEUPS))
        self.assertIn("FIRE_3440_1182", self.table)

    def test_first_tick_keeps_seat_data_independent(self):
        game = SeatGame(10, 31)
        for seat in range(10):
            obs = json.loads(game.encode(seat))
            self.assertEqual(obs["me"]["id"], seat)
            self.assertEqual(obs["board"], json.loads(json.dumps(game.header())))

    def test_cached_choices_keep_exact_height_and_recheck_at_release(self):
        name = "FIRE_3440_1182"
        # The same node just above and below the allowed vertical offset.
        x,y,z = XYZ[3440]
        inside = [x,y,z+11.999/SCALE]
        outside = [x,y,z+12.001/SCALE]
        for feet, valid in ((inside, True), (outside, False), (tuple(inside), True)):
            self.assertEqual(name in lineups_from(3440, feet), valid)
            self.assertEqual(find_lineup("fire",3440,1182,feet) == name, valid)

    def test_fast_packet_is_wire_equivalent_and_has_no_mutable_aliases(self):
        game = self.game
        name = next(n for n in LINEUPS if n not in RECOMMENDED)
        node = min(LINEUPS[name].sources)
        place(game,0,node)
        game.inboxes[0] = [{"text":"ready","sender":2}]
        game.match_info = {"score":[3,4], "attack_team":0, "previous":{2:(1,"radio")}}
        expected = json.loads(game.encode(0))
        local = game.local_observation(0)
        self.assertEqual(local, expected)
        self.assertEqual(local["match"]["previous"], {"2":[1,"radio"]})
        local["match"]["score"][0] = 40
        local["match"]["previous"]["2"].clear()
        local["radio"][0]["text"] = "changed"
        local["me"]["lineups"].append("FAKE")
        local["me"]["lineup_variants"][name][1] = -1
        local["teammates"][0]["pos"].clear()
        self.assertEqual(game.local_observation(0),expected)
        self.assertEqual(json.loads(game.encode(0)),expected)

    def test_table_is_executable_and_preserves_requested_targets(self):
        complete = lineup_table()
        self.assertEqual(set(complete), set(LINEUPS))
        for name, row in LINEUPS.items():
            with self.subTest(name=name):
                self.assertEqual(row.targets, {row.target})
                self.assertNotIn(row.target,AIR_NEXT)
                track=world_track(name)
                self.assertEqual(track[0][0],0)
                self.assertEqual(math.floor(track[-1][0]*5/64+.5),row.travel_ticks)
                for a,b in zip(track,track[1:]):
                    self.assertGreater(b[0],a[0])
                    self.assertLessEqual(math.dist(a[1:],b[1:])*64,1100*(b[0]-a[0]))
                    self.assertTrue(cover.MESH.is_visible(a[1:],b[1:]))
                self.assertTrue(row.sources.isdisjoint(row.targets))
                self.assertEqual(complete[name]["sources"], sorted(row.sources))
                self.assertEqual(complete[name]["targets"], sorted(row.targets))
                if name in self.table:
                    self.assertEqual(self.table[name],complete[name])
                for node in row.sources:
                    self.assertEqual(WALK_GOAL[node], node)
                    self.assertNotIn(node,AIR_NEXT)
                    self.assertTrue(cover.MESH.is_visible(world(cover.eye(XYZ[node])),track[0][1:]))
                    self.assertEqual(throw_solution(row.kind,node,row.target,XYZ[node])[0],name)
                    self.assertEqual(find_lineup(row.kind, node, row.target), name)
                start = min(row.sources)
                for goal in row.targets:
                    self.assertEqual(find_lineup(row.kind, start, goal), name)
                game = SeatGame(10, 31)
                game.turn = BUY_TICKS
                place(game, 0, start)[row.kind] = 1
                me = game.observe(0)["me"]
                self.assertEqual(name in me["lineups"],name in self.table)
                if name not in self.table:
                    self.assertEqual(me["lineup_variants"][name],[row.kind,row.target,row.travel_ticks])
                frames = prepare(game, [row.kind, row.target])
                release, = frames[-1]["throw_events"]
                self.assertEqual(release["lineup"], name)
                self.assertEqual(release["travel_ticks"], row.travel_ticks)
                self.assertFalse(game.units[0][row.kind])
                self.assertEqual(game.local_observation(0),json.loads(game.encode(0)))
                frames.extend(game.step({}) for _ in range(row.travel_ticks))
                self.assertEqual(game.local_observation(0),json.loads(game.encode(0)))
                event, = frames[-1]["area_events"] + frames[-1]["bursts"]
                self.assertEqual((event["lineup"], event["node"]), (name, row.target))
                self.assertEqual(frames[-1]["t"]-release["at"], event["travel_ticks"])
                job, = utility_track(dict(header=game.header(), frames=frames), frames, XYZ)
                self.assertTrue(job["landed"])
                self.assertTrue(job["worldTrack"])
                self.assertTrue(job["refereeTrack"])
                self.assertEqual(job["path"][0][0],job["start"])
                self.assertEqual(job["path"][-1][0],job["end"])
                self.assertTrue(all(x[0]<y[0] for x,y in zip(job["path"],job["path"][1:])))
                self.assertEqual([p[1:] for p in job["path"]],[list(p[1:]) for p in track])
                self.assertEqual(job["end"], round((THROW_WINDUP+row.travel_ticks)*64/5))

    def test_measured_smoke_takes_priority_over_ground_substitution(self):
        from cs2_map import smoke_landing
        checked = 0
        for name,row in LINEUPS.items():
            if row.kind != "smoke" or smoke_landing(row.target)==row.target:
                continue
            start = min(row.sources)
            self.assertEqual(area_path(start,row.target,kind="smoke"),
                             area_path(start,row.target,kind="smoke",exact=True))
            self.assertEqual(throw_solution("smoke",start,row.target)[0],name)
            # An unregistered throw still uses the original ground rule.
            alternative = smoke_landing(row.target)
            self.assertEqual(area_path(alternative,row.target,kind="smoke"),
                             area_path(alternative,alternative,kind="smoke",exact=True))
            checked += 1
        self.assertGreater(checked,0)

    def test_recorded_fire_and_smoke_interaction(self):
        row = self.table["A_CAR_FIRE"]
        for smoked in (False,True):
            g = SeatGame(10,31)
            g.turn=BUY_TICKS
            place(g,0,7321)["fire"]=True
            guard=place(g,6,row["target"])
            if smoked:
                g.smoke[row["target"]]=g.turn+80
            prepare(g,["fire",row["target"]])
            for _ in range(row["travel_ticks"]-1):
                g.step({})
            self.assertEqual(guard["hp"],100)
            events=g.step({})["area_events"]
            self.assertEqual(events[0]["node"],9691)
            if smoked:
                self.assertEqual(events[1]["kind"],"extinguish")
                self.assertFalse(g.fires)
                self.assertEqual(guard["hp"],100)
            else:
                self.assertIn(9691,g.fires)
                self.assertEqual(guard["hp"],100)
                self.assertTrue(g.observe(6)["me"]["in_fire"])
                g.step({})
                self.assertEqual(guard["hp"],100)
                g.step({})
                self.assertEqual(guard["hp"],99)

    def test_no_steering_through_a_corner_or_legacy_rectangle(self):
        # Short enough for all four kinds and connected by a walking path.
        self.assertLess(math.dist(XYZ[62],XYZ[5758]),125)
        self.assertFalse(cover.clear(cover.eye(XYZ[62]),cover.eye(XYZ[5758])))
        for start,goal in ((62,5758),(485,4854),(6578,4854),(485,9031)):
            for kind in ("fire","he","smoke","flash"):
                unit=place(self.game,0,start)
                unit[kind]=1
                self.assertFalse(self.game.throw_path(kind,start,goal))
                self.game.start_throw(unit,kind,[goal])
                self.assertIsNone(unit["throwing"])
                self.assertEqual(unit[kind],1)
                self.assertFalse(self.game.throw_events)
            self.game.start_throw(unit,"smoke",[goal,"exact"])
            self.assertIsNone(unit["throwing"])
        self.assertFalse(throw_solution("fire",7321,9691,XYZ[485]))
        self.assertFalse(find_lineup("fire",7321,4854))
        self.assertFalse(find_lineup("fire",9691,7321))
        self.assertFalse(throw_solution("he",7321,9691))

    def test_recheck_after_leaving_region_and_retain_item_on_failure(self):
        u=place(self.game,0,7321)
        u["fire"]=True
        frames=prepare(self.game,["fire",9691],move=9691)
        self.assertEqual(frames[1]["throw_events"][0]["phase"],"prepare")
        self.assertGreater(u["speed_ups"],0)
        self.assertEqual(frames[-1]["throw_events"][0]["phase"],"cancel")
        self.assertTrue(u["fire"])
        self.assertFalse(self.game.airborne)
        self.assertEqual(u["hands_after_throw"],self.game.turn)
        self.assertEqual(u["gun_after_throw"],self.game.turn)

    def test_recheck_uses_release_clock_when_ordinary_throw_is_possible(self):
        g=self.game
        place(g,0,4669)["smoke"]=True
        self.assertEqual(find_lineup("smoke",4669,9173),"SMOKE_4669_9173")
        frames=prepare(g,["smoke",9173],move=9173)
        self.assertNotIn("lineup",frames[-1]["throw_events"][0])
        self.assertEqual(g.airborne[0]["lands"]-g.turn,SMOKE_TRAVEL_TICKS)

    def test_ordinary_throws_and_legacy_helpers(self):
        for kind in ("fire","smoke","he"):
            path=area_path(4107,1627,TRAVEL_TICKS[kind])
            self.assertEqual(len(path),TRAVEL_TICKS[kind]+1)
            self.assertEqual(path[-1],XYZ[1627][:2])
        self.assertFalse(area_path(485,SITES["A"],kind="fire"))
        self.assertEqual(len(area_path(7321,9691,TRAVEL_TICKS["fire"])),8)
        self.assertEqual(len(area_path(2954,9031,SMOKE_TRAVEL_TICKS)),29)
        self.assertEqual(len(flash_path(4107,1627)),FLASH_TICKS+1)
        self.assertEqual(len(area_path(7350,7350,kind="smoke")),SMOKE_TRAVEL_TICKS+1)
        self.assertFalse(self.game.valid_action("fire",["A_CAR_FIRE"]))

    def test_arc_clearance_and_feet_smoke(self):
        # Clear standing eye ray but overhead geometry cuts the flash arc.
        self.assertTrue(cover.clear(cover.eye(XYZ[38]),cover.eye(XYZ[44])))
        self.assertFalse(flash_path(38,44))
        g=self.game
        unit=place(g,0,4107)
        unit["smoke"]=True
        frames=prepare(g,["smoke"],move=1627)
        release,=frames[-1]["throw_events"]
        self.assertEqual(release["node"],unit["pos"])
        self.assertEqual(release["phase"],"release")
        self.assertNotIn("lineup",release)
        frames.extend(g.step({}) for _ in range(SMOKE_TRAVEL_TICKS))
        job,=utility_track(dict(header=g.header(),frames=frames),frames,XYZ)
        self.assertTrue(job["landed"])
        self.assertTrue(job["worldTrack"])
        self.assertTrue(all(x[0]<y[0] for x,y in zip(job["path"],job["path"][1:])))

    def test_partial_native_tape_preserves_full_flight_time(self):
        g = self.game
        place(g, 0, 8465)["smoke"] = True
        frames = prepare(g, ["smoke", 9985])
        frames.extend(g.step({}) for _ in range(12))
        job, = utility_track(dict(header=g.header(), frames=frames), frames, XYZ)
        self.assertFalse(job["landed"])
        self.assertEqual(job["end"], round((THROW_WINDUP+46)*64/5))
        self.assertLess(job["path"][-1][0], job["end"])


if __name__ == "__main__":
    unittest.main()

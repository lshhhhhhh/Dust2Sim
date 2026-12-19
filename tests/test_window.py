"""B-window and Mid Xbox traversal from seat orders to the SourceTV plan."""
import hashlib
import json
import math
from pathlib import Path
import sys
import unittest

from locomotion import Rail, advance, clear_jump
from map_dust2 import (B_WINDOW, EDGES, ENTRANCES, MID_DOORS, NAV, WALK_GOAL, XBOX, XYZ,
                       directions, navigation_path)
from seats import SeatGame
from team_buy import BUY_TICKS
import window_route as route

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "native"))
from record_demo import stage_round


class WindowTests(unittest.TestCase):
    def test_graph_and_board_agree(self):
        header = SeatGame(10, 42).header()
        self.assertEqual(header["navigation"], navigation_path())
        self.assertEqual(header["entrances"]["window"], B_WINDOW)
        self.assertEqual(ENTRANCES["window"], 9984)
        disk = json.loads((ROOT / header["navigation"]).read_bytes())
        self.assertEqual(disk, NAV)
        self.assertEqual(header["movement"]["sampled_edges"], disk["sampled_edges"])
        for n in route.NEW_NODES:
            self.assertEqual(WALK_GOAL[n], n)
            self.assertEqual(len(EDGES[n]), len(set(EDGES[n])))
            self.assertIn(n, directions(9905))
            self.assertIn(9905, directions(n))
        self.assertEqual(directions(5033)[9905], 9985)
        self.assertEqual(directions(9905)[2044], 5170)

    def test_checked_sweeps_and_blocked_takeoff(self):
        for (a, b), positions in route.TRACKS.items():
            with self.subTest(edge=(a,b)):
                start = Rail(a, a, 0., 0.)
                self.assertEqual(advance(start,b,200,200,{},lambda _:False), start)
                self.assertEqual(start.point(), positions[0])
                state = start
                for i,p in enumerate(positions[1:]):
                    state = advance(state,None if i else b,200,200,{},lambda _:True)
                    self.assertEqual(state.point(), p)
                    self.assertLessEqual(math.dist(p[:2],positions[i][:2])*4.4, 5.001)
                self.assertEqual(state.node,b)
                self.assertEqual(state.point(),tuple(XYZ[b]))

    def test_both_directions_and_demo(self):
        for origin, goal, launches in ((9905,5033,1), (2044,9905,2)):
            with self.subTest(start=origin):
                game = SeatGame(10, 423)
                for _ in range(BUY_TICKS):
                    game.step({})
                game.units[0]["pos"] = origin
                game.rails[0] = Rail(origin, origin, 0., 0.)
                game.coords[0] = tuple(XYZ[origin])
                frames = [game.frame()]
                for _ in range(25):
                    frames.append(game.step({0:{"action":["move",goal]}}))
                self.assertIn(B_WINDOW, [f["units"][0][4] for f in frames])
                self.assertEqual(frames[-1]["units"][0][4], goal)
                self.assertEqual(game.coords[0], tuple(XYZ[goal]))
                points = [tuple(XYZ[origin])]
                for f in frames[1:]:
                    points.extend(row[0] for row in f["ground_steps"])
                    points.append((*f["units"][0][:2],f["ground_z"][0]))
                for t, f in enumerate(frames[1:]):
                    for seat, offset, a, b, phase in f["sampled_motion"]:
                        if seat != 0 or phase:
                            continue
                        first = t*8 + offset//25
                        for delta, sample in enumerate(route.TRACKS[a,b]):
                            self.assertLess(math.dist(points[first+delta],sample),.00002)
                row = dict(header=game.header(),frames=frames,round_score=[0,0],reason="probe")
                data = dict(teams=["A","B"],rounds=[row])
                for cut in (0,1):
                    clip,_,_ = stage_round(data,1,0,5,{},source_frames=frames[cut:-1])
                    commands = clip[0]["jumpCommands"]
                    self.assertEqual(len(commands),launches-cut)
                    self.assertEqual(bool(clip[0]["airStart"]),bool(cut))
                    self.assertEqual(len(clip[0]["sampledPaths"][0]),7)
                    self.assertTrue(all(job[4]-job[0] > 30 for job in commands))


class XboxTests(unittest.TestCase):
    def test_two_attackers_ordered_over_xbox_on_the_same_tick(self):
        game = SeatGame(10, 423)
        for _ in range(BUY_TICKS):
            game.step({})
        for seat, node in enumerate((6927, 6950)):
            game.units[seat]["pos"] = node
            game.rails[seat] = Rail(node, node, 0., 0.)
            game.coords[seat] = tuple(XYZ[node])
        orders = {i: {"action": ["move", ENTRANCES["short"]]} for i in (0, 1)}
        trails = [[], []]
        for _ in range(45):
            game.step(orders)
            for i, trail in enumerate(trails):
                trail.append(game.units[i]["pos"])
        for trail in trails:
            # Both must climb the box and clear the wall in that order.
            self.assertLess(trail.index(XBOX), trail.index(7000))
            self.assertLess(trail.index(7000), trail.index(7021))

    def test_teammate_clips_final_landing_then_moves_away(self):
        game = SeatGame(10, 423)
        for _ in range(BUY_TICKS):
            game.step({})
        # The runner sees node 7003 as free of the landing, but the actual
        # teammate's feet still overlap a small part of the last sample.
        for i, rail in enumerate((Rail(XBOX, XBOX, 0., 0.), Rail(7000, 7003, .78, 0.))):
            game.units[i]["pos"] = rail.node
            game.rails[i] = rail
            game.coords[i] = rail.point()
        orders = {0: {"action": ["move", ENTRANCES["short"]]}}
        for _ in range(8):
            game.step(orders)
        self.assertIn(0, game.blocked)
        self.assertLess(game.coords[0][0], XYZ[7000][0])
        self.assertAlmostEqual((game.coords[1][0]-game.coords[0][0])*4.4, 32.)
        for _ in range(12):
            game.step({**orders, 1: {"action": ["move", ENTRANCES["short"]]}})
        self.assertGreater(game.coords[0][0], XYZ[7000][0])

    def test_last_fraction_of_each_track_settles_at_rest(self):
        for (a, b), samples in route.TRACKS.items():
            with self.subTest(edge=(a, b)):
                state = Rail(a, b, 1. - .2/(len(samples)-1), 0.)
                result = advance(state, b, 240, 240, {}, lambda _: True)
                self.assertEqual(result, Rail(a, b, 1., 0.))
                self.assertEqual(result.point(), samples[-1])

    def test_board_and_archived_navigation(self):
        board = json.loads(SeatGame(10, 423).encode(5))["board"]
        self.assertEqual(board["entrances"]["xbox"], XBOX)
        self.assertEqual(WALK_GOAL[XBOX], XBOX)
        self.assertEqual(board["navigation"], "dust2/" + route.GRAPH_FILE)
        raw = (ROOT / "dust2/navigation.json").read_bytes()
        archived = route.graph(raw, include_xbox=False)
        digest = hashlib.sha256(json.dumps(archived, separators=(",", ":")).encode())
        self.assertEqual(digest.hexdigest(), "94da6e6e51a33db795deb5d0931dd1f6e92a44a154d2be4ae77b898f90e5357c")
        self.assertNotEqual(archived["walk_goal"][XBOX], XBOX)
        self.assertEqual(len(archived["nodes"]), len(XYZ))

    def test_occupied_lip_blocks_launch(self):
        states = {i: Rail(n, n, 0., 0.) for i, n in [(5, 6927), (6, 3122)]}
        self.assertFalse(clear_jump((6927, 3122), 5, states, [5, 6]))
        self.assertTrue(clear_jump((6927, 3122), 5, states, [5]))

    def test_ct_navigation_and_native_jumps(self):
        short = ENTRANCES["short"]
        for start, end, via, duck in (
            (MID_DOORS, short, [6927, 3122, 7112, XBOX, 6749, 7000], [True, False, True]),
            (short, MID_DOORS, [7000, 6749, XBOX, 7177], [False]),
            (MID_DOORS, XBOX, [6927, 3122, 7112, XBOX], [True, False]),
        ):
            with self.subTest(start=start, end=end):
                game = SeatGame(10, 423)
                for _ in range(BUY_TICKS):
                    game.step({})
                game.units[5]["pos"] = start
                game.rails[5] = Rail(start, start, 0., 0.)
                game.coords[5] = tuple(XYZ[start])
                frames = [game.frame()]
                for _ in range(50):  # The old detour took 56 ticks.
                    frames.append(game.step({5: {"action": ["move", end]}}))
                    if game.coords[5] == tuple(XYZ[end]):
                        break
                self.assertEqual(game.coords[5], tuple(XYZ[end]))
                nodes = [f["units"][5][4] for f in frames]
                self.assertEqual(list(dict.fromkeys(n for n in nodes if n in via)), via)
                row = dict(header=game.header(), frames=frames, round_score=[0, 0], reason="probe")
                data = dict(teams=["A", "B"], rounds=[row])
                clip, _, _ = stage_round(data, 1, 0, None, {}, source_frames=frames)
                jobs = clip[0]["jumpCommands"]
                self.assertEqual([job[-1] == "duck" for job in jobs], duck)
                if start == MID_DOORS:
                    self.assertAlmostEqual(jobs[0][4] - jobs[0][0], 0.55 * 64, delta=1)
                    self.assertGreaterEqual(jobs[1][0] - jobs[0][4], 9)


if __name__ == "__main__":
    unittest.main()

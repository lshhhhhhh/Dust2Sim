"""B-window traversal from seat orders to the offline SourceTV recording plan."""
import json
import math
from pathlib import Path
import sys
import unittest

from locomotion import Rail, advance
from map_dust2 import (B_WINDOW, EDGES, ENTRANCES, NAV, WALK_GOAL, XYZ,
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


if __name__ == "__main__":
    unittest.main()

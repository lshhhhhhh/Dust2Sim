"""Opposing jumps to the same Xbox landing must stay reversible on the ground."""
import math
import unittest

from bodies import SCALE
from locomotion import Rail
from map_dust2 import XBOX, XYZ
from seats import SeatGame
from team_buy import BUY_TICKS


class XboxLandingTests(unittest.TestCase):
    def test_opposing_approaches(self):
        # 423 favors seat 0, 421 favors seat 1. A jump in flight always wins.
        for seed, delay, winner in [(423, d, 0) for d in range(7)] + [(421, 0, 1), (421, 1, 0)]:
            with self.subTest(seed=seed, delay=delay):
                game = SeatGame(10, seed)
                for _ in range(BUY_TICKS):
                    game.step({})
                origin = (7000, XBOX)
                wall = 6749
                for i, node in enumerate(origin):
                    game.units[i]["pos"] = node
                    game.rails[i] = Rail(node, node, 0., 0.)
                    game.coords[i] = tuple(XYZ[node])

                for tick in range(60):
                    goals = (7112, 7003) if tick < 20 else (7003, 7112)
                    frame = game.step({i: {"action": ["move", node]} for i, node in enumerate(goals)
                                       if i == 0 or tick >= delay})
                    for points in [*frame["ground_steps"], game.coords]:
                        # The rails are collinear and both hulls overlap in height.
                        self.assertGreaterEqual(abs(points[0][0] - points[1][0]) * SCALE, 32 - .001)
                    if tick == 19:
                        # Rail.node alone reports the destination long before touchdown.
                        self.assertLess(math.dist(game.coords[winner], XYZ[wall]), 1e-5)
                        self.assertLess(math.dist(game.coords[1-winner], XYZ[origin[1-winner]]), 1e-5)
                self.assertFalse(game.blocked.intersection((0, 1)))
                for i, target in enumerate((7003, 7112)):
                    self.assertLess(math.dist(game.coords[i], XYZ[target]), 1e-5)

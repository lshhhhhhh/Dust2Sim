"""Public Python contract for the native referee."""
from importlib.machinery import EXTENSION_SUFFIXES
import unittest

import contacts
import lateral
import locomotion
from map_dust2 import SITES, directions, routing
from seats import SeatGame
from team_buy import BUY_TICKS


class NativeRefereeTests(unittest.TestCase):
    def test_module_names_and_original_python_api(self):
        import importlib
        from pathlib import Path
        import json
        import _dust2sim_physics as engine
        release = json.loads((Path(__file__).resolve().parents[1] / "release.json").read_bytes())
        self.assertEqual(engine.__version__, release["version"])
        for name in ("_dust2sim_physics", "contacts", "locomotion", "league", "game", "seats",
                     "pro_aim", "cover", "lateral", "c4_blast", "loadout", "team_buy",
                     "target_clock", "tracking", "tracking_state", "item_state", "ramp_ground",
                     "slide_ground", "utility_lineups", "shot_profile", "bodies"):
            module = importlib.import_module(name)
            self.assertTrue(module.__file__.endswith(tuple(EXTENSION_SUFFIXES)), name)
        target = SITES["A"]
        toward, costs = routing(target)
        self.assertIs(directions(target), toward)
        self.assertIs(type(toward), dict)
        self.assertIs(type(costs), dict)
        self.assertEqual(list(toward), list(costs))
        game = SeatGame(10, 117)
        for _ in range(BUY_TICKS):
            game.step({})
        self.assertIsInstance(game.rails[0], locomotion.Rail)
        self.assertEqual(game.decode(0, '{"action":["move",123]}')["action"], ["move", 123])

    def test_sparse_ids_and_simultaneous_faces(self):
        w = contacts.WIDTH
        a, b = (0., 0., 0.), (w+1, w+1, 0.)
        motion = (2., 2., 0.)
        hit = contacts.first_contact(a, motion, b, contacts.ZERO, 1.)
        self.assertAlmostEqual(hit[0], .5)
        self.assertEqual(hit[1], [0, 1])
        paths = contacts.solve({2: a, 9: b}, {2: motion, 9: b}, [9, 2], lambda *args: True)
        self.assertEqual(list(paths), [2])
        position, velocity = contacts.sample(paths[2], 1.)
        self.assertAlmostEqual(position[0], 1.)
        self.assertAlmostEqual(position[1], 1.)
        self.assertEqual(velocity, contacts.ZERO)

    def test_strafe_preserves_numeric_types_at_bounds(self):
        for target in (8, 8., -8, -8.):
            position, speed = lateral.drive(target, 0., target, 240, 240, -8, 8)
            self.assertEqual(position, target)
            self.assertIs(type(position), type(target))
            self.assertEqual(speed, 0.)
        for direction in (-1, 1):
            position, _ = lateral.drive(direction*7.9, direction*240., None, 240, 240, -8, 8)
            self.assertIs(type(position), int)
            self.assertEqual(position, direction*8)

"""Regression tests from a decision in the referee to a SourceTV cue."""
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from pro_aim import MODELS

from league import bearing
from loadout import new_half
from locomotion import Rail
from map_dust2 import XYZ
from seats import SeatGame
from team_buy import BUY_TICKS

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "native"))
from record_demo import stage_round


def game_with_awp():
    game = SeatGame(10, 47, [new_half(8000), new_half(8000)])
    game.step({7: dict(action=["buy", "awp"])})
    for _ in range(BUY_TICKS-1):
        game.step({})
    return game


def plan(game, frames):
    row = dict(header=game.header(), frames=frames)
    data = json.loads(json.dumps(dict(teams=["A", "B"], rounds=[row])))
    return stage_round(data, 1, 0, None, {})[0]


class ReplayStateTests(unittest.TestCase):
    def test_scope_is_absent_from_the_gameplay_protocol(self):
        game = game_with_awp()
        self.assertFalse(game.valid_action("scope", [True]))
        self.assertNotIn("scoped", game.observe(7)["me"])
        self.assertNotIn("scoped_awp_ups", game.header()["movement"])
        self.assertNotIn("awp_hold_angle", game.header())
        release = json.loads((Path(__file__).resolve().parents[1]/"release.json").read_bytes())
        self.assertEqual(game.header()["rules_revision"], release["rules_revision"])
        for action in (["hold", 3498], ["move", 3498], ["switch"]):
            frame = game.step({7: dict(action=action)})
            self.assertNotIn("scoped", frame)
            self.assertNotIn("shot_scoped", frame)

    def test_visible_awp_uses_fitted_model_without_a_scope_action(self):
        game = game_with_awp()
        for seat, node in ((7, 3498), (3, 1217)):
            game.units[seat]["pos"] = node
            game.rails[seat] = Rail(node, node, 0., 0.)
            game.coords[seat] = tuple(XYZ[node])
        game.units[7]["yaw"] = bearing(3498, 1217)
        frames = [game.frame()]
        u, v = game.units[7], game.units[3]
        with patch("pro_aim.probability", return_value=.37) as probability:
            self.assertAlmostEqual(game.hit_chance(u, v), .37)
            self.assertIs(probability.call_args.args[0], MODELS["AWP"])
            probability.reset_mock()
            frames.append(game.step({7: dict(action=["shoot", 3])}))
            self.assertIs(probability.call_args.args[0], MODELS["AWP"])
        self.assertEqual(len(frames[1]["shots"]), 1)
        clip = plan(game, frames)
        self.assertEqual(clip[0]["scopeSource"], "presentation")
        self.assertEqual(clip[0]["scopeCommands"], [[-16, 7, True]])
        self.assertEqual(clip[0]["scopeShots"], [[0, 7, True]])
        self.assertEqual(clip[0]["fire"][0][:2], [0, 7])

    def test_takeoff_crossed_between_snapshots(self):
        game = game_with_awp()
        frames = [game.frame()] + [game.step({}) for _ in range(6)]
        for frame, node in zip(frames, (1503, 1503, 10306, 10307, 10308, 4416, 4416)):
            frame["units"][8][:2] = [720.67, 211.65] if node == 1503 else list(XYZ[node][:2])
            frame["units"][8][4] = node
        clip = plan(game, frames)
        self.assertTrue(clip[0]["hullWalk"])
        self.assertEqual(len(clip[1]["groundSteps"]), 7)
        jump, = clip[0]["jumpCommands"]
        self.assertEqual(jump[:2], [13, 8])
        self.assertEqual(jump[4], 64)
        self.assertEqual([i for i,f in enumerate(clip) if 8 in f.get("jumping",())], [1,2,3,4])
        frames[1]["units"][8][:2] = [600., 211.65]
        self.assertFalse(plan(game, frames)[0]["jumpCommands"])

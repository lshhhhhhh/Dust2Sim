"""Regression tests from a decision in the referee to a SourceTV cue."""
import json
from pathlib import Path
import sys
import unittest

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
    def test_scope_at_trigger_matches_observation_and_recording(self):
        for enabled in (False, True):
            with self.subTest(scoped=enabled):
                game = game_with_awp()
                for seat, node in ((7, 3498), (3, 1217)):
                    game.units[seat]["pos"] = node
                    game.rails[seat] = Rail(node, node, 0., 0.)
                    game.coords[seat] = tuple(XYZ[node])
                game.units[7]["yaw"] = bearing(3498, 1217)
                frames = [game.frame()]
                action = game.decode(7, json.dumps(dict(action=["scope", enabled])))
                frames.append(game.step({7: action}))
                self.assertEqual(game.observe(7)["me"]["scoped"], enabled)
                frames.append(game.step({7: dict(action=["shoot", 3])}))
                self.assertEqual(frames[-1]["shot_scoped"], [enabled])
                self.assertEqual(frames[1]["shot_scoped"], [])
                clip = plan(game, frames)
                self.assertEqual(clip[0]["scopeCommands"], [[0, 7, True]] if enabled else [])
                self.assertEqual(clip[0]["scopeShots"], [[13, 7, enabled]])

    def test_hold_does_not_zoom_and_switch_clears_scope(self):
        game = game_with_awp()
        frames = [game.frame()]
        for action in (["hold", 3498], ["scope", True], ["hold", 3498], ["switch"]):
            frames.append(game.step({7: dict(action=action)}))
        self.assertEqual([f["scoped"] for f in frames], [[], [], [7], [7], []])
        self.assertEqual(plan(game, frames)[0]["scopeCommands"], [[13, 7, True], [38, 7, False]])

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

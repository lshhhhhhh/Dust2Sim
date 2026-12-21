"""A prepared, centred AWP gets a better shot, not an automatic kill."""
import math
import unittest
from unittest.mock import patch

import cover
import league
from loadout import new_half
from locomotion import Rail
from map_dust2 import XYZ
from seats import SeatGame
from team_buy import BUY_TICKS


def duel(origin=412, target=4224, gap=0.):
    game = SeatGame(10, 2, [new_half(8000), new_half(8000)])
    game.step({7: dict(action=["buy", "awp"])})
    for _ in range(BUY_TICKS - 1):
        game.step({})
    for seat, node in ((7, origin), (3, target)):
        game.units[seat]["pos"] = node
        game.rails[seat] = Rail(node, node, 0., 0.)
        game.coords[seat] = tuple(XYZ[node])
    shooter, target_unit = game.units[7], game.units[3]
    shooter["yaw"] = league.bearing(origin, target) + gap
    return game, shooter, target_unit


class HeldAWPTests(unittest.TestCase):
    def test_settled_chance_is_used_by_observer_and_live_shot(self):
        game, u, v = duel()
        self.assertEqual(len(game.player_points(u, v)), 4)
        distance = math.dist(game.coords[7][:2], game.coords[3][:2]) * cover.SCALE
        self.assertAlmostEqual(distance, 1325, delta=1)
        self.assertLess(game.hit_chance(u, v), .99)  # No preceding hold yet.
        game.step({})
        state = game.rng.getstate()
        for _ in range(2):
            info = next(c for c in game.observe(7)["contacts"] if c["id"] == 3)
            self.assertEqual(info["hit_pct"], 99)
            self.assertAlmostEqual(game.hit_chance(u, v), .99)
        self.assertEqual(state, game.rng.getstate())
        # Seed 2 draws 0.956..., above the original fitted chance.
        frame = game.step({7: dict(action=["shoot", 3])})
        self.assertTrue(frame["shots"][0][-1])

    def test_partial_uses_fit_and_smoke_has_no_awp_bonus(self):
        game, u, v = duel(3498, 1217)
        game.step({})
        self.assertEqual(len(game.player_points(u, v)), 1)
        with patch("pro_aim.probability", return_value=.4):
            self.assertAlmostEqual(game.hit_chance(u, v), .4)
        game, u, v = duel()
        game.step({})
        game.smoke[v["pos"]] = game.turn + 90
        self.assertFalse(game.sees_player(u, v))
        self.assertFalse(game.can_target(u, v))
        # This sightline exceeds the 800-unit hearing radius. Even a previously
        # heard position cannot get a held-AWP bonus after retreating this far.
        with patch("pro_aim.probability", side_effect=AssertionError("visual fit")):
            self.assertAlmostEqual(game.body_chance(u, v, None, ignore_smoke=True), .05)

    def test_auto_turn_and_recent_movement_do_not_count_as_holding(self):
        game, u, v = duel(gap=10.)
        game.step({7: dict(action=["look", round(league.bearing(412, 4224))])})
        # Centre the final sample without erasing the earlier turn.
        u["yaw"] = league.bearing(412, 4224)
        with patch("pro_aim.probability", return_value=.4):
            self.assertAlmostEqual(game.hit_chance(u, v), .4)
            game.step({})
            self.assertAlmostEqual(game.hit_chance(u, v), .99)
            u["speed_ups"] = 40.
            self.assertAlmostEqual(game.hit_chance(u, v), .4)
            u["speed_ups"] = 0.
            _, people, _ = game.view_samples[-4]
            pos, yaw, up, blind = people[7]
            people[7] = ((pos[0] + 1, *pos[1:]), yaw, up, blind)
            self.assertAlmostEqual(game.hit_chance(u, v), .4)

    def test_aim_falloff_and_penalties(self):
        chances = []
        for gap in (0., .06, .18, .36):
            game, u, v = duel(gap=gap)
            game.step({})
            with patch("pro_aim.probability", return_value=.4):
                chances.append(game.hit_chance(u, v))
        self.assertEqual(chances[0], .99)
        self.assertAlmostEqual(chances[-1], .4)
        self.assertTrue(all(a > b for a, b in zip(chances, chances[1:])))
        game, u, v = duel()
        game.step({})
        self.assertAlmostEqual(game.hit_chance(u, v, steadiness=50), .99 * .5)
        u["distracted_until"] = game.turn + 1
        self.assertAlmostEqual(game.hit_chance(u, v), .99 * .8)
        u["distracted_until"] = 0
        u["blind_until"], u["flash_fade_until"] = game.turn - 1, game.turn + 1
        self.assertAlmostEqual(game.hit_chance(u, v), .99 * .5)


if __name__ == "__main__":
    unittest.main()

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
    def test_calibrated_hold_and_crossing_are_separate(self):
        game, u, v = duel()
        game.step({})
        unprepared = game.hit_chance(u, v)
        game.step({})
        self.assertEqual(game.shot_angles(u,v,"recent")[0], "awp_hold")
        self.assertEqual(game.posted_trigger(u,v), "awp")
        centred = game.hit_chance(u,v)
        self.assertGreater(centred, unprepared)
        self.assertAlmostEqual(centred, .9289, places=3)
        state = game.rng.getstate()
        v["speed_ups"] = 100.
        moving = game.hit_chance(u,v)
        self.assertLess(moving, centred)
        info = next(c for c in game.observe(7)["contacts"] if c["id"]==3)
        self.assertEqual(info["hit_pct"], round(100*moving))
        self.assertEqual(state,game.rng.getstate())
        with patch.object(game,"shot_angles",return_value=("awp_hold",.7,.7)):
            self.assertLess(game.hit_chance(u,v),moving)

    def test_approaching_sniper_gets_time_but_no_held_accuracy(self):
        import target_clock,pro_aim
        game,u,v=duel()
        game.step({})
        game.step({})
        u["speed_ups"]=145.
        self.assertEqual(game.posted_trigger(u,v),"awp_peek")
        self.assertEqual(target_clock.delay(pro_aim.TIMING,0.,1325.,"awp_peek"),297)
        self.assertNotEqual(game.shot_angles(u,v,"recent")[0],"awp_hold")
        u["speed_ups"]=0.
        game.last_fire[7,"awp"]=game.turn*league.TICK_MS-1455
        self.assertNotEqual(game.shot_angles(u,v,"recent")[0],"awp_hold")
        game.last_fire.clear()
        u["flash_fade_until"]=game.turn
        self.assertNotEqual(game.shot_angles(u,v,"recent")[0],"awp_hold")

    def test_hold_timing_uses_contiguous_sight(self):
        game,u,v=duel()
        game.smoke[v["pos"]]=game.turn+30
        game.step({})
        game.step({})
        game.smoke.clear()
        start=game.turn*league.TICK_MS
        order={7:dict(action=["shoot",3])}
        self.assertFalse(game.step(order)["shots"])
        lock=game.aim_clock.focus[7]
        self.assertEqual(lock.start,start)
        frame=game.step(order)
        self.assertEqual(frame["shot_offsets_ms"],[lock.deadline-start-league.TICK_MS])

    def test_settled_chance_is_used_by_observer_and_live_shot(self):
        game, u, v = duel()
        self.assertEqual(len(game.player_points(u, v)), 4)
        distance = math.dist(game.coords[7][:2], game.coords[3][:2]) * cover.SCALE
        self.assertAlmostEqual(distance, 1325, delta=1)
        game.step({})
        state = game.rng.getstate()
        from pro_aim import MODELS, probability
        model = MODELS["AWP"]
        angles = game.shot_angles(u, v, model["kind"])
        self.assertAlmostEqual(angles[1], 0.)
        p = probability(model, distance, 0, 0, 4, *angles)
        for _ in range(2):
            info = next(c for c in game.observe(7)["contacts"] if c["id"] == 3)
            self.assertEqual(info["hit_pct"], round(100*p))
            self.assertAlmostEqual(game.hit_chance(u, v), p)
        self.assertEqual(state, game.rng.getstate())
        with patch.object(game.rng, "random", return_value=(p+1)/2):
            frame = game.step({7: dict(action=["shoot", 3])})
        self.assertFalse(frame["shots"][0][-1])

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

    def test_first_shot_uses_yaw_history(self):
        game, u, v = duel(gap=10.)
        game.step({7: dict(action=["look", round(league.bearing(412, 4224))])})
        u["yaw"] = league.bearing(412, 4224)
        with patch("pro_aim.probability", return_value=.4):
            self.assertAlmostEqual(game.hit_chance(u, v), .4)
            game.step({})
            self.assertAlmostEqual(game.hit_chance(u, v), .4)
        with patch.object(game, "shot_angles", return_value=("unknown", 0., 0.)):
            centred = game.hit_chance(u, v)
        with patch.object(game, "shot_angles", return_value=("unknown", 5., 15.)):
            self.assertLess(game.hit_chance(u, v), centred)

    def test_aim_falloff_and_penalties(self):
        game, u, v = duel()
        game.step({})
        p = game.hit_chance(u, v)
        self.assertAlmostEqual(game.hit_chance(u, v, steadiness=50), p * .5)
        u["distracted_until"] = game.turn + 1
        self.assertAlmostEqual(game.hit_chance(u, v), p)
        u["distracted_until"] = 0
        u["blind_until"], u["flash_fade_until"] = game.turn - 1, game.turn + 1
        self.assertAlmostEqual(game.hit_chance(u, v), p * .5)


if __name__ == "__main__":
    unittest.main()

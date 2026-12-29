"""Run on each installed map with CS2SIM_MAP selected before import."""
import json
import unittest

from cs2_map import MAP, WALK_GOAL, XYZ
from game import TICK_MS
from league import THROW_REDRAW, THROW_WINDUP
from seats import SeatGame
from team_buy import BUY_TICKS
from utility_lineups import LINEUPS, find_lineup, world_track
from weapon_loot import switch_delay


class ThrowMovement(unittest.TestCase):
    def setUp(self):
        examples = {"dust2": (6578, 7321, "A_CAR_FIRE"),
                    "inferno": (1940, 2183, "CT_BANANA_FLASH")}
        if MAP not in examples:
            self.skipTest("No measured approach for this pack")
        self.start, self.goal, self.name = examples[MAP]
        self.row = LINEUPS[self.name]
        self.g = SeatGame(10, 31)
        self.g.turn = BUY_TICKS
        self.u = self.g.units[0]
        self.place(0, self.start)
        self.u[self.row.kind] = 1

    def place(self, seat, pos):
        self.g.units[seat]["pos"] = pos
        self.g.coordinate(self.g.units[seat])

    def tick(self, *args):
        cmd = self.g.decode(0, json.dumps(dict(action=args)))
        return self.g.step({0: cmd})

    def cast(self):
        result = self.tick(self.row.kind, self.row.target)
        self.assertEqual([e["phase"] for e in result["throw_events"]], ["prepare"])

    def finish(self, *order):
        for _ in range(45):
            f = self.tick(*(order or ("wait",)))
            if f["throw_events"]:
                event, = f["throw_events"]
                return event
        self.fail("No release or cancellation")

    def verify(self, event, name):
        row = LINEUPS[name]
        self.assertEqual(event["phase"], "release")
        self.assertEqual(event["lineup"], name)
        self.assertEqual(event["world_track"], world_track(name))
        self.assertEqual(event["travel_ticks"], row.travel_ticks)
        self.assertEqual(event["speed_ups"], self.u["speed_ups"])
        self.assertEqual(find_lineup(row.kind,self.u["pos"],row.target,self.g.coordinate(self.u)),name)
        self.assertFalse(self.u[row.kind])
        self.assertIsNone(self.u["throwing"])
        self.assertEqual(self.u["hands_after_throw"], self.g.turn + THROW_REDRAW)
        self.assertEqual(self.u["gun_after_throw"], self.g.turn + switch_delay(self.u))

    def test_standing_throw_does_not_move_or_rearm(self):
        self.place(0, self.goal)
        start = self.g.turn
        self.cast()
        self.assertEqual(self.u["throwing"]["release"],start + THROW_WINDUP)
        event = self.finish()
        self.verify(event, self.name)
        self.assertEqual(event["at"], start + THROW_WINDUP)
        self.assertEqual(event["speed_ups"], 0)
        self.assertEqual(self.u["pos"], self.goal)

    def test_no_autorouting_from_rest(self):
        # A distant recorded landing does not authorize travelling there.
        self.u["smoke"] = True
        target = next(r.target for r in LINEUPS.values() if r.kind == "smoke"
                      and self.start not in r.sources and
                      sum((x-y)**2 for x,y in zip(XYZ[self.start],XYZ[r.target])) > 450**2
                      and not find_lineup("smoke",self.start,r.target))
        f = self.tick("smoke",target,"exact")
        self.assertFalse(f["throw_events"])
        self.assertIsNone(self.u["throwing"])
        self.assertEqual(self.u["pos"], self.start)

    def test_move_and_single_cast_release_on_the_approach(self):
        self.tick("move", self.goal)
        self.assertNotIn(self.name, self.g.observe(0)["me"]["lineups"])
        t = self.g.turn
        self.cast()
        pending = self.g.observe(0)["me"]["throwing"]
        self.assertEqual(pending["lineup"], self.name)
        pending["release"] = -1
        event = self.finish()
        self.verify(event, self.name)
        self.assertGreater(event["at"],t + THROW_WINDUP)
        self.assertGreater(event["speed_ups"],0)
        self.assertFalse(event["walking"])

    def test_walk_keeps_pace_aim_and_silence(self):
        self.tick("walk", self.goal, self.row.target)
        self.cast()
        self.assertEqual(self.g.moving_preaim[0], self.row.target)
        self.assertIn(0, self.g.walking)
        event = self.finish()
        self.verify(event, self.name)
        self.assertTrue(event["walking"])
        self.assertGreater(event["speed_ups"],0)
        self.assertNotIn(0, self.g.footstep_nodes)

    def test_strafe_keeps_focus_even_when_throw_command_is_repeated(self):
        self.tick("strafe", self.goal, self.start)
        self.cast()
        self.assertEqual(self.g.moving_preaim[0], self.start)
        self.verify(self.finish(self.row.kind,self.row.target), self.name)
        self.assertEqual(self.g.moving_preaim[0], self.start)

    def test_new_movement_beats_earlier_motion(self):
        self.tick("move", self.goal)
        self.cast()
        event = self.finish("walk", self.goal)
        self.verify(event, self.name)
        self.assertTrue(event["walking"])

    def test_start_standing_finish_moving_and_drop_at_actual_feet(self):
        self.u["smoke"] = True
        self.tick("smoke")
        event = self.finish("move", self.goal)
        self.assertEqual(event["phase"], "release")
        self.assertGreater(event["speed_ups"],0)
        self.assertNotEqual(self.start, event["node"])
        self.assertEqual(self.u["pos"],event["node"])

    def test_braking_away_from_the_source_cancels_and_keeps_item(self):
        self.tick("move", self.goal)
        self.cast()
        event = self.finish("hold", self.goal)
        self.assertEqual(event["phase"], "cancel")
        self.assertIsNone(self.u["throwing"])
        self.assertTrue(self.u[self.row.kind])

    def test_interrupt_cannot_shoot_immediately(self):
        self.tick("move", self.goal)
        self.cast()
        turn = self.g.turn
        f = self.tick("shoot", 5)
        self.assertEqual([e["phase"] for e in f["throw_events"]], ["cancel"])
        self.assertFalse(f["shots"])
        self.assertIsNone(self.u["throwing"])
        self.assertTrue(self.u[self.row.kind])
        self.assertEqual(self.u["gun_after_throw"],turn + switch_delay(self.u))
        self.assertGreaterEqual(self.g.next_shot_ms[0], self.u["gun_after_throw"] * TICK_MS)

    def test_death_cancels_preparation(self):
        self.tick("move", self.goal)
        self.cast()
        self.u["hp"] = 0
        f = self.g.step({})
        self.assertEqual([e["phase"] for e in f["throw_events"]], ["cancel"])
        self.assertFalse(self.g.flashes or self.g.airborne)

    def test_catalogue_release_checks_still_apply_at_all_sources(self):
        for name, row in LINEUPS.items():
            for n in row.sources:
                self.assertEqual(WALK_GOAL[n], n)
                self.assertEqual(find_lineup(row.kind,n,row.target,XYZ[n]),name)

    @unittest.skipUnless(MAP == "dust2", "Dust II A long")
    def test_stopped_at_release_even_if_running_when_the_pin_was_pulled(self):
        self.place(0,7124)
        self.tick("move",self.goal)
        self.assertGreater(self.u["speed_ups"],0)
        self.cast()
        event = self.finish()
        self.verify(event,self.name)
        self.assertEqual(event["speed_ups"],0)

    @unittest.skipUnless(MAP == "dust2", "Dust II A long")
    def test_blocked_by_teammate_without_retargeting(self):
        self.place(1,6811)
        self.tick("move",self.goal)
        self.cast()
        blocked = False
        for _ in range(24):
            f = self.g.step({})
            if self.g.observe(0)["me"]["move_blocked"]:
                blocked = True
                self.assertTrue(self.u["fire"])
                self.assertEqual(self.u["throwing"]["lineup"],self.name)
            if not self.u["fire"]:
                break
        self.assertTrue(blocked)
        self.verify(f["throw_events"][-1],self.name)

    @unittest.skipUnless(MAP == "dust2", "Dust II A long")
    def test_route_through_source_can_release_before_movement_goal(self):
        self.assertNotIn(7339,self.row.sources)
        self.tick("move",7339)
        self.cast()
        event = self.finish()
        self.verify(event,self.name)
        self.assertGreater(event["speed_ups"],0)

    @unittest.skipUnless(MAP == "dust2", "Dust II T spawn")
    def test_two_setups_at_same_landing_prefer_the_movement_goal(self):
        self.place(0,87)
        self.u["smoke"] = True
        self.tick("move",66)
        self.tick("smoke",7813)
        self.verify(self.finish(),"T_MID_SMOKE")


if __name__ == "__main__":
    unittest.main()

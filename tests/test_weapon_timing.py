"""First legal integer millisecond. CS2 2000955, scripts/weapons.vdata."""
import unittest

from game import TICK_MS
from league import bearing, THROW_WINDUP
from locomotion import held_speed
from test_weapon_loot import live, order, place
from loadout import magazine, weapon_side

SPECS = (
    (0, "pistol", "Glock-18", 1000, 2267),
    (5, "pistol", "USP-S", 1000, 2200),
    (0, "smg", "MAC-10", 1000, 2567),
    (5, "smg", "MP9", 1200, 2134),
    (0, "rifle", "AK-47", 1000, 2467),
    (5, "rifle", "M4A4", 1134, 3067),
    (0, "awp", "AWP", 1267, 3667),
    (0, "deagle", "Desert Eagle", 1000, 2200),
)


def setup_duel(seat, item):
    g = live({seat: item} if item != "pistol" else {})
    enemy = 6 if seat == 0 else 1
    place(g, seat, 708)
    place(g, enemy, 1053)
    g.units[seat]["yaw"] = bearing(708, 1053)
    return g, g.units[seat], enemy


class WeaponTiming(unittest.TestCase):
    def test_immediate_firearm_return_after_throw(self):
        for seat, gun, name, draw, _ in SPECS:
            with self.subTest(name=name):
                g, u, enemy = setup_duel(seat, gun)
                u["smoke"] = True
                start = g.turn
                g.step(order(g, seat, "smoke"))
                self.assertEqual(held_speed(u), 245)
                for _ in range(THROW_WINDUP-1):
                    g.step({})
                self.assertEqual(g.throw_events[0]["phase"], "release")
                self.assertEqual(g.turn, start+THROW_WINDUP)
                self.assertEqual(g.next_shot_ms[seat], g.turn*TICK_MS+draw)
                self.assertEqual(g.observe(seat)["me"]["ready"], g.turn+draw//TICK_MS)

    def test_another_grenade_can_interrupt_the_firearm_return(self):
        g, u, _ = setup_duel(5, "awp")
        u["smoke"] = True
        g.step(order(g, 5, "smoke"))
        for _ in range(THROW_WINDUP):
            g.step({})
        self.assertLess(g.turn*TICK_MS, g.next_shot_ms[5])
        u["flash"] = 1
        g.step(order(g, 5, "flash", u["pos"]))
        self.assertEqual(u["throwing"]["kind"], "flash")

    def test_draw_and_tactical_reload(self):
        for seat, gun, name, draw, reload_ms in SPECS:
            for reload in (False, True):
                with self.subTest(name=name, reload=reload):
                    g, u, enemy = setup_duel(seat, gun)
                    self.assertEqual(g.model_name(u), name)
                    timing = g.header()["weapon_timing"]
                    self.assertEqual(timing["deploy_ms"][name], draw)
                    self.assertEqual(timing["reload_ms"][name], reload_ms)
                    capacity = magazine(gun, weapon_side(u))
                    reserve = u["reserve"][gun]
                    if reload:
                        u["ammo"][gun] -= 1
                    else:
                        g.step(order(g, seat, "knife"))
                    start = g.turn
                    g.step(order(g, seat, "reload" if reload else "switch"))
                    ms = reload_ms if reload else draw
                    window = start + ms // TICK_MS
                    self.assertEqual(g.observe(seat)["me"]["ready"], window)
                    self.assertEqual(g.next_shot_ms[seat], start*TICK_MS+ms)
                    while g.turn < window:
                        frame = g.step(order(g, seat, "shoot", enemy))
                        self.assertFalse(frame["shots"])
                    self.assertEqual(u["ammo"][gun], capacity)
                    self.assertEqual(u["reserve"][gun], reserve - (capacity if reload else 0))
                    frame = g.step(order(g, seat, "shoot", enemy))
                    self.assertTrue(frame["shots"])
                    self.assertEqual(frame["shot_offsets_ms"][0], ms % TICK_MS)

    def test_r20_switch_windows(self):
        # Bronze R20. Both counterfactual shots are earlier than the deploy limit.
        for seat, offsets, duration in [(0, (258,358), 1000), (5, (438,), 1134)]:
            g, unit, enemy = setup_duel(seat, "rifle")
            g.step(order(g, seat, "knife"))
            start = g.turn
            g.step(order(g, seat, "switch"))
            for offset in offsets:
                self.assertLess(start*TICK_MS + offset, g.next_shot_ms[seat])
            for _ in range(duration//TICK_MS-1):
                self.assertFalse(g.step(order(g, seat, "hold", g.units[enemy]["pos"]))["shots"])
            frame = g.step(order(g, seat, "shoot", enemy))
            self.assertEqual((g.turn-start-1)*TICK_MS + frame["shot_offsets_ms"][0], duration)

    def test_opposing_variant_and_last_magazine(self):
        g, u, enemy = setup_duel(0, "pistol")
        u["secondary_side"] = 1
        u["ammo"]["pistol"] = 2
        u["reserve"]["pistol"] = 12
        start = g.turn
        g.step(order(g, 0, "reload"))
        self.assertEqual(g.next_shot_ms[0], start*TICK_MS+2200)
        for _ in range(10):
            g.step(order(g, 0, "reload"))
        self.assertEqual((u["ammo"]["pistol"],u["reserve"]["pistol"]), (12,0))
        u["ammo"]["pistol"] = 0
        g.step(order(g, 0, "reload"))
        self.assertFalse(u["reload_at"])
        self.assertFalse(g.step(order(g, 0, "shoot", enemy))["shots"])

    def test_enemy_m4_deploy_after_pickup(self):
        g = live({5:"rifle"})
        for i in (0,5):
            place(g, i, 708)
        g.take_damage(g.units[5], 999)
        g.step({})
        u = g.units[0]
        self.assertEqual(g.model_name(u), "M4A4")
        self.assertEqual(g.next_shot_ms[0], g.turn*TICK_MS+1134)
        self.assertEqual(u["weapon_action_turn"], g.turn + 6)

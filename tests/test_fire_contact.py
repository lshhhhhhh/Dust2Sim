"""Exercise private hazard feedback through the seat protocol and team API."""
import json
import math
import unittest

from league import FIRE_RADIUS, XYZ, bearing, in_patch
from loadout import new_half
from locomotion import Rail
from map_dust2 import SITES
from seats import SeatGame
from team_buy import BUY_TICKS


def place(g, seat, node):
    g.units[seat]["pos"] = node
    g.rails[seat] = Rail(node, node, 0., 0.)
    g.coords[seat] = XYZ[node]


class HazardFeedback(unittest.TestCase):
    def setUp(self):
        g = self.g = SeatGame(10, 47, [new_half(800), new_half(800)])
        for _ in range(BUY_TICKS):
            g.step({})
        self.origin = SITES["B"]
        self.far = SITES["A"]
        self.node = next(n for n, xyz in enumerate(XYZ)
                         if 4 < math.dist(XYZ[self.origin], xyz) < FIRE_RADIUS
                         and in_patch(n, self.origin, FIRE_RADIUS))
        place(g, 6, self.origin)
        self.u = g.units[6]
        self.u["yaw"] = (bearing(self.origin, self.node) + 180) % 360
        self.assertFalse(g.node_in_view(self.u, self.node))

    def me(self, seat=6):
        return json.loads(self.g.encode(seat))["me"]

    def test_contact_is_private_and_outlasts_leaving_fire(self):
        g, n = self.g, self.node
        self.assertTrue(g.header()["fire_contact"])
        self.assertTrue(g.header()["damage_taken"])
        g.units[7]["blind_until"] = g.turn + 20
        self.u["blind_until"] = g.turn + 20
        deadline = g.turn + 4
        g.fires[n] = (0, deadline)
        g.step({})
        me = self.me()
        zone = dict(kind="fire", node=n, until=deadline)
        self.assertTrue(me["in_fire"])
        self.assertEqual(me["zones"], [zone])
        self.assertEqual(me["damage_taken"], {"fire": 100 - me["hp"]})
        self.assertGreater(me["damage_taken"]["fire"], 0)
        # A caller cannot mutate what the next read or another seat sees.
        g.observe(6)["me"]["damage_taken"].clear()
        self.assertEqual(self.me()["damage_taken"], me["damage_taken"])
        ally = next(u for u in g.state(1)["allies"] if u["id"] == 6)
        self.assertEqual(ally["damage_taken"], me["damage_taken"])
        self.assertTrue(ally["in_fire"])
        self.assertFalse(self.me(7)["zones"])
        self.assertFalse(self.me(7)["damage_taken"])
        self.assertNotIn("damage_taken", next(u for u in g.observe(7)["teammates"] if u["id"] == 6))
        place(g, 6, self.far)
        g.step({})
        self.assertFalse(self.me()["in_fire"])
        self.assertEqual(self.me()["damage_taken"], {})
        self.assertEqual(self.me()["zones"], [zone])
        g.step({})
        g.step({})
        self.assertNotIn(n, g.fires)
        self.assertEqual(self.me()["zones"], [])

    def test_server_ramp_and_armor(self):
        g, u = self.g, self.u
        u["armor"]=100
        g.airborne.append(dict(kind="fire",owner=0,node=self.origin,start=g.turn,lands=g.turn+1))
        # Full-health 2000955 trace, stationary at ignition (rounded to 200 ms).
        for hp in [100,100,99,96,93,89,84,78,72,65,57,49]:
            before=u["hp"]
            g.step({})
            me=self.me()
            self.assertTrue(me["in_fire"])
            self.assertEqual(me["armor"],100)
            self.assertEqual(me["hp"],hp)
            self.assertEqual(me["damage_taken"].get("fire",0),before-hp)
            self.assertFalse(g.pending_tags or g.tags)

    def test_ct_fire_entry_and_return_do_not_restart_ramp(self):
        g=self.g
        place(g,6,self.far)
        place(g,0,self.far)
        g.airborne.append(dict(kind="fire",owner=6,node=self.origin,start=g.turn,lands=g.turn+1))
        for _ in range(10):
            g.step({})
        place(g,0,self.origin)
        g.step({})
        self.assertEqual(self.me(0)["damage_taken"],{"fire":8})
        place(g,0,self.far)
        g.step({})
        place(g,0,self.origin)
        g.step({})
        self.assertEqual(self.me(0)["hp"],84)

    def test_fresh_overlap_does_not_cancel_a_mature_patch(self):
        g=self.g
        g.fires[self.node]=(0,g.turn+10)
        g.airborne.append(dict(kind="fire",owner=1,node=self.origin,start=g.turn,lands=g.turn+1))
        g.step({})
        self.assertEqual(self.me()["damage_taken"],{"fire":8})

    def test_mixed_sources_only_he_uses_extra_armor(self):
        self.u["armor"]=100
        self.g.apply_combat_damage(self.u,{(0,"he"):20,(1,"fire"):8,(2,"rifle"):9})
        self.assertEqual((self.u["hp"],self.u["armor"]),(71,92))
        self.assertEqual(len(self.g.pending_tags),1)

    def test_no_advance_warning_or_renewal_leak(self):
        g, n = self.g, self.node
        g.airborne.append(dict(kind="fire", owner=0, node=n, start=g.turn, lands=g.turn+1))
        self.assertFalse(self.me()["zones"])
        g.step({})
        self.assertTrue(self.me()["in_fire"])
        self.assertEqual(len(self.me()["zones"]), 1)
        place(g, 6, self.far)
        self.u["blind_until"] = g.turn + 20
        g.airborne.append(dict(kind="fire", owner=1, node=n, start=g.turn, lands=g.turn+1))
        g.step({})
        self.assertIn(n, g.fires)
        self.assertFalse(self.me()["zones"])
        self.assertFalse(self.me()["in_fire"])

    def test_smoke_clears_known_fire_and_contact_on_same_tick(self):
        g, n = self.g, self.node
        g.fires[n] = (0, g.turn+30)
        g.step({})
        self.assertTrue(self.me()["in_fire"])
        g.smoke[n] = g.turn+100
        g.step({})
        me = self.me()
        self.assertNotIn(n, g.fires)
        self.assertFalse(any(z["kind"] == "fire" for z in me["zones"]))
        self.assertEqual(me["damage_taken"], {})
        self.assertFalse(me["in_fire"])

    def test_overlapping_fires_do_not_stack_damage_or_outlive_death(self):
        g = self.g
        self.u["armor"] = 0
        self.u["blind_until"] = g.turn + 20
        for n in (self.node, self.origin):
            g.fires[n] = (0, g.turn+20)
        g.step({})
        me = self.me()
        self.assertEqual({z["node"] for z in me["zones"]}, {self.node, self.origin})
        self.assertEqual(me["damage_taken"], {"fire": 8})
        self.u["hp"] = 3
        g.step({})
        self.assertEqual(self.me()["damage_taken"], {"fire": 3})
        self.assertFalse(self.me()["in_fire"])
        self.assertEqual(self.me()["zones"], [])
        g.step({})
        self.assertFalse(self.me()["damage_taken"])

    def test_damage_categories_sum_to_real_hp_without_attacker(self):
        g = self.g
        self.u["armor"] = 100
        g.apply_combat_damage(self.u, {(0, "rifle"): 9})
        g.apply_combat_damage(self.u, {(1, "he"): 20, (2, "fire"): 7})
        me = self.me()
        self.assertEqual(set(me["damage_taken"]), {"bullet", "he", "fire"})
        self.assertEqual(sum(me["damage_taken"].values()), 100-me["hp"])
        self.assertEqual(me["damage_taken"]["bullet"], 9)
        g.step({})
        self.assertEqual(self.me()["damage_taken"], {})

    def test_objective_damage_does_not_identify_a_shooter(self):
        g = self.g
        g.plant(g.units[g.c4_carrier], "B")
        g.fuse = g.turn + 1
        g.step({})
        self.assertEqual(self.me()["damage_taken"], {"c4": 100-self.me()["hp"]})


if __name__ == "__main__":
    unittest.main()

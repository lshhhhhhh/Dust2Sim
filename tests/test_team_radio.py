"""Team comms follow the player, never the dead avatar's camera."""
import json
import unittest

from loadout import new_half
from seats import SeatGame, RADIO_COOLDOWN_TICKS, RADIO_PENALTY_TICKS
from team_buy import BUY_TICKS


class TeamRadio(unittest.TestCase):
    def setUp(self):
        self.game = game = SeatGame(10, 42, [new_half(8000), new_half(8000)])
        for _ in range(BUY_TICKS):
            game.step({})

    def test_teammate_hp_buy_damage_and_death(self):
        g = SeatGame(10, 42, [new_half(800), new_half(800)])
        first = json.loads(g.encode(3))
        self.assertTrue(first["board"]["teammate_hp"])
        self.assertEqual([p["hp"] for p in first["teammates"]], [100]*4)
        self.assertIn("cash", first["teammates"][0])
        for _ in range(BUY_TICKS):
            g.step({})
        for seat, ally, enemy in [(3, 4, 5), (8, 9, 0)]:
            g.apply_combat_damage(g.units[ally], {(enemy, "fire"): 57})
            g.units[seat]["blind_until"] = g.turn + 10
            for hp in (100, 0):
                g.units[seat]["hp"] = hp
                obs = json.loads(g.encode(seat))
                radar = {p["id"]: p for p in obs["teammates"] if p.get("hp") and p.get("pos")}
                self.assertEqual(radar[ally]["hp"], 43)
                self.assertNotIn("cash", radar[ally])
                self.assertNotIn(enemy, radar)
                self.assertNotIn(seat, radar)
            g.apply_combat_damage(g.units[ally], {(enemy, "fire"): 43})
            self.assertNotIn(ally, [p["id"] for p in g.observe(seat)["teammates"]])
        self.assertEqual(first["teammates"][-1]["hp"], 100)

    def test_all_teammates_only_even_after_death(self):
        g = self.game
        self.assertTrue(g.header()["radio_after_death"])
        for seat in (2, 5, 6):
            g.units[seat]["hp"] = 0
        tick = g.turn
        codes = {2: "A", 5: "B", 6: "B DOWN", 8: "OK"}
        orders = {i: g.decode(i, json.dumps({"say": s})) for i, s in codes.items()}
        messages = [{"sender": i, "sent": tick, "text": s} for i, s in codes.items()]
        self.assertEqual(g.step(orders)["radio"], messages)
        for i, u in enumerate(g.units):
            expected = [m for m in messages if m["sender"] != i and m["sender"] // 5 == i // 5]
            self.assertEqual(json.loads(g.encode(i))["radio"], expected)
            distraction = g.turn + RADIO_PENALTY_TICKS if u["hp"] else 0
            self.assertEqual(u["distracted_until"], distraction)
        g.step({})
        self.assertFalse(any(g.observe(i)["radio"] for i in range(10)))

    def test_cooldown_spans_death_and_comms_last_the_round(self):
        g = self.game
        start = g.turn
        g.step({6: {"say": "STEPS"}})
        g.units[6]["hp"] = 0
        for _ in range(RADIO_COOLDOWN_TICKS - 1):
            self.assertFalse(g.step({6: {"say": "early"}})["radio"])
        self.assertEqual(g.turn, start + RADIO_COOLDOWN_TICKS)
        self.assertEqual(g.step({6: {"say": "DOWN"}})["radio"][0]["text"], "DOWN")
        self.assertEqual(g.units[6]["radio_ready"], start + 2 * RADIO_COOLDOWN_TICKS)
        self.assertFalse(g.step({6: {"say": "again"}})["radio"])
        for _ in range(55):
            g.step({})
        g.step({6: {"say": "B"}})
        self.assertEqual(g.observe(7)["radio"][0]["text"], "B")

    def test_team_feed_but_no_senses_or_actions(self):
        g = self.game
        u = g.units[6]
        u["hp"] = 0
        g.units[0]["pos"] = u["pos"]
        g.footstep_nodes[0] = u["pos"]
        g.defuse_sounds[6][0] = (u["pos"], g.turn + 10)
        g.edge_markers[0] = u["pos"]
        g.fires[u["pos"]] = (0, g.turn + 5)
        g.dropped_c4 = u["pos"]
        obs = g.observe(6)
        self.assertEqual([t["id"] for t in obs["teammates"]], [5, 7, 8, 9])
        for field in ("contacts", "footsteps", "defuse_sounds"):
            self.assertEqual(obs[field], [])
        for field in ("cues", "zones", "smoke_cues"):
            self.assertEqual(obs["me"][field], [])
        self.assertIsNone(obs["dropped_c4"])
        g.fires.clear()
        g.dropped_c4 = None
        before = (u["pos"], u["yaw"], dict(u["ammo"]))
        for action in (["shoot", 0], ["move", g.units[5]["pos"]], ["look", 135], ["use"]):
            frame = g.step({6: g.decode(6, json.dumps({"action": action, "say": "B"}))})
            self.assertFalse(any(shot[0] == 6 for shot in frame["shots"]))
            self.assertEqual((u["pos"], u["yaw"], u["ammo"]), before)


if __name__ == "__main__":
    unittest.main()

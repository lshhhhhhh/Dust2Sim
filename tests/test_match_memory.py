"""Notes follow one player across side changes and worker restarts on a single map."""
from functools import partial
import json
from pathlib import Path
import tempfile
import unittest

import runner
from game import FUSE_TICKS
from match_memory import MAX_BYTES, MapMemory, pack, unpack
from seats import SeatGame


class ShortRound(SeatGame):
    """Use real seat observations, radio and settlement. CT wins every test round."""
    def step(self, orders):
        frame = super().step(orders)
        if self.turn == 1:
            self.units[2]["hp"] = 0
        if self.turn == 2:
            self.fuse = 1 + FUSE_TICKS
            self.finish(1, "test")
            self.settle_round()
        return frame


PLAYER = """
def decide(obs, memory):
    m = obs['match']
    number = m['round']
    seat = obs['me']['id']
    marker = 'private-secret-%d-%d' % (m['team'], seat % 5)
    if obs['turn'] == 0:
        if 'mode' not in m or number == 1:
            assert memory == {}
        else:
            assert m['mode'] == 'pro'
            assert m['previous']['round'] == number - 1
            assert m['previous']['plant_turn'] == 1
            assert memory == {'match_memory': {'id':marker, 'round':number-1}}
        memory['local'] = True
        if 'match_memory' in memory:
            return {'say':'ATTACK A'}
        return {'say':'ATTACK B'}
    assert memory['local']
    if seat == 2:
        assert obs['me']['hp'] == 0
    # Last decision, including for a player who can no longer act.
    memory['match_memory'] = {'id':marker, 'round':number}
    return {}
"""


class NotesTests(unittest.TestCase):
    def run_map(self, path, **opts):
        return list(runner.regulation([path]*10, seed=10, record=True,
                    play_round=partial(runner.match, game_type=ShortRound), **opts))

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name)/"player.py"
        self.path.write_text(PLAYER, encoding="utf-8")

    def test_two_maps_and_multiple_overtimes(self):
        for _ in range(2):
            rows = self.run_map(self.path, pro=True, overtime=2)
            self.assertEqual(len(rows), 36)
            self.assertEqual([rows[i-1][0]["attack_team"] for i in (1,13,25,28,31,34)],
                             [0,1,1,0,0,1])
            for i, (_, _, result, replay) in enumerate(rows):
                self.assertNotIn("private-secret", json.dumps((result, replay)))
                self.assertEqual(replay["frames"][1]["radio"][0]["text"],
                                 "ATTACK A" if i else "ATTACK B")
                previous = replay["header"]["match"]["previous"]
                if i == 0:
                    self.assertIsNone(previous)
                else:
                    self.assertEqual(previous["winner"], 1-rows[i-1][0]["attack_team"])
                    self.assertEqual(set(previous), {"round", "winner", "reason", "plant_turn"})

    def test_standard_keeps_round_reset_even_with_the_same_key(self):
        rows = self.run_map(self.path, limit=2)
        for _, _, _, replay in rows:
            self.assertNotIn("mode", replay["header"]["match"])
            self.assertEqual(replay["frames"][1]["radio"][0]["text"], "ATTACK B")

    def test_strict_and_in_process_agree(self):
        direct = self.run_map(self.path, pro=True, limit=2)
        strict = self.run_map(self.path, pro=True, limit=2, strict=True)
        for a,b in zip(direct, strict, strict=True):
            self.assertEqual(a[3]["frames"], b[3]["frames"])
            self.assertNotIn("private-secret", json.dumps(b[3]))

    def test_no_partial_snapshots_or_silent_key_changes(self):
        self.assertEqual(unpack(pack({"local": object()})), {})
        sample = {"match_memory": {"v": "中"*21842 + "ab"}}
        encoded = pack(sample)
        self.assertEqual(len(encoded.encode()), MAX_BYTES)
        self.assertEqual(unpack(encoded), sample)
        for bad in (None, [], {1: 2}, {"x": float('nan')}, {"v": "中"*21843},
                    {"v": object()}, {"x": (1,2)}):
            with self.subTest(value=type(bad)), self.assertRaises(ValueError):
                pack({"match_memory": bad})

    def test_full_size_strict_transport_and_delete(self):
        self.path.write_text("""
def decide(obs, memory):
    if obs['turn'] == 0:
        number = obs['match']['round']
        marker = str(obs['me']['id'])
        # Both the multibyte and the ASCII representation occupy exactly 64 KiB.
        value = ('中'*21842+'x' if obs['me']['id']%2 else 'x'*65527) + marker
        if number == 2:
            assert memory.pop('match_memory') == {'v':value}
        else:
            assert not memory
        if number == 1:
            memory['match_memory'] = {'v':value}
    return {}
""", encoding="utf-8")
        self.run_map(self.path, limit=3, pro=True, strict=True)

    def test_map_object_rejects_accidental_reuse_or_skipped_rounds(self):
        book = MapMemory()
        info = runner.round_info(0, [0,0])
        book.commit(book.start(info), ["null"]*10,
                    {"score":[0,1], "reason":"test"}, None)
        with self.assertRaises(ValueError):
            book.start(info)
        with self.assertRaises(ValueError):
            book.start(runner.round_info(2, [0,2]))

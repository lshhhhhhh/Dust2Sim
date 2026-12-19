"""Regression tests for presentation-only player camera intervals."""
import copy
import unittest

from camera_turns import stage_turns, turn_report


def sample():
    clip = []
    for _ in range(5):
        clip.append({"p": [[0,0,0,0,0,100] for _ in range(10)], "fire": [],
                     "camera": [[0,0,0,0,0] for _ in range(10)]})
    del clip[-1]["camera"]
    clip[2]["camera"][3] = [-298.19625215583085, 10.879949219528214, 36.26649739842738,
                             1.274038671404831, -0.3818790609086014]
    return clip


class ReplayTurns(unittest.TestCase):
    def test_only_time_changes_and_seats_are_independent(self):
        clip = sample()
        clip[2]["camera"][0] = [179, 8, 26, 1, 5]
        clip[2]["camera"][5] = [-179, -11.999, 40, 1, 0]
        clip[2]["fire"] = [[30, 0]]
        original = copy.deepcopy(clip)
        stage_turns(clip)
        self.assertEqual(clip[2]["proTurns"], [3, 5])
        tag = turn_report(clip)
        self.assertEqual(tag["applied"], 2)
        self.assertEqual(tag["by_seat"], [0,0,0,1,0,1,0,0,0,0])
        profile = clip[0].pop("turnProfile")
        self.assertEqual(profile["duration"], 109.375)
        self.assertEqual(len(profile["curve"]), 17)
        self.assertEqual(profile["curve"][8], .518786)
        self.assertEqual(sorted(profile["curve"]), profile["curve"])
        self.assertEqual((profile["curve"][0],profile["curve"][-1]), (0,1))
        del clip[2]["proTurns"]
        self.assertEqual(clip, original)

    def test_guard_covers_neighboring_frames_with_exact_tick_rounding(self):
        # On the 64 Hz replay clock, interval 2 contains ticks 26 through 37.
        for tick, expected in ((20,1),(21,0),(26,0),(37,0),(42,0),(43,1)):
            with self.subTest(tick=tick):
                clip = sample()
                clip[int((tick+.5)*5/64)]["fire"] = [[tick,3]]
                stage_turns(clip)
                self.assertEqual(turn_report(clip)["applied"], expected)

    def test_walk_vertical_death_slow_and_out_of_range_keep_original(self):
        clip = sample()
        clip[2]["camera"] = [[0,8,27,0,-4], [0,7.99,26,0,0], [0,12,40,0,0],
                             [0,9,30,0,5], [0,10,33,0,0,[1,2,3,4]], [0,9,30,0,0],
                             [0,9,30,0,0], [0,10,150,0,0], [0,10,0,0,0], [0,-8,27,0,4]]
        clip[2]["p"][5][5] = 0
        clip[3]["p"][6][5] = 0
        stage_turns(clip)
        self.assertEqual(clip[2]["proTurns"], [0,9])

    def test_legacy_tapes_are_untouched(self):
        for key in ("camera", "fire"):
            clip = sample()
            for frame in clip:
                frame.pop(key, None)
            previous = copy.deepcopy(clip)
            stage_turns(clip)
            self.assertEqual(clip, previous)
            self.assertEqual(turn_report(clip), {"profile":"legacy","applied":0})

import tempfile
from pathlib import Path
import unittest

from record_demo import verify_hitgroups
from scope_tape import audit_scopes, scope_track, uses_auto_zoom


def snapshot(t, active, shot=None):
    return dict(t=t, units=[[0, 0, 100] for _ in range(10)], kit=[[0, "awp"]]*10,
                shots=[] if shot is None else [[7]], scoped=[7] if active else [],
                shot_scoped=[] if shot is None else [shot])


class ScopeTrackTests(unittest.TestCase):
    def test_replay_revision_compatibility(self):
        self.assertTrue(uses_auto_zoom({"rules_revision":"2.3.0.dev1"}))
        self.assertFalse(uses_auto_zoom({"rules_revision":"2.3.0.dev"}))
        for revision in ("1.1.3", "1.1.4", "1.1.4-recovery-index", "1.1.5", "1.1.6", "1.1.7-dev.1", "1.1.7", "1.2.0", "1.2.1", "1.3.0", "1.4.0", "1.5.0", "1.5.1", "2.0.0"):
            self.assertTrue(uses_auto_zoom({"rules_revision": revision}))
        for revision in ("1.1.2", "1.1.4-unknown", None):
            self.assertFalse(uses_auto_zoom({"rules_revision": revision}))

    def test_no_implicit_zoom_even_for_two_consecutive_shots(self):
        frames = [snapshot(0, False), snapshot(1, False, False), snapshot(2, False, False)]
        clip = [dict(fire=[[t, 7, 3, "weapon_awp"]]) for t in (1, 12)] + [{}]
        scope_track(frames, clip)
        self.assertEqual(clip[0]["scopeCommands"], [])
        self.assertEqual(clip[0]["scopeShots"], [[1, 7, False], [12, 7, False]])

    def test_no_shot_needed_for_zoom_or_exit(self):
        frames = [snapshot(t, flag) for t, flag in enumerate((False, True, True, False))]
        clip = [dict(fire=[]) for _ in frames]
        scope_track(frames, clip)
        self.assertEqual(clip[0]["scopeCommands"], [[0, 7, True], [26, 7, False]])

    def test_seek_before_a_last_shot_in_a_fatal_window(self):
        frames = [snapshot(73, True), snapshot(74, False, True)]
        frames[1]["units"][7][2] = 0
        clip = [dict(fire=[[0, 7, 2, "weapon_awp"]]), {}]
        scope_track(frames, clip)
        self.assertEqual(clip[0]["scopeCommands"], [[-16, 7, True]])
        self.assertEqual(clip[0]["scopeShots"], [[0, 7, True]])

    def test_legacy_is_unknown_and_mixed_data_is_invalid(self):
        clip = [dict(fire=[[0, 7, 2, "weapon_awp"]]), {}]
        scope_track([{}, {}], clip)
        self.assertNotIn("scopeCommands", clip[0])
        with self.assertRaises(ValueError):
            scope_track([{}, snapshot(1, True)], clip)
        with self.assertRaises(ValueError):
            scope_track([snapshot(0, False), dict(snapshot(1, True), shots=[[7]])], clip)

    def test_audit_distinguishes_level_state_missing_and_unknown(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/"events.log"
            path.write_text("awp_view 1 7 1 1\nawp_shot 2 7 1 1\nawp_shot 95 7 0 1\n", "utf8")
            known = [dict(scopeCommands=[[0, 7, True]], scopeShots=[
                [2, 7, True], [95, 7, False], [190, 7, True]])]
            audit = audit_scopes(known, path)
            self.assertEqual(audit["mismatches"], 2)
            self.assertEqual([s["matched"] for s in audit["shots"]], [True, False, False])
            self.assertEqual(audit["views"][0]["tick"], 1)
            legacy = audit_scopes([{}], path)
            self.assertEqual(legacy["source"], "unknown")
            self.assertIsNone(legacy["shots"][0]["matched"])


class PresentationTests(unittest.TestCase):
    def fixture(self, n=14):
        frames = [dict(t=t, units=[[0, 0, 100, 0] for i in range(10)],
                       aim=[[0, 0, None] for i in range(10)]) for t in range(n)]
        clip = [dict(guns=["weapon_awp"]+["weapon_glock"]*9, fire=[]) for _ in frames]
        return frames, clip

    def test_close_shots_share_a_single_zoom_window(self):
        frames, clip = self.fixture()
        for k, tick in ((3, 41), (10, 134)):
            clip[k]["fire"] = [[tick, 0, 3, "weapon_awp"]]
        clip[0]["fire"] = [[8, 1, 8, "weapon_glock"]]
        original = repr(frames)
        scope_track(frames, clip, {"rules_revision":"1.1.3"})
        self.assertEqual(repr(frames), original)
        self.assertEqual(clip[0]["scopeCommands"], [[21, 0, True], [148, 0, False]])
        self.assertEqual(clip[0]["scopeShots"], [[41, 0, True], [134, 0, True]])
        self.assertEqual(clip[0]["scopeSource"], "presentation")

    def test_hold_without_shooting_then_move(self):
        frames, clip = self.fixture()
        for frame in frames[2:]:
            frame["aim"][0][2] = 123
        for frame in frames[8:]:
            frame["units"][0][0] = 9 * frame["t"]
        scope_track(frames, clip, {"rules_revision":"1.1.3"})
        self.assertEqual(clip[0]["scopeCommands"], [[13, 0, True], [90, 0, False]])
        self.assertEqual(clip[0]["scopeShots"], [])

    def test_no_zoom_on_short_pause_or_while_switching(self):
        frames, clip = self.fixture()
        for frame in frames[2:4]:
            frame["aim"][0][2] = 123
        for item in clip[4:]:
            item["guns"][0] = "weapon_glock"
        scope_track(frames, clip, {"rules_revision":"1.1.3"})
        self.assertEqual(clip[0]["scopeCommands"], [])

    def test_utility_breaks_a_hold(self):
        frames, clip = self.fixture()
        for frame in frames:
            frame["aim"][0][2] = 123
        clip[0]["utility"] = [dict(start=80, owner=0)]
        scope_track(frames, clip, {"rules_revision":"1.1.3"})
        self.assertEqual(clip[0]["scopeCommands"], [[-16, 0, True], [61, 0, False], [95, 0, True]])

    def test_preserve_older_recordings(self):
        for rev in ("1.1.1", "21-rc4", "1.1.2"):
            frames, clip = self.fixture()
            scope_track(frames, clip, {"rules_revision":rev})
            self.assertNotIn("scopeCommands", clip[0])
        frames = [snapshot(0, False), snapshot(1, False, False)]
        clip = [dict(fire=[[1, 7, 2, "weapon_awp"]]), {}]
        scope_track(frames, clip, {"rules_revision":"1.1.1"})
        self.assertEqual(clip[0]["scopeShots"], [[1, 7, False]])
        self.assertEqual(clip[0]["scopeCommands"], [])


class PreviewTests(unittest.TestCase):
    def test_preview_reports_both_different_and_missing_contacts(self):
        with tempfile.TemporaryDirectory() as d:
            path, diag = Path(d)/"native.log", Path(d)/"error.log"
            path.write_text("contact_group 4 1 8 3\ncontact_group 10 1 6 2\n", "utf8")
            clip = [dict(hitgroups=[[4, 1, 8, 3], [10, 1, 6, 1], [16, 1, 6, 1]])]
            with self.assertRaisesRegex(RuntimeError, "hitgroup"):
                verify_hitgroups(clip, path, diag)
            self.assertEqual(diag.read_bytes(), path.read_bytes())
            report = verify_hitgroups(clip, path, diag, preview=True)
            self.assertEqual((report["expected"], report["confirmed"]), (3, 1))
            self.assertEqual([d["observed"] for d in report["discrepancies"]], [[2], []])

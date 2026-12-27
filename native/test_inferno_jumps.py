"""Server command timing for linked Inferno jumps, without launching a client."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from record_demo import audit_jumps, stage_vip_jump


class InfernoJumps(unittest.TestCase):
    def test_contact_before_followup_and_per_seat(self):
        tape = [dict(p=[[0,0,0,0,0,100]]*2) for _ in range(11)]
        tape[0]["jumpCommands"] = [
            [0,0,0,0,37,219,258], [38,1,0,0,80,160,160], [39,0,0,0,87,258,256]]
        readings = [
            (0,0,219,1), (24,0,275,0), (39,0,258,1), (40,0,262,0),
            (63,0,313,0), (90,0,256,1), (38,1,160,1), (62,1,216,0), (83,1,160,1)]
        with TemporaryDirectory() as tmp:
            log = Path(tmp)/"capture.log"
            log.write_text("".join(f"jump_sample {t} {i} {z} {g} {0 if g else 90}\n"
                                   for t,i,z,g in readings), encoding="utf8")
            result = audit_jumps(tape,log)
            self.assertEqual(result["discrepancies"], [])
            self.assertEqual(result["checks"][0]["end_tick"], 39)
            # A real failed landing must still fail the audit.
            tape[0]["jumpCommands"][0][6] = 230
            self.assertEqual(len(audit_jumps(tape,log)["discrepancies"]), 1)

    def test_vip_triple_jump_and_midflight_cut(self):
        points = [[0,0,162]]*23 + [[1,2,205]]*24 + [[3,4,256]]*34 + [[5,6,256]]
        edge = dict(duration_ms=2025, points_world=points)
        tape = {}
        stage_vip_jump(tape, edge, 4, 0, 25, 2200)
        self.assertEqual([(j[0], j[4], j[6]) for j in tape["jumpCommands"]],
                         [(0,37,205),(44,75,256),(82,130,256)])
        tape = {}
        stage_vip_jump(tape, edge, 4, -800, 25, 1500)
        self.assertEqual(len(tape["jumpCommands"]), 1)
        self.assertAlmostEqual(tape["airStart"][4], 202)
        tape = {}
        stage_vip_jump(tape, edge, 4, -600, 25, 500)
        self.assertNotIn("airStart", tape)
        self.assertEqual(len(tape["jumpCommands"]), 1)

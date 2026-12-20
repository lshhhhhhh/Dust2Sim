"""Check the deployed rifle curves and their training manifest."""
import hashlib
import json
from pathlib import Path
import unittest

from pro_aim import ARTIFACT, MODELS, probability


class RifleCalibrationTests(unittest.TestCase):
    def test_published_training_data(self):
        path = Path(__file__).resolve().parents[1] / "docs" / "rifle-sources.json"
        raw = path.read_bytes().replace(b"\r\n", b"\n")
        self.assertEqual(hashlib.sha256(raw).hexdigest(), ARTIFACT["source_manifest_sha256"])
        manifest = json.loads(raw)
        self.assertEqual(set(manifest["weapons"]), {"AK-47", "M4A4"})
        sources = manifest["training_demo_sha256"]
        self.assertEqual(len(sources), 21)
        self.assertEqual(len(set(sources.values())), 21)

    def test_rifle_curves_before_gameplay_modifiers(self):
        for name, stationary, moving in (
            ("AK-47", 0.3334872049715286, 0.06866684609047709),
            ("M4A4", 0.3269892849258542, 0.07578792463437353),
        ):
            with self.subTest(weapon=name):
                gun = MODELS[name]
                self.assertAlmostEqual(probability(gun, 748, 0, 0, 4, "unknown", 2), stationary)
                self.assertAlmostEqual(probability(gun, 1496, 100, 100, 3, "unknown", 2), moving)

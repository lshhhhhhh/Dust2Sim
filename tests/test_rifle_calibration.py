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

    def test_expanded_model_sources_are_separate_by_series(self):
        from loadout import HIT_COUNTS
        path = Path(__file__).resolve().parents[1] / "docs" / "rifle-sources.json"
        manifest = json.loads(path.read_bytes())
        series, hashes = set(), set()
        for field, n in (("expanded_training",52), ("validation",28),
                         ("cac_selection",22), ("final",14)):
            sources = manifest[field + "_sha256"]
            self.assertEqual(len(sources), n)
            current = {uid.split("-")[0] for uid in sources}
            self.assertTrue(series.isdisjoint(current))
            series.update(current)
            hashes.update(sources.values())
        self.assertEqual(len(hashes), 116)
        self.assertEqual(set(manifest["refitted_weapons"]), {"Desert Eagle", "MAC-10", "Glock-18"})
        rows = manifest["hitgroups"]
        for name in manifest["refitted_weapons"]:
            self.assertEqual(rows[name], MODELS[name]["train_hitgroups"])
        for gun, names in (("rifle",("AK-47","M4A4")), ("smg",("MAC-10","MP9")),
                           ("awp",("AWP",)), ("pistol",("Glock-18","USP-S")),
                           ("deagle",("Desert Eagle",))):
            self.assertEqual(HIT_COUNTS[gun], tuple(map(sum,zip(*(rows[n] for n in names)))))

    def test_rifle_curves_before_gameplay_modifiers(self):
        for name, stationary, moving in (
            ("AK-47", 0.3334872049715286, 0.06866684609047709),
            ("M4A4", 0.3269892849258542, 0.07578792463437353),
        ):
            with self.subTest(weapon=name):
                gun = MODELS[name]
                self.assertAlmostEqual(probability(gun, 748, 0, 0, 4, "unknown", 2), stationary)
                self.assertAlmostEqual(probability(gun, 1496, 100, 100, 3, "unknown", 2), moving)

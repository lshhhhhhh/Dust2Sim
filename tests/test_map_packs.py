"""The registry, old seat imports, and all three public command names."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import cs2_map
import cs2sim
import dust2sim
import map_catalog
import map_dust2
import runner
from seats import SeatGame

ROOT = Path(__file__).resolve().parents[1]


class MapPackTests(unittest.TestCase):
    def test_dust2_native_catalogue_matches_file(self):
        import dust2_pack
        from types import SimpleNamespace
        data = (ROOT / "dust2_throws.json").read_bytes()
        expected = dust2_pack.lineups()
        with tempfile.TemporaryDirectory() as folder, \
             patch.object(dust2_pack, "__file__", str(Path(folder) / "dust2_pack.py")), \
             patch.dict(sys.modules, dust2_catalogue=SimpleNamespace(DATA=data)):
            self.assertEqual(dust2_pack.lineups(), expected)

    def test_native_checker_and_full_awpy_can_import_in_either_order(self):
        from importlib.util import find_spec
        if find_spec("awpy") is None:
            self.skipTest("Standalone player kit has no DEM toolkit")
        for imports in ("import cover, awpy", "import awpy, cover"):
            with self.subTest(imports=imports):
                script = imports + """
import awpy._awpy
from cs2_map import ASSETS, MAP_NAME
other = awpy._awpy.VisibilityChecker(ASSETS / (MAP_NAME + ".mesh"))
start, end = (0., 0., 32.), (10., 10., 32.)
assert other.is_visible(start, end) == cover.MESH.is_visible(start, end)
assert awpy.VisibilityChecker is awpy._awpy.VisibilityChecker
"""
                subprocess.run([sys.executable,"-B","-c",script],cwd=ROOT,check=True)

    def test_legacy_imports_share_data_and_caches(self):
        self.assertIs(dust2sim.main, cs2sim.main)
        self.assertIs(cs2sim.regulation, runner.regulation)
        for name in ("NAV", "XYZ", "SITES", "ENTRANCES", "WALK_GOAL", "routing",
                     "directions", "shot_clearance", "smoke_blocks", "static_visible"):
            self.assertIs(getattr(map_dust2, name), getattr(cs2_map, name))
        self.assertEqual(map_dust2.XBOX, cs2_map.ENTRANCES["xbox"])
        self.assertEqual(map_dust2.B_WINDOW, cs2_map.ENTRANCES["window"])

    def test_header_uses_active_graph(self):
        header = json.loads(SeatGame(10, 42).encode(0))["board"]
        self.assertEqual(header["map"], cs2_map.PACK.name)
        self.assertEqual(header["build"], cs2_map.PACK.build)
        self.assertEqual(header["rules_revision"], cs2sim.RELEASE["rules_revision"])
        self.assertEqual(header["navigation"], cs2_map.navigation_path())
        self.assertEqual(header["mid_doors"], map_dust2.MID_DOORS)
        self.assertEqual(header["entrances"], map_dust2.ENTRANCES)

    def test_map_is_pinned_and_keys_are_not_paths(self):
        self.assertIs(cs2sim.select_map("de_dust2"), cs2_map.PACK)
        with self.assertRaises(ValueError):
            cs2sim.select_map("../dust2")
        with patch.dict(map_catalog._PACKS, {"another": lambda: None}):
            with self.assertRaisesRegex(RuntimeError, "already active"):
                cs2sim.select_map("another")
        self.assertIs(cs2sim.select_map(), cs2_map.PACK)

    def test_cli_rejects_unknown_map_before_starting_a_game(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "no.json"
            cmd = [sys.executable, str(ROOT/"cs2sim.py"), "scrim", "--map", "missing",
                   "--rounds", "1", "--replay", str(out)]
            failure = subprocess.run(cmd, capture_output=True, timeout=20)
            self.assertEqual(failure.returncode, 2)
            self.assertFalse(out.exists())

    def test_worker_inherits_selected_map(self):
        with patch.object(runner, "run_match", return_value=({"bots": []}, None)) as match:
            runner.match([ROOT/"easy_bot.py"]*10, 42, None, strict=True, record=False)
        for command in match.call_args.args[1]:
            self.assertEqual(command[command.index("--map")+1], cs2_map.MAP)

    def test_stale_map_next_to_a_seat_cannot_shadow_the_referee(self):
        with tempfile.TemporaryDirectory() as folder:
            team = Path(folder)
            (team/"map_dust2.py").write_text('raise RuntimeError("stale map")', encoding="utf8")
            player = team/"player.py"
            player.write_text("from map_dust2 import WALK_GOAL, XBOX\ndef decide(obs, memory): return XBOX\n",
                              encoding="utf8")
            env = dict(os.environ, CS2SIM_MAP="dust2", DUST2SIM_MAP="missing")
            command = [sys.executable, "-B", "-c",
                       "import runner,sys;print(runner.read_player(sys.argv[1])({},{}))", str(player)]
            value = subprocess.check_output(command, cwd=ROOT, timeout=30, env=env)
            self.assertEqual(int(value), map_dust2.XBOX)

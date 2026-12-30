"""Offline coverage for the optional daytime Ancient pack."""
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
with patch.object(sys, "path", [str(ROOT / "tools"), *sys.path]):
    import import_ancient as installer


class AncientInstallerTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.archives = self.root / "tables.zip", self.root / "geometry.zip"
        self.files = {"ancient/navigation.json": b"graph", installer.SMOKE: b"smoke",
                      installer.MESH: b"mesh"}
        specs = {k: dict(bytes=len(b), sha256=hashlib.sha256(b).hexdigest())
                 for k, b in self.files.items()}
        mock = patch.object(installer, "FILES", specs)
        mock.start()
        self.addCleanup(mock.stop)
        with ZipFile(self.archives[0], "w") as z:
            z.writestr("ancient/navigation.json", b"graph")
            z.writestr(installer.SMOKE, b"smoke")
            z.writestr("../unexpected", b"ignore")
        with ZipFile(self.archives[1], "w") as z:
            z.writestr("de_ancient.mesh", b"mesh")
            z.writestr("de_ancient_night.mesh", b"night")

    def test_offline_install_and_recheck(self):
        installer.install(self.archives, self.root)
        with patch.object(installer, "download", side_effect=AssertionError):
            installer.install(root=self.root)
        for name, data in self.files.items():
            self.assertEqual((self.root / name).read_bytes(), data)
        self.assertFalse((self.root / "unexpected").exists())

    def test_wrong_geometry_leaves_no_map_or_smoke(self):
        with ZipFile(self.archives[1], "w") as z:
            z.writestr("de_ancient.mesh", b"oops")
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            installer.install(self.archives, self.root)
        self.assertFalse((self.root / "ancient").exists())
        self.assertFalse((self.root / installer.SMOKE).exists())

    def test_existing_assets_are_never_replaced(self):
        for name in (installer.SMOKE, "ancient/navigation.json"):
            with self.subTest(name=name):
                file = self.root / name
                file.parent.mkdir(exist_ok=True)
                file.write_bytes(b"local")
                with self.assertRaises(ValueError):
                    installer.install(self.archives, self.root)
                self.assertEqual(file.read_bytes(), b"local")
                file.unlink()


class AncientMapTest(unittest.TestCase):
    def test_catalogue(self):
        data = json.loads((ROOT / "ancient_throws.json").read_bytes())
        self.assertEqual(Counter(r["kind"] for r in data.values()),
                         {"smoke": 50, "flash": 39, "he": 31, "fire": 30})
        for name, row in data.items():
            self.assertIn(row["anchor"], row["sources"], name)
            if row["kind"] == "fire":
                for side in ("T", "CT"):
                    cells = row["burn"][side]
                    self.assertTrue(1 <= len(cells) <= 16, name)
                    self.assertEqual(cells[0][0], 0, name)
                    self.assertTrue(all(len(c) == 4 and c[0] >= 0 for c in cells), name)

    @unittest.skipUnless((ROOT / "ancient/navigation.json").is_file(), "optional Ancient pack")
    def test_standing_graph_and_seats(self):
        installer.check()
        # The main test runner may already have pinned Dust II.
        env = dict(os.environ, CS2SIM_MAP="de_ancient", DUST2SIM_MAP="de_ancient")
        subprocess.run([sys.executable, "-B", "-X", "utf8", str(Path(__file__).resolve()), "--map"],
                       env=env, cwd=ROOT, check=True, timeout=120)


def check_graph():
    sys.path.insert(0, str(ROOT))
    import cs2_map as arena
    from seats import SeatGame
    case = unittest.TestCase()
    board = json.loads(SeatGame(10, 100).encode(0))["board"]
    case.assertEqual((board["map"], board["build"], board["navigation"]),
                     ("de_ancient", 2000955, "ancient/navigation.json"))
    case.assertEqual(board["site_nodes"], {"A": 913, "B": 393})
    case.assertEqual(len(arena.XYZ), 6978)
    case.assertEqual(sum(map(len, arena.EDGES)), 50175)
    case.assertFalse(arena.JUMP_ROUTES)
    case.assertFalse(arena.TRACKS)
    spawns = arena.PACK.locations(None, None, None).spawns
    case.assertEqual(list(map(len, spawns)), [5, 5])
    case.assertEqual(len(set(spawns[0] + spawns[1])), 10)
    for n in spawns[0] + spawns[1]:
        case.assertEqual(arena.WALK_GOAL[n], n)
        case.assertTrue(arena.EDGES[n])


if __name__ == "__main__":
    if sys.argv[1:] == ["--map"]:
        check_graph()
    else:
        unittest.main()

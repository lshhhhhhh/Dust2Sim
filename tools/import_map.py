"""Install verified Dust2Sim map data from GitHub, local archives, or a team kit."""
import argparse
import hashlib
import gzip
import json
import shutil
import sys
from pathlib import Path
import tempfile
from urllib.request import urlopen
from zipfile import BadZipFile, ZipFile

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS.parent))
import window_route

EXPECTED = json.loads((TOOLS/"map-files.json").read_bytes())
DEST = TOOLS.parent/"dust2"
TABLES_URL = "https://github.com/lshhhhhhh/Dust2Sim/releases/download/v1.0.0/Dust2Sim-1.0.0-tables.zip"
GEOMETRY_URL = "https://github.com/pnxenopoulos/awpy-data/releases/download/2000950/geometry.zip"
MESH = "de_dust2.mesh"
NAVIGATIONS = {
    window_route.WINDOW_GRAPH_FILE: dict(include_xbox=False),
    window_route.XBOX_GRAPH_FILE: dict(include_ct_short=False),
    window_route.GRAPH_FILE: {},
}


def check(folder, *, packed=False):
    for name,hashes in EXPECTED.items():
        opener = gzip.open if not packed and name.endswith(".gz") else open
        with opener(folder/name,"rb") as src:
            if hashlib.file_digest(src,"sha256").hexdigest() != hashes["packed" if packed else "content"]:
                raise ValueError(f"Incompatible map file: {name}")
    raw = (folder / "navigation.json").read_bytes()
    for name, options in NAVIGATIONS.items():
        derived = folder / name
        if derived.exists() and json.loads(derived.read_bytes()) != window_route.graph(raw, **options):
            raise ValueError(f"Incompatible navigation: {name}")


def export_navigation(folder):
    raw = (folder / "navigation.json").read_bytes()
    for name, options in NAVIGATIONS.items():
        nav = window_route.graph(raw, **options)
        window_route.export_graph(folder, nav, filename=name)


def download(url, target):
    print(f"Downloading {url}", flush=True)
    with urlopen(url, timeout=60) as response, target.open("wb") as output:
        shutil.copyfileobj(response, output)
    return target


def extract_map(archive, stage, names, prefix=""):
    with ZipFile(archive) as source:
        for name in names:
            with source.open(prefix + name) as src, (stage / name).open("wb") as dst:
                shutil.copyfileobj(src, dst)


def install(args):
    with tempfile.TemporaryDirectory(dir=DEST.parent) as scratch:
        folder = Path(scratch)
        stage = folder / "dust2"
        stage.mkdir()
        if args.kit:
            extract_map(args.kit, stage, EXPECTED, "Dust2Sim/dust2/")
        else:
            if args.download:
                tables = download(TABLES_URL, folder / "tables.zip")
                geometry = download(GEOMETRY_URL, folder / "geometry.zip")
            else:
                tables, geometry = args.archives
            extract_map(tables, stage, EXPECTED.keys() - {MESH})
            extract_map(geometry, stage, [MESH])
        check(stage, packed=True)
        export_navigation(stage)
        stage.rename(DEST)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    action = cli.add_mutually_exclusive_group(required=True)
    action.add_argument("kit", type=Path, nargs="?", help="Compatible Dust2Sim kit ZIP")
    action.add_argument("--download", action="store_true", help="Fetch simulator tables and AWPy geometry")
    action.add_argument("--archives", nargs=2, type=Path, metavar=("TABLES", "GEOMETRY"),
                        help="Install from the two downloaded ZIP files offline")
    action.add_argument("--check", action="store_true", help="Verify installed map contents")
    args = cli.parse_args()
    try:
        if args.check or DEST.exists():
            check(DEST)
            if not args.check:
                export_navigation(DEST)
            print("Installed map verified.")
        else:
            install(args)
            print(f"Installed {len(EXPECTED)} validated map files.")
    except (OSError, BadZipFile, KeyError, ValueError, EOFError) as error:
        cli.error(f"Map setup failed: {error}. See docs/map-data.md.")


if __name__=="__main__":
    main()

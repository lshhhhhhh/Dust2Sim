"""Install Inferno geometry only. The current referee ships its own smoke and flight data."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile
from zipfile import BadZipFile

from import_map import download, extract_map
from map_inferno import export_navigation

TOOLS = Path(__file__).resolve().parent
DEST = TOOLS.parent / "inferno"
EXPECTED = json.loads((TOOLS / "inferno-files.json").read_bytes())
URL = ("https://github.com/lshhhhhhh/Dust2Sim/releases/download/"
       "bronze-inferno-pro06/Bronze-Inferno-data.zip")


def check(folder):
    for name, expected in EXPECTED.items():
        with (folder / name).open("rb") as source:
            if hashlib.file_digest(source, "sha256").hexdigest() != expected:
                raise ValueError(f"Incompatible map file: {name}")


def install(archive=None, dest=DEST):
    if dest.exists():
        check(dest)
        export_navigation(dest)
        return
    with tempfile.TemporaryDirectory(dir=dest.parent) as scratch:
        folder = Path(scratch)
        if archive is None:
            archive = download(URL, folder / "map.zip")
        stage = folder / "inferno"
        stage.mkdir()
        extract_map(archive, stage, EXPECTED, "inferno/")
        check(stage)
        export_navigation(stage)
        stage.rename(dest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("archive", type=Path, nargs="?", help="Local Bronze-Inferno-data.zip")
    action.add_argument("--download", action="store_true")
    action.add_argument("--check", action="store_true")
    args = parser.parse_args()
    try:
        if args.check:
            check(DEST)
        else:
            install(args.archive)
    except (OSError, BadZipFile, KeyError, ValueError, EOFError) as exc:
        parser.error(f"{exc}. See docs/inferno.md.")
    print(f"Verified {len(EXPECTED)} Inferno map files.")

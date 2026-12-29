"""Install daytime Ancient from verified simulation tables and AWPy geometry."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
from zipfile import BadZipFile, ZipFile

from import_map import download

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
FILES = json.loads((TOOLS / "ancient-files.json").read_bytes())
MESH = "ancient/de_ancient.mesh"
SMOKE = "smoke_data/de_ancient.smk"
TABLES_URL = ("https://github.com/nibushiyigeren123-bot/Dust2Sim/releases/download/"
              "ancient-2000955-r1/Ancient-2000955-tables.zip")
GEOMETRY_URL = "https://github.com/pnxenopoulos/awpy-data/releases/download/2000952/geometry.zip"


def verify(path, name):
    spec = FILES[name]
    if path.is_symlink() or not path.is_file() or path.stat().st_size != spec["bytes"]:
        raise ValueError(f"Missing or incompatible Ancient file: {name}")
    with path.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != spec["sha256"]:
            raise ValueError(f"Incorrect SHA-256: {name}")


def check(root=ROOT):
    for name in FILES:
        verify(root / name, name)


def unpack(archive, stage, names):
    # Read only named members. Never use paths supplied by the archive.
    with ZipFile(archive) as z:
        for name in names:
            member = Path(name).name if name == MESH else name
            if z.namelist().count(member) != 1 or z.getinfo(member).file_size != FILES[name]["bytes"]:
                raise ValueError(f"Missing, duplicate or incompatible member: {member}")
            dest = stage / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            with z.open(member) as source, dest.open("xb") as output:
                shutil.copyfileobj(source, output)
            verify(dest, name)


def install(archives=None, root=ROOT):
    dest = root / "ancient"
    smoke = root / SMOKE
    if dest.exists() or dest.is_symlink():
        check(root)
        return
    if smoke.exists() or smoke.is_symlink():
        verify(smoke, SMOKE)
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        stage = Path(tmp)
        if archives is None:
            archives = (download(TABLES_URL, stage / "tables.zip"),
                        download(GEOMETRY_URL, stage / "geometry.zip"))
        tables, geometry = archives
        unpack(tables, stage, [key for key in FILES if key != MESH])
        unpack(geometry, stage, [MESH])
        # Verify both archives before making any changes. Existing files are never replaced.
        smoke.parent.mkdir(exist_ok=True)
        if not smoke.exists():
            with smoke.open("xb") as output:
                try:
                    with (stage / SMOKE).open("rb") as source:
                        shutil.copyfileobj(source, output)
                except OSError:
                    output.close()
                    smoke.unlink()
                    raise
        verify(smoke, SMOKE)
        (stage / "ancient").rename(dest)
    check(root)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    action = cli.add_mutually_exclusive_group(required=True)
    action.add_argument("--download", action="store_true", help="Fetch tables and AWPy geometry")
    action.add_argument("--archives", nargs=2, type=Path, metavar=("TABLES", "GEOMETRY"))
    action.add_argument("--check", action="store_true", help="Verify the installed pack offline")
    args = cli.parse_args()
    try:
        if args.check:
            check()
        else:
            install(args.archives)
    except (OSError, ValueError, BadZipFile, KeyError, EOFError) as exc:
        cli.error(f"{exc}. See docs/ancient.md.")
    print(f"Verified {len(FILES)} Ancient files.")

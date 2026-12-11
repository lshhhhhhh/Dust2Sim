"""Install validated data files from a compatible local Dust2Sim kit."""
import argparse
import hashlib
import gzip
import json
import shutil
from pathlib import Path
import tempfile
from zipfile import ZipFile

TOOLS = Path(__file__).resolve().parent
EXPECTED = json.loads((TOOLS/"map-files.json").read_bytes())
DEST = TOOLS.parent/"dust2"


def check(folder, *, packed=False):
    for name,hashes in EXPECTED.items():
        opener = gzip.open if not packed and name.endswith(".gz") else open
        with opener(folder/name,"rb") as src:
            if hashlib.file_digest(src,"sha256").hexdigest() != hashes["packed" if packed else "content"]:
                raise ValueError(f"Incompatible map file: {name}")


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    action=cli.add_mutually_exclusive_group(required=True)
    action.add_argument("kit",type=Path,nargs="?")
    action.add_argument("--check",action="store_true",help="Check installed, decompressed map contents")
    args=cli.parse_args()
    if args.check or DEST.exists():
        check(DEST)
        print("The installed map matches the archived competition kit.")
        return
    with ZipFile(args.kit) as source, tempfile.TemporaryDirectory(dir=DEST.parent) as scratch:
        stage=Path(scratch)/"dust2"
        stage.mkdir()
        for name in EXPECTED:
            with source.open("Dust2Sim/dust2/"+name) as src, (stage/name).open("wb") as dst:
                shutil.copyfileobj(src,dst)
        check(stage,packed=True)
        stage.rename(DEST)
    print(f"Installed {len(EXPECTED)} validated map files.")


if __name__=="__main__":
    main()

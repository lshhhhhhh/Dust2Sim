"""Stage an isolated Windows league server/client from Steam and downloaded release archives."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".cache"
DUST2_VPK_SHA1 = "7dc529cd65d843a2b8a98c297e79b9923dd70a5d"


def compatible_server(game, map_name="de_dust2"):
    version = next(line.partition("=")[2] for line in (game / "csgo/steam.inf").read_text().splitlines()
                   if line.startswith("ServerVersion="))
    if map_name == "de_inferno":
        if version == "2000952":
            with (game / "csgo/maps/de_inferno.vpk").open("rb") as f:
                if hashlib.file_digest(f,"sha256").hexdigest() == "21b8b4f47b267a31904c628f3b6e444c0cbc52e6fc1fde82a09104c82a9c6bc1":
                    return version
        raise ValueError(f"Unverified Inferno map or server version {version}")
    if map_name != "de_dust2":
        raise ValueError("Unknown recorder map")
    if version == "2000950":
        return version
    if version == "2000952":
        with (game / "csgo/maps/de_dust2.vpk").open("rb") as f:
            if hashlib.file_digest(f, "sha1").hexdigest() == DUST2_VPK_SHA1:
                return version
    raise ValueError(f"Unverified Dust II map or server version {version}")


def stock_copy(src, dst):
    for path in src.rglob("*"):
        rel = path.relative_to(src)
        if (not path.is_file() or any(n in ("addons", "cfg_back", "rpt", "replays", "save", "workshop")
                                      for n in rel.parts) or path.suffix.lower() not in
                (".vpk", ".dll", ".exe", ".pdb", ".gi", ".inf", ".cfg", ".txt", ".res", ".vdf",
                 ".bin", ".json", ".kv3", ".manifest", ".signatures", ".vcs", ".dat", ".ttf", ".otf",
                 ".vcfg", ".conf", ".png", ".ico", ".lst", ".vsc")
                or path.name.startswith(("~", "hs_err")) or path.suffix == ".txt" and path.name[:1].isdigit()):
            continue
        target = dst / rel
        if target.exists():
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        # Link only immutable engine content. Config, executables and libraries are private copies.
        if path.suffix.lower() == ".vpk":
            os.link(path, target)
        else:
            shutil.copyfile(path, target)


def extract(archive, dest, select=None):
    with ZipFile(archive) as z:
        for item in z.infolist():
            if item.is_dir() or select and not select(item.filename):
                continue
            target = (dest / item.filename).resolve()
            if not target.is_relative_to(dest.resolve()):
                raise ValueError(item.filename)
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(item) as src, target.open("wb") as out:
                shutil.copyfileobj(src, out)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("game", type=Path)
    p.add_argument("packages", type=Path)
    a = p.parse_args()
    version = compatible_server(a.game)
    server = CACHE / "dust-demo-native/game"
    for dest in (server,):
        if (dest / "csgo/steam.inf").is_file() and compatible_server(dest) != version:
            raise ValueError(f"{dest} already contains a different build")
        stock_copy(a.game, dest)
        if compatible_server(dest) != version:
            raise ValueError(f"Incomplete game copy in {dest}")
    packages = a.packages
    for name in ("mmsource-2.0.0-git1494-windows.zip", "counterstrikesharp-with-runtime-windows-1.0.381.zip",
                 "BotController-MM-windows-0.10.1.zip", "BotController-CSS-API-0.10.1.zip"):
        extract(packages / name, server / "csgo")
    config = server / "csgo/gameinfo.gi"
    lines = config.read_text(encoding="utf-8-sig").splitlines(keepends=True)
    if not any("csgo/addons/metamod" in line for line in lines):
        at = next(i for i, line in enumerate(lines) if "Game_LowViolence" in line)
        lines.insert(at + 1, "\t\t\tGame\tcsgo/addons/metamod\n")
        config.write_text("".join(lines), encoding="utf8")
    print(f"Staged CS2 {version}, Dust II {DUST2_VPK_SHA1}")


if __name__ == "__main__":
    main()

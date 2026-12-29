"""Check the two release maps. Use --with-ancient to include the optional pack."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
REQUIRED = {"dust2": {"A_CAR_FIRE","B_WINDOW_SMOKE","FIRE_3440_1182"},
            "inferno": {"T_STONE_POP_FLASH","B_COFFINS_SMOKE","B_FIRST_FIRE"},
            "ancient": {"SMOKE_965_5273", "FIRE_1958_6328", "FIRE_4228_4886"}}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def check_map(key):
    sys.path.insert(0, str(ROOT))
    from map_catalog import select_map
    pack = select_map(key)
    from runner import regulation
    import league, seats, cover, utility_lineups, _dust2sim_physics
    version = json.loads((ROOT/"release.json").read_bytes())["rules_revision"]
    engine = {m.__name__: str(Path(m.__file__).resolve()) for m in
              (league, seats, cover, utility_lineups, _dust2sim_physics)}
    book = utility_lineups.LINEUPS
    pins = json.loads((ROOT/"tools/maps/utility_pins.json").read_bytes())[key]
    require(REQUIRED[key] | set(pins) <= utility_lineups.RECOMMENDED.keys(),
            f"Missing featured or legacy route for {key}")
    require(all(v.target in cover.baked_nodes() for v in book.values() if v.kind=="smoke"),
            f"Unmeasured smoke in {key}")
    for name, row in book.items():
        if row.kind == "fire":
            for ct in (False, True):
                require(utility_lineups.burn_pattern(name,ct),f"Unmeasured fire {name}")
        for start in row.sources:
            solution = league.throw_solution(row.kind,start,row.target)
            require(solution and solution[0]==name, f"Unusable setup {name} from {start}")
    policies = [ROOT / "easy_bot.py"] * 10
    for pro in (False, True):
        modes = []
        for strict in (False, True):
            games = []
            for info, caps, result, replay in regulation(
                    policies, 103, strict=strict, record=True, pro=pro, limit=2):
                h = replay["header"]
                require(h["map"] == pack.name and h["build"] == pack.build, "Unexpected map")
                require(h["rules_revision"] == version, "Version mismatch")
                require((h["match"].get("mode") == "pro") == pro, "Wrong memory policy")
                require(h["utility"]["throw_policy"] == "recorded_or_clear_arc", "Legacy throw policy")
                require(h["hearing"]["smoke_spread"] == "sound_spray_v2", "Legacy smoke policy")
                require(h["teammate_hp"] and h["teammate_yaw"] and h["killfeed"], "Old seat interface")
                require(len(replay["frames"]) > h["timing"]["buy_ticks"], "No play recorded")
                raw = json.dumps(replay["frames"], sort_keys=True, separators=(",", ":"))
                games.append((result["score"], hashlib.sha256(raw.encode()).hexdigest()))
            require(len(games) == 2, "Incomplete match")
            modes.append(games)
        require(modes[0] == modes[1], f"Fast and strict play differ on {key}, pro={pro}")
    # Map assets and the outcome of the previous round can legitimately differ.
    local = {"map", "build", "sites", "site_nodes", "entrances", "navigation",
             "mid_doors", "radar", "transform", "match"}
    shared = {k: v for k, v in h.items() if k not in local}
    shared["utility"] = {k: v for k, v in h["utility"].items() if k not in ("lineups", "smoke_spots")}
    shared["movement"] = {k: v for k, v in h["movement"].items() if k not in ("jump_routes", "sampled_edges")}
    print(json.dumps(dict(engine=engine, rules=shared), sort_keys=True))


def run(with_ancient=False):
    def command(*args, key="dust2", capture=False):
        env = dict(os.environ, CS2SIM_MAP=key, DUST2SIM_MAP=key)
        return subprocess.run([sys.executable, "-B", "-X", "utf8", *args], check=True,
                              env=env, cwd=ROOT, timeout=300, encoding="utf8",
                              stdout=subprocess.PIPE if capture else None).stdout

    command("tools/import_map.py", "--check")
    command("tools/import_inferno.py", "--check")
    keys = ["dust2", "inferno"]
    if with_ancient:
        command("tools/import_ancient.py", "--check")
        keys.append("ancient")
    results = []
    for key in keys:
        results.append(json.loads(command(str(Path(__file__).resolve()), key, key=key, capture=True)))
        print(f"{key}: Standard and Pro, fast vs strict, 2 rounds each OK", flush=True)
    for key, result in zip(keys[1:], results[1:]):
        require(results[0]["engine"] == result["engine"], f"Different engine binaries on {key}")
        a, b = results[0]["rules"], result["rules"]
        require(a == b, f"Gameplay settings differ on {key}: "
                f"{[k for k in a.keys() | b.keys() if a.get(k) != b.get(k)]}")
    command("-m", "unittest", "discover", "-s", "tests")
    command("-m", "unittest", "discover", "-s", "native", "-p", "test_*.py")


if __name__ == "__main__":
    if sys.argv[1:] in ([], ["--with-ancient"]):
        run(with_ancient=bool(sys.argv[1:]))
    else:
        check_map(sys.argv[1])

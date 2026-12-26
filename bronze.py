"""Run the archived Inferno match from player code, without reading any replay."""
import argparse
from copy import deepcopy
import gzip
import hashlib
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
PLAYERS = ROOT / "players"
os.environ["CS2SIM_MAP"] = os.environ["DUST2SIM_MAP"] = "inferno"


def verify_files(schedule):
    for line in (ROOT / "referee.sha256").read_text(encoding="utf-8").splitlines():
        expected, filename = line.split("  ", 1)
        if not filename.startswith(("inferno/", "smoke_data/")):
            continue
        path = ROOT / filename
        if not path.is_file():
            raise SystemExit("Extract Bronze-Inferno-data.zip in the project root. "
                             f"Missing {filename}")
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError(f"Wrong map data: {filename}")
    checked = {}
    for row in schedule["rounds"]:
        if [p["seat"] for p in row["players"]] != list(range(10)):
            raise ValueError("Invalid seat order")
        for p in row["players"]:
            path = (PLAYERS / p["file"]).resolve()
            if not path.is_relative_to(PLAYERS) or path.suffix != ".py":
                raise ValueError(f"Unexpected file: {path}")
            if path not in checked:
                checked[path] = hashlib.sha256(path.read_bytes()).hexdigest()
            if checked[path] != p["sha256"]:
                raise ValueError(f"Script differs from the official entry: {path}")
    print(f"Verified {len(checked)} player scripts.", flush=True)


def simulate(schedule, limit, strict, out):
    from runner import SeatGame, WorkerNotes, match, regulation, run_match

    class Recorded(SeatGame):
        # The tournament recorder also saves each player's decoded action.
        def step(self, orders):
            actions = [orders.get(i, {}).get("action", ["wait"]) for i in range(10)]
            frame = super().step(orders)
            frame["seat_actions"] = actions
            return frame

    def play_round(_initial, seed, accounts, strict, record, captains, info, *, map_memory):
        row = schedule["rounds"][info["round"] - 1]
        if (seed, list(captains)) != (row["seed"], row["captains"]):
            raise ValueError("Schedule mismatch")
        files = [PLAYERS / p["file"] for p in row["players"]]
        if not strict:
            return match(files, seed, accounts, False, record, captains, info,
                         game_type=Recorded, map_memory=map_memory)
        context = map_memory.start(info)
        notes = map_memory.load(context)
        hook = WorkerNotes(notes)

        def factory(n, seed):
            return Recorded(n, seed, accounts=deepcopy(accounts), captains=captains,
                            match_info=context)

        factory.TIME_LIMITS = SeatGame.TIME_LIMITS
        commands = [[sys.executable, "-B", "-X", "utf8", str(ROOT / "bronze.py"),
                     "--worker", str(path)] for path in files]
        names = [p["id"] for p in row["players"]]
        result, tape = run_match(factory, commands, names, seed, record,
                                 on_start=hook.send, on_finish=hook.receive)
        broken = [bot["name"] for bot in result["bots"] if bot["dead"] or bot["faults"]]
        if broken:
            raise RuntimeError(f"Worker failures: {broken}")
        map_memory.commit(context, notes, result, hook.plant_turn)
        return result, tape

    rows = schedule["rounds"]
    rounds = regulation([PLAYERS / p["file"] for p in rows[0]["players"]], rows[0]["seed"],
                        captains=rows[0]["captains"], play_round=play_round,
                        limit=limit, record=True, strict=strict, pro=True)
    count = 0
    for info, _, result, tape in rounds:
        count = info["round"]
        row = rows[count - 1]
        score = info["score"].copy()
        score[result["score"].index(1) ^ info["attack_team"]] += 1
        header = tape["header"]
        if (header["map"], header["build"], header["rules_revision"]) != (
                schedule["map"], schedule["build"], schedule["rules_revision"]):
            raise ValueError("Wrong referee or map")
        if out is not None:
            out.mkdir(parents=True, exist_ok=True)
            with gzip.open(out / f"R{count:02}.json.gz", "wt", encoding="utf-8") as f:
                json.dump(tape, f, ensure_ascii=False, separators=(",", ":"))
        # JSON round-trip converts integer object keys to strings before sorting.
        frames = json.loads(json.dumps(tape["frames"], ensure_ascii=False))
        raw = json.dumps(frames, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        digest = hashlib.sha256(raw.encode("utf8")).hexdigest()
        print(f"R{count:02}  MiniMax {score[0]:2} - {score[1]:2} Fable  "
              f"{len(frames):3} frames  {digest[:12]}", flush=True)
        if (digest != row["frames_sha256"] or len(frames) != row["frames"] or
                result["reason"] != row["reason"] or score != row["score_after"]):
            raise RuntimeError(f"R{count:02} differs from the official match")
    if count != limit:
        raise RuntimeError("Match ended early")
    print(f"Verified {count} rounds against the official frame digests.")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--rounds", type=int, choices=range(1, 24), default=23)
    cli.add_argument("--strict", action="store_true", help="Use ten separate timed workers")
    cli.add_argument("--out", type=Path, help="Save simulated rounds as Rxx.json.gz")
    cli.add_argument("--worker", type=Path, help=argparse.SUPPRESS)
    args = cli.parse_args()
    if args.worker:
        from runner import read_player
        from match_memory import serve
        serve(read_player(args.worker))
        return
    schedule = json.loads((PLAYERS / "rounds.json").read_bytes())
    verify_files(schedule)
    simulate(schedule, args.rounds, args.strict, args.out)


if __name__ == "__main__":
    main()

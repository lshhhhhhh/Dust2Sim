"""Run the unchanged scripts and/or recorded seat actions through both backends."""
import argparse
from contextlib import redirect_stdout
from functools import partial
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def packed(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def replay_actions(folder):
    """Supply the same historical inputs to today's rules on each backend."""
    from loadout import new_half
    from seats import SeatGame

    accounts = None
    previous = 0
    paths = sorted(folder.glob("round-*.json"))
    if not paths:
        raise ValueError("Expected round-001.json onwards in the supplied directory")
    for path in paths:
        row = json.loads(path.read_bytes())
        info = row["header"]["match"]
        number = info["round"]
        if number != previous + 1:
            raise ValueError(f"Missing input round before {path}")
        if (number - 1) % info["half_length"] == 0:
            accounts = [new_half(info["starting_cash"]) for _ in range(2)]
        game = SeatGame(10, row["seed"], accounts=accounts, captains=tuple(row["captains"]),
                        match_info=info)
        digest = hashlib.sha256(packed([game.header(), game.frame()]))
        for frame in row["frames"][1:]:
            if game.done:
                break
            radio = {m["sender"]: m["text"] for m in frame["radio"]}
            orders = {}
            for i, action in enumerate(frame["seat_actions"]):
                digest.update(game.encode(i).encode("utf-8"))
                orders[i] = {"action": action, "say": radio.get(i, "")}
            digest.update(packed(game.step(orders)))
        if game.done:
            digest.update(packed(game.result()))
        yield ["archive", number, game.turn, game.done, digest.hexdigest()]
        # An older ruleset can end the round at a different tick. Don't carry
        # that divergence into the inputs for the next independent comparison.
        accounts = row["result"]["accounts"]
        previous = number


def run(args):
    import importlib.machinery
    base = args.worker.resolve()
    sys.path.insert(0, str(base))
    import runner
    from seats import SeatGame
    import seats
    module = Path(seats.__file__).resolve()
    if base != ROOT:
        if module != base / "seats.py":
            raise RuntimeError(f"Expected the reference interpreter at {base}, loaded {module}")
    elif not any(module.name.endswith(s) for s in importlib.machinery.EXTENSION_SUFFIXES):
        raise RuntimeError(f"Expected the C++ referee, loaded {module}")

    obs = hashlib.sha256()

    class Observed(SeatGame):
        def encode(self, seat):
            line = super().encode(seat)
            obs.update(line.encode("utf-8"))
            return line

    for row in runner.regulation(args.lineup, args.seed, record=True, limit=args.rounds,
                                 play_round=partial(runner.match, game_type=Observed)):
        info, _, _, replay = row
        yield ["scrim", info["round"], len(replay["frames"]) - 1, True,
               obs.hexdigest(), hashlib.sha256(packed(row)).hexdigest()]
        obs = hashlib.sha256()
    if args.archive:
        yield from replay_actions(args.archive)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=100)
    parser.add_argument("--rounds", type=int, default=6, choices=range(1, 25))
    parser.add_argument("--lineup", type=Path, nargs=10, default=[ROOT / "easy_bot.py"] * 10)
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--reference", type=Path, required=True,
                        help="separate Python reference directory at 924d2fb with map data")
    parser.add_argument("--worker", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        # Keep a bot's debug prints out of the comparison stream.
        output = sys.stdout
        with redirect_stdout(sys.stderr):
            for entry in run(args):
                print(json.dumps(entry), file=output, flush=True)
        return

    # Independent interpreters keep route caches, game state and bot imports separate.
    def worker(directory):
        env = dict(os.environ, PYTHONHASHSEED="0")
        return subprocess.Popen([sys.executable, "-B", "-X", "utf8", str(Path(__file__).resolve()),
                                 "--worker", str(directory), *sys.argv[1:]],
                                env=env, stdout=subprocess.PIPE, text=True)

    if args.reference.resolve() == ROOT or not (args.reference / "seats.py").is_file():
        parser.error("Pass a separate reference checkout with seats.py")
    with worker(args.reference) as reference, worker(ROOT) as candidate:
        count = ticks = incomplete = 0
        for left, right in zip(reference.stdout, candidate.stdout, strict=True):
            if left != right:
                raise SystemExit(f"Mismatch\nPython {left}C++ {right}")
            kind, number, steps, done, *_ = json.loads(left)
            count += 1
            ticks += steps
            incomplete += not done
            print(f"{kind} R{number:02} OK  {steps} ticks", flush=True)
        if reference.wait() or candidate.wait() or not count:
            raise SystemExit("Verification worker failed")
        print(f"Equal across {count} rounds, {ticks} ticks, {10*ticks} observations. "
              f"Historical inputs ending before current round settlement: {incomplete}.")


if __name__ == "__main__":
    main()

"""Run 5v5 scripted matches and save a replay for CS2 SourceTV recording."""
import argparse
import json
import os
from pathlib import Path
import sys

from map_catalog import MAPS, select_map

ROOT = Path(__file__).resolve().parent
RELEASE = json.loads((ROOT / "release.json").read_bytes())
EASY_BOT = ROOT / "easy_bot.py"


def __getattr__(name):
    # Keep --version, --help and select_map usable before installing map assets.
    if name in ("match", "regulation", "round_info", "read_player", "MapMemory"):
        import runner
        return getattr(runner, name)
    raise AttributeError(name)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--version", action="version", version=f"{RELEASE['name']} {RELEASE['version']}")
    commands = cli.add_subparsers(dest="command", required=True)
    worker = commands.add_parser("worker", help="Read observations and write actions as JSON lines")
    worker.add_argument("player", type=Path)
    worker.add_argument("--map", choices=MAPS, help=argparse.SUPPRESS)
    worker.add_argument("--pro", action="store_true", help=argparse.SUPPRESS)
    play = commands.add_parser("scrim", help="Run a regulation match or the first N rounds")
    play.add_argument("--map", choices=MAPS, type=lambda key: key.removeprefix("de_"),
                      help="Play on a registered map. Default: the active map or Dust II")
    play.add_argument("--lineup", type=Path, nargs=10, metavar="PLAYER",
                      help="Ten player scripts in starting T, CT order (default: map demo)")
    play.add_argument("--rounds", type=int, choices=range(1,25), default=24)
    play.add_argument("--seed", type=int, default=100)
    play.add_argument("--strict", action="store_true", help="Run trusted players in ten timed workers")
    play.add_argument("--pro", action="store_true", help="Keep each player's private notes for one map")
    play.add_argument("--overtime", type=int, choices=range(5), default=0, metavar="N",
                      help="At 12:12, play up to N MR3 periods (0-4, default 0)")
    play.add_argument("--replay", type=Path, required=True)
    args = cli.parse_args()
    if args.command == "scrim" and args.overtime and args.rounds != 24:
        cli.error("--overtime requires a full map")
    try:
        pack = select_map(args.map)
    except (ValueError, RuntimeError) as error:
        cli.error(str(error))
    os.environ["CS2SIM_MAP"] = os.environ["DUST2SIM_MAP"] = pack.key
    if not all((pack.assets / filename).is_file() for filename in pack.required):
        cli.error(f"Map data is missing for {pack.name}. {pack.install_hint}")
    if args.command == "scrim" and args.lineup is None:
        attack, defense = pack.demo
        args.lineup = [ROOT / attack]*5 + [ROOT / defense]*5
    from runner import read_player, regulation
    if args.command == "worker":
        decide = read_player(args.player)
        if args.pro:
            from match_memory import serve
            return serve(decide)
        memory = {}
        for line in sys.stdin:
            print(json.dumps(decide(json.loads(line),memory),separators=(",",":")),flush=True)
        return
    rounds = []
    for info,caps,result,row in regulation(args.lineup,args.seed,strict=args.strict,record=True,
                                           limit=args.rounds,pro=args.pro,overtime=args.overtime):
        side = info["attack_team"]
        score = info["score"].copy()
        score[side ^ result["score"].index(1)] += 1
        if row["header"]["rules_revision"] != RELEASE["rules_revision"]:
            raise RuntimeError("The running referee does not match release.json")
        rounds.append(dict(row, seed=args.seed+info["round"]-1, teams=[side,1-side],
                           captains=caps, round_score=result["score"], reason=result["reason"]))
    args.replay.parent.mkdir(parents=True,exist_ok=True)
    args.replay.write_text(json.dumps(dict(teams=["Team 1","Team 2"], rounds=rounds,
                                           release=RELEASE["version"]),ensure_ascii=False,
                                      separators=(",",":")),encoding="utf8")
    print(json.dumps(dict(score=score,rounds=len(rounds),replay=str(args.replay))))


if __name__ == "__main__":
    main()

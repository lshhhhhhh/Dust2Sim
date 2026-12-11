"""Run 5v5 scripted matches and save a replay for CS2 SourceTV recording."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
RELEASE = json.loads((ROOT / "release.json").read_bytes())
EASY_BOT = ROOT / "easy_bot.py"


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--version", action="version",
                     version=f"{RELEASE['name']} {RELEASE['version']} ({RELEASE['rules_revision']})")
    commands = cli.add_subparsers(dest="command", required=True)
    worker = commands.add_parser("worker", help="Read observations and write actions as JSON lines")
    worker.add_argument("player", type=Path)
    play = commands.add_parser("scrim", help="Run a regulation match or the first N rounds")
    play.add_argument("--lineup", type=Path, nargs=10, metavar="PLAYER", default=[EASY_BOT]*10,
                      help="Ten player scripts in starting T, CT order (default: ten Easy Bots)")
    play.add_argument("--rounds", type=int, choices=range(1,25), default=24)
    play.add_argument("--seed", type=int, default=100)
    play.add_argument("--strict", action="store_true", help="Run trusted players in ten timed workers")
    play.add_argument("--replay", type=Path, required=True)
    args = cli.parse_args()
    if not (ROOT/"dust2/navigation.json").is_file():
        cli.error("Map data is missing. Run python tools/import_map.py --download or see docs/map-data.md.")
    from runner import read_player, regulation
    if args.command == "worker":
        decide = read_player(args.player)
        memory = {}
        for line in sys.stdin:
            print(json.dumps(decide(json.loads(line),memory),separators=(",",":")),flush=True)
        return
    rounds = []
    for info,caps,result,row in regulation(args.lineup,args.seed,strict=args.strict,record=True,limit=args.rounds):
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

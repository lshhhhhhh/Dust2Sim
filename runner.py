"""Run trusted example policies using the competition referee."""
import importlib.util
from functools import partial
import json
from pathlib import Path
import sys

_version = json.loads(Path(__file__).with_name("release.json").read_bytes())["version"]
try:
    import _dust2sim_physics as _engine
except ImportError as error:
    raise ImportError(f"Install the CS2Sim {_version} engine wheel or build with "
                      f"'python -m pip install .' from this checkout. {error}") from error
if getattr(_engine, "__version__", None) != _version:
    raise ImportError(f"Expected CS2Sim {_version}. Replace the engine at {_engine.__file__} "
                      "with the matching wheel or rebuild in place.")

from cs2_map import MAP
# Old teams sometimes carry a stale map_dust2.py beside player.py. Bind our
# compatibility module before read_player puts a team directory on sys.path.
import map_dust2
from seats import SeatGame, DEFAULT_CAPTAINS
from loadout import new_half
from upstream.core import run_match

def read_player(path):
    path = Path(path).resolve()
    spec = importlib.util.spec_from_file_location("dust_player",path)
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0,str(path.parent))
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.path.pop(0)
    return mod.decide


def match(files, seed, accounts, strict, record, captains=DEFAULT_CAPTAINS, match_info=None, *, game_type=SeatGame):
    factory=partial(game_type,accounts=accounts,captains=captains,match_info=match_info)
    if strict:
        factory.TIME_LIMITS = SeatGame.TIME_LIMITS
        commands = [[sys.executable,"-B","-X","utf8",str(Path(__file__).with_name("dust2sim.py")),
                     "worker","--map",MAP,str(p.resolve())] for p in files]
        result,replay = run_match(factory,commands,[p.name for p in files],seed,record)
        broken = [(i,b["dead"],b["faults"]) for i,b in enumerate(result["bots"]) if b["dead"] or b["faults"]]
        if broken:
            raise RuntimeError(f"Seat failures: {broken}")
        return result,replay
    game = factory(10,seed)
    policies = [read_player(p) for p in files]
    memories = [{} for _ in files]
    frames = [game.frame()] if record else []
    while not game.done:
        orders = {}
        for i,policy in enumerate(policies):
            # JSON boundary prevents accidental mutation of the local referee's observation.
            obs = json.loads(game.encode(i))
            orders[i] = game.decode(i,json.dumps(policy(obs,memories[i])))
        frame = game.step(orders)
        if record:
            frames.append(frame)
    return game.result(),dict(header=game.header(),frames=frames) if record else None


def round_info(index, score, *, half_length=12, starting_cash=800, match_format="MR12"):
    attack_team = index//half_length
    return dict(format=match_format,round=index+1,half=attack_team+1,half_length=half_length,
                target_score=half_length+1,score=score.copy(),attack_team=attack_team,starting_cash=starting_cash)


def regulation(files, seed, *, captains=DEFAULT_CAPTAINS, strict=False, record=False,
               limit=24, starting_cash=800,play_round=None):
    """One MR12 regulation match. Score indices stay with the original teams."""
    score = [0,0]
    referee = play_round or match
    for index in range(min(limit,24)):
        attack_team = index//12
        if index%12==0:
            accounts = [new_half(starting_cash),new_half(starting_cash)]
        lineup = files[5:]+files[:5] if attack_team else files
        current_caps = (captains[1]-5,captains[0]+5) if attack_team else captains
        info = round_info(index,score,starting_cash=starting_cash)
        result,replay = referee(lineup,seed+index,accounts,strict,record,current_caps,info)
        accounts = result["accounts"]
        winning_side = result["score"].index(1)
        score[winning_side ^ attack_team] += 1
        yield info,current_caps,result,replay
        if 13 in score:
            break

"""Extract anonymous grenade flights for one map from local CS2 GOTV demos.

The map build tool needs demoparser2, pandas and numpy. No demo files, IDs
or third-party services are required by the referee.
"""
import argparse
from pathlib import Path
import hashlib
import gzip
import json
import math

EVENTS = {"smoke": "smokegrenade_detonate", "flash": "flashbang_detonate",
          "he": "hegrenade_detonate", "fire": "inferno_startburn"}
WEAPONS = {"smokegrenade": "smoke", "flashbang": "flash", "hegrenade": "he",
           "incgrenade": "fire", "molotov": "fire"}
PROJECTILES = {"CSmokeGrenadeProjectile": "smoke", "CFlashbangProjectile": "flash",
               "CHEGrenadeProjectile": "he", "CMolotovProjectile": "fire"}


def extract(parser):
    import numpy as np
    events = dict(parser.parse_events(["grenade_thrown", "round_freeze_end", "round_end",
                                      *EVENTS.values()], player=["X", "Y", "Z", "team_num"]))
    begins, ends = (events[k].tick.to_numpy() for k in ("round_freeze_end", "round_end"))
    g = parser.parse_grenades()
    g = g[g.grenade_type.isin(PROJECTILES)].sort_values(["grenade_entity_id", "tick"])
    # A projectile entity number can be reused, including in the same round.
    groups = ((g.grenade_entity_id.diff() != 0) | (g.tick.diff() != 1) |
              (g.steamid != g.steamid.shift(fill_value=0)) |
              (g.grenade_type != g.grenade_type.shift())).cumsum()
    flights = {}
    for _, rows in g.groupby(groups):
        if len(rows) < 8:
            continue
        r = rows.iloc[0]
        flights[(str(r.steamid), PROJECTILES[r.grenade_type], int(r.tick))] = (
            int(r.grenade_entity_id), rows[["x", "y", "z"]].to_numpy())
    bursts = {}
    for kind, key in EVENTS.items():
        if key not in events:
            continue
        for r in events[key].itertuples():
            bursts.setdefault((r.user_steamid, kind), []).append(
                (int(r.tick), r.entityid, [r.x, r.y, r.z]))
    # Some older recordings omit grenade_thrown. Read the thrower's feet
    # on the first projectile tick, not on the earlier weapon_fire event.
    if "grenade_thrown" in events:
        origins = {(r.user_steamid, WEAPONS.get(r.weapon), int(r.tick)):
                   (r.user_team_num, [r.user_X, r.user_Y, r.user_Z])
                   for r in events["grenade_thrown"].itertuples()}
    else:
        poses = parser.parse_ticks(["X", "Y", "Z", "team_num"],
                                   ticks=sorted({t for _, _, t in flights}))
        feet = {(str(r.steamid), int(r.tick)): (r.team_num, [r.X, r.Y, r.Z])
                for r in poses.itertuples()}
        origins = {k: feet.get((k[0], k[2]), (None, None)) for k in flights}
    for (user, kind, t), (side, src) in origins.items():
        if kind is None or side not in (2, 3):
            continue
        start, end = np.searchsorted(begins, t, 'right'), np.searchsorted(ends, t)
        if not start or end == len(ends) or (end and begins[start-1] < ends[end-1]):
            continue
        pair = flights.get((user, kind, t))
        if pair is None:
            continue
        entity, samples = pair
        if not np.isfinite(src).all() or math.dist(samples[0], [*src[:2], src[2]+60]) > 65:
            continue
        for tick, eid, dest in bursts.get((user, kind), ()):
            if not 8 <= tick-t <= min(len(samples)+2, 64*12) or tick > ends[end]:
                continue
            if kind != 'fire' and entity != eid:
                continue
            # An inferno is a new entity. Match actual ignition to the last
            # projectile sample, not to a different fire by the same player.
            path = samples[:tick-t]
            if not np.isfinite(dest).all() or math.dist(path[-1], dest) > 36:
                continue
            if not np.isfinite(path).all() or np.max(np.linalg.norm(np.diff(path, axis=0), axis=1)) > 42:
                continue
            yield dict(kind=kind, side=int(side), t=t, src=src,
                       flight=tick-t, path=np.vstack([path,dest]).round(2).tolist())
            break


def run(job):
    from demoparser2 import DemoParser
    path, target, map_name = job
    parser = DemoParser(str(path))
    if parser.parse_header().get("map_name") != "de_" + map_name:
        return
    with path.open("rb") as f:
        checksum = hashlib.file_digest(f, "sha256").hexdigest()
    dest = target / (checksum + ".json.gz")
    if not dest.exists():
        rows = list(extract(parser))
        dest.write_bytes(gzip.compress(json.dumps(rows, separators=(",", ":")).encode(), compresslevel=2))
    print(checksum[:10], len(json.loads(gzip.decompress(dest.read_bytes()))), flush=True)


if __name__ == "__main__":
    from concurrent.futures import ProcessPoolExecutor
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("output", type=Path)
    ap.add_argument("demos", type=Path, nargs="+")
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--map", choices=("dust2", "inferno"), default="dust2")
    args = ap.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(args.jobs) as pool:
        list(pool.map(run, ((p, args.output, args.map) for p in args.demos)))

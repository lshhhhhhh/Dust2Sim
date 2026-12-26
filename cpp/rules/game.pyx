"""A radar-view 5v5 game on a CS2Sim map for meow-ai-arena's two-team interface."""
cimport mechanics as mech
import json
import math
import random
from cs2_map import (MAP_NAME, EDGES, ENTRANCES, NAV, SITES, SPAWNS, XY, advance, navigation_path,
                       smoke_blocks, static_visible)


TICK_MS = 200
ROUND_TIME_EXPIRED = "守方守到超时"
C4_DETONATED = "装置倒计时结束"

def ticks(seconds):
    """Nearest decision boundary, rounding half a tick upwards."""
    return math.floor(seconds * 1000 / TICK_MS + .5)


ROUND_TICKS = ticks(115)
FUSE_TICKS = ticks(40)
PLANT_TICKS = ticks(3.125)
DEFUSE_TICKS = ticks(10)
KIT_DEFUSE_TICKS = ticks(5)
SMOKE_TICKS = ticks(22.0625)
ITEMS = ("compact", "standard", "precision", "standard", "compact")
# Distances use radar pixels. The three hit tables are arcade probabilities.
HIT = {"compact": (.68, .33, .12), "standard": (.52, .46, .29),
       "precision": (.34, .51, .64)}
COOLDOWN = {"compact": 3, "standard": 4, "precision": 6}


def distance2(a, b):
    return (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2


class Game:
    TIME_LIMITS = (3.0, .2)
    round_ticks = ROUND_TICKS

    def __init__(self, n, seed):
        if n != 2:
            raise ValueError("One program controls each five-player team")
        self.rng = random.Random(seed)
        self.turn = 0
        self.done = False
        self.winner = self.site = None
        self.reason = ""
        self.fuse = None
        self.smoke = {}
        self.events = []
        self.shots = []
        self.units = []
        for side, spawn in enumerate(SPAWNS):
            for j in range(5):
                self.units.append(dict(id=side * 5 + j, side=side, pos=spawn[j],
                                       hp=2, gun=ITEMS[j], ready=0, smoke=(j == 1),
                                       progress=0))

    def header(self):
        return dict(map=MAP_NAME, build=NAV["version"], tick_ms=TICK_MS,
                    **({"radar": NAV["radar"], "transform": NAV["transform"]} if "radar" in NAV else {}),
                    sites={k: XY[n] for k,n in SITES.items()}, site_nodes=SITES,
                    entrances=ENTRANCES, navigation=navigation_path())

    def visible(self, a, b):
        return static_visible(a,b) and not any(smoke_blocks(a,b,c) for c in self.smoke)

    def perceives(self, unit, node):
        return self.visible(unit["pos"], node)

    def sees_player(self, unit, target):
        return self.perceives(unit,target["pos"])

    def state(self, side):
        own = [u for u in self.units if u["side"] == side]
        seen = {u["id"]: [v["id"] for v in self.units if v["side"] != side and
                          v["hp"] and u["hp"] and self.sees_player(u,v)]
                for u in own}
        ids = {i for group in seen.values() for i in group}
        return dict(turn=self.turn, side=side, allies=[dict(u, pos=XY[u["pos"]], node=u["pos"]) for u in own], seen=seen,
                    enemies=[dict(id=u["id"], pos=XY[u["pos"]]) for u in self.units if u["id"] in ids],
                    site=self.site, fuse=self.fuse)

    def encode(self, i):
        observation = self.state(i)
        if self.turn == 0:
            observation["board"] = self.header()
        return json.dumps(observation, separators=(",", ":")) + "\n"

    def decode(self, i, line):
        order = json.loads(line)
        if not isinstance(order, dict):
            raise ValueError("expected an object keyed by player id")
        result = {}
        for k, action in order.items():
            if not isinstance(action, list) or not action or not isinstance(action[0], str):
                raise ValueError("expected an action array")
            uid = int(k)
            if uid not in range(5*i, 5*i+5):
                raise ValueError("unknown player id")
            op, *args = action
            if not self.valid_action(op, args):
                raise ValueError("invalid game action")
            result[uid] = action
        return result

    def valid_action(self, op, args):
        required = {"wait": 0, "move": 2, "shoot": 1, "smoke": 0, "use": 0}
        return ((required.get(op) == len(args) or (op == "move" and len(args) == 1))
                and all(type(v) is int for v in args))

    def prepare_actions(self, orders, units):
        pass

    def end_tick(self):
        pass

    def can_target(self, u, v):
        return v["hp"] and v["side"] != u["side"] and self.sees_player(u,v)

    def queue_shot(self, u, v, damage, *, steadiness=None):
        amount = self.fire(u,v,steadiness=steadiness)
        if amount:
            damage[v["id"]] = damage.get(v["id"],0) + amount

    def fire(self, u, v, *, steadiness=None):
        pos = u["pos"]
        d = distance2(XY[pos], XY[v["pos"]])
        chance = HIT[u["gun"]][0 if d <= 65**2 else 1 if d <= 170**2 else 2]
        u["ready"] = self.turn + COOLDOWN[u["gun"]]
        hit = self.rng.random() < chance
        self.shots.append([u["id"], v["id"], XY[pos], XY[v["pos"]], hit])
        return int(hit)

    def take_damage(self, unit, amount):
        unit["hp"] = max(0, unit["hp"] - amount)

    def resolve_damage(self, damage):
        for uid, amount in damage.items():
            unit = self.units[uid]
            self.take_damage(unit, amount)
            if not unit["hp"]:
                self.events.append(f"{uid} 号出局")

    def apply_movement(self, unit, destination):
        unit["pos"] = destination

    def move_destination(self, unit, goal):
        return advance(unit["pos"], goal)

    def move_units(self, units, moves):
        for u in units:
            if u["hp"]:
                self.apply_movement(u, moves.get(u["id"],u["pos"]))

    def site_at(self, node):
        return next((k for k,pos in SITES.items() if pos==node),None)

    def after_movement(self, orders):
        pass

    def resolve_fire(self, orders, units):
        damage = {}
        for u in units:
            action = orders.get(u["id"], ["wait"])
            if action[0] == "shoot" and u["ready"] <= self.turn and 0 <= action[1] < len(self.units):
                target = self.units[action[1]]
                if self.can_target(u,target):
                    self.queue_shot(u,target,damage)
        self.resolve_damage(damage)

    def site_for_unit(self,unit):
        return self.site_at(unit["pos"])

    def can_plant(self, unit):
        return True

    def plant(self, unit, site):
        self.site, self.fuse = site, self.turn + 1 + FUSE_TICKS
        self.events.append(f"{site} 点装置已启动")

    def finish(self, side, reason):
        self.done, self.winner, self.reason = True, side, reason
        self.events.append(reason)

    def detonate(self):
        self.finish(0, C4_DETONATED)

    def step(self, orders):
        self.events, self.shots = [], []
        orders = {**orders.get(0, {}), **orders.get(1, {})}
        units = [u for u in self.units if u["hp"]]
        moves = {}
        for u in units:
            uid = u["id"]
            action = orders.get(uid, ["wait"])
            if action == ["smoke"] and u["smoke"]:
                u["smoke"] = False
                self.smoke[u["pos"]] = self.turn + SMOKE_TICKS
                self.events.append(f"{uid} 号释放烟幕")
        self.prepare_actions(orders, units)
        for u in units:
            uid, pos = u["id"], u["pos"]
            op, *args = orders.get(uid, ["wait"])
            if op == "move":
                if len(args) == 1:
                    moves[uid] = self.move_destination(u, args[0])
                else:
                    # Coordinate-form orders select a directly connected radar sample.
                    moves[uid] = next((n for n in EDGES[pos] if list(map(round, XY[n])) == args), pos)
        self.resolve_fire(orders, units)
        self.move_units(units,moves)
        self.after_movement(orders)
        previous_site = self.site
        # Award the single interaction after movement, casualties and interruptions.
        # Holding use has priority. Resolve equal-tick starts by seat, never by kit.
        owner = None
        if previous_site is not None and self.winner is None:
            eligible = (u for u in units if u["side"] == 1 and u["hp"]
                        and orders.get(u["id"], ["wait"])[0] == "use"
                        and self.site_for_unit(u) == previous_site)
            for candidate in eligible:
                if owner is None or mech.prefer_defuser(bool(candidate["progress"]), candidate["id"],
                                                        bool(owner["progress"]), owner["id"]):
                    owner = candidate
        for u in units:
            op = orders.get(u["id"], ["wait"])[0]
            site = self.site_for_unit(u)
            can_use = site and ((u["side"] == 0 and self.site is None and self.can_plant(u))
                                or u is owner)
            if u["hp"] and can_use and op == "use" and self.winner is None:
                if u["progress"] == 0:
                    u["use_ticks"] = PLANT_TICKS if u["side"] == 0 else (
                        KIT_DEFUSE_TICKS if u.get("defuse_kit") else DEFUSE_TICKS)
                u["progress"] += 1
                if u["progress"] == u["use_ticks"]:
                    if u["side"] == 0:
                        self.plant(u, site)
                    else:
                        self.finish(1, "守方解除装置")
                    u["progress"] = 0
            else:
                u["progress"] = 0
        self.turn += 1
        self.smoke = {p: until for p, until in self.smoke.items() if until > self.turn}
        self.end_tick()
        alive = [any(u["hp"] for u in self.units if u["side"] == s) for s in (0, 1)]
        if self.winner is None:
            if self.site and self.turn >= self.fuse:
                self.detonate()
            elif not self.site and (not alive[0] or self.turn >= self.round_ticks):
                self.finish(1, "攻方全员出局" if not alive[0] else ROUND_TIME_EXPIRED)
            elif not alive[1]:
                self.finish(0, "守方全员出局")
        return self.frame()

    def frame(self):
        return dict(t=self.turn, units=[[*XY[u["pos"]], u["hp"], u["progress"], u["pos"]] for u in self.units],
                    site=self.site, fuse=self.fuse, smoke=[XY[n] for n in self.smoke],
                    shots=self.shots, events=self.events)

    def result(self):
        return dict(score=[int(self.winner == i) for i in (0, 1)], reason=self.reason)

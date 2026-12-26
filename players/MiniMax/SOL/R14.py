"""Inferno team policy for the public CS2Sim seat interface."""
from itertools import permutations
from math import atan2, degrees, hypot
from map_dust2 import EDGES, XY, XYZ, routing


A = 1406
B = 4547
LOW = 5559
MID = 5918
BRACKET = 3473
SHORT = 6370
LANE = 3643
FRONT = 6796
BACK_BOX = 1609
PIT = 7481
GRAVE = 1725
PIT_LIP = 4295
A_BACK = 1646
A_SIDE = 1432
A_PLANT_LEFT = 6798
A_PLANT_RIGHT = 1386
B_PLANT_LEFT = 4549
A_RAMP_SIDE = 1401
A_MID_SCREEN = 3473
A_SHORT_APPROACH = (1024, 6416, 6356)
B_CROSS_AIM = 2335
B_SIDE_RETAKE_AIM = 2512
B_SIDE_WIDE_AIM = 8320
B_NEW_RETAKE_AIM = 4688
HAY = 1509
BALCONY = 3872
APPS = 6731
HALL = 6330
STAIRS = 6172
ALT = 5309
LONG = 3595
LIBRARY = 7521
MOTO = 7390
ARCH = 7090
TRAMP = 3119
MID_PEEK = 5550
BOTTOM_B = 908
LOGS = 3479
BENCH = 3621
CAR = 6906
HALF = 3771
SAND = 3841
TOP_B = 6970
BANANA_EDGE = 1162
BANANA_HE = 3566
BANANA_FIRE = 6666
BANANA_POP = 6816
B_ANGLE = 4029
DOOR = 1670
CT_B = 7842
COFFINS = 4947
FIRST = 7610
FIRST_TOP = 1852
B_SIDE = 7956
B_SIDE_WIDE = 7957
SECOND_TOP = 1843
NEW = 7710
FOUNTAIN = 2165
RUINS = 8370
B_STAGING = (908, 6426, 6280, 6281, 6099)
B_SUPPORT_STAGE = 6462
B_FLASH_STAGE = 907
B_GRENADE_COVER = 3229
B_BEND_PEEK = 6814
BUY_TICKS = 10
GUN_VALUE = {None: 0, "pistol": 0, "deagle": 1, "smg": 2, "rifle": 4, "awp": 5}


def dist(pos, other):
    return hypot(pos[0] - other[0], pos[1] - other[1])


def yaw_to(pos, other):
    return round(degrees(atan2(other[1] - pos[1], other[0] - pos[0]))) % 360


def off_angle(yaw, want):
    return abs((yaw - want + 180) % 360 - 180)


def at(me, node, radius=4.5):
    if node in (BACK_BOX, SECOND_TOP, FIRST_TOP):
        return me["node"] == node
    return me["node"] == node or dist(me["pos"], XY[node]) <= radius


def move(goal, aim=None, quiet=False):
    if aim is None or aim == goal:
        return ["walk" if quiet else "move", goal]
    return ["walk" if quiet else "strafe", goal, aim]


def to_hold(me, goal, aim, radius=4.5):
    if at(me, goal, radius):
        return ["hold", aim]
    if dist(me["pos"], XY[goal]) < 175:
        return move(goal, aim)
    return move(goal)


def area(node):
    x, y = XY[node]
    if y < 259 and x < 900:
        return "B"
    if x > 855 and y > 510:
        return "A"
    if x < 735 and y < 480:
        return "N"
    return "M"


def site_at(pos):
    return "A" if dist(pos, XY[A]) < dist(pos, XY[B]) else "B"


def awake(me, turn):
    return turn >= max(me.get("ready", 0), me.get("gun_after_throw", 0))


def holding_utility(me, kind):
    return bool(me.get(kind, 0))


def lineup(me, mem, turn, name):
    if me.get("throwing") or turn < me.get("next_throw_turn", 0):
        return None
    row = mem["lineups"].get(name)
    if row and holding_utility(me, row["kind"]) and name in me.get("lineups", ()):
        return [row["kind"], row["target"]]
    return None


def entry_flash(me, mem, turn, name):
    action = lineup(me, mem, turn, name)
    if action:
        row = mem["lineups"][name]
        mem["own_flash"] = (row["target"], turn + mem["throw_windup"] + row["travel_ticks"])
    return action


def buy_support(obs, mem):
    me = obs["me"]
    if mem["pistol"]:
        return None
    side = me["side"]
    party = (me, *obs["teammates"])
    prices = mem["prices"]
    rifle = prices["rifle"]
    smg = prices["smg"]
    recipients = {x["id"]: x for x in party if x["primary"] is None and x["cash"] < rifle + 350}
    for donor in sorted(party, key=lambda x: (-x["cash"], x["id"])):
        if not recipients:
            break
        wallet, gun = donor["cash"], donor["primary"]
        rank = donor["id"] % 5
        candidates = [x for x in recipients.values() if x["id"] != donor["id"]]
        if not candidates:
            continue
        can_upgrade = rank in (2, 3, 4) or (rank == 1 and mem.get("buy_mode") == "FULL")
        if gun == "smg" and can_upgrade and wallet >= rifle + 1150:
            targets = [x for x in candidates if x["cash"] < smg + 650]
            if targets:
                target = min(targets, key=lambda x: (x["cash"], x["id"]))
                if donor["id"] == me["id"]:
                    return ["give", target["id"], "smg"]
                del recipients[target["id"]]
                continue
        own = 0 if gun else rifle
        if not gun and rank == 4 and side and wallet >= 5750:
            own = prices["awp"]
        if wallet >= own + rifle + 1550:
            target = min(candidates, key=lambda x: (x["cash"], x["id"]))
            if donor["id"] == me["id"]:
                return ["buy_for", target["id"], "rifle"]
            del recipients[target["id"]]
    return None


def limit_spend(obs, mem):
    me = obs["me"]
    if me["side"] or mem["pistol"] or me["primary"]:
        return me["cash"]
    match = obs.get("match", {})
    length = match.get("half_length", 12)
    current = match.get("round", 1)
    score = match.get("score", [0, 0])
    if current % length == 0 or max(score) >= match.get("target_score", 13) - 1:
        return me["cash"]
    party = (me, *obs["teammates"])
    force_min = mem["prices"]["smg"] + 650
    armed = sum(bool(x["primary"] or x["cash"] >= force_min) for x in party)
    if armed >= 3:
        return me["cash"]
    loss_money = min(3400, 1400 + 500 * obs.get("loss_streak", 1))
    reserve = max(500, mem["prices"]["rifle"] + 650 - loss_money)
    return max(0, min(850, me["cash"] - reserve))


def init_ct_memory(obs, mem):
    match = obs.get("match", {})
    if match.get("mode") != "pro":
        return
    notes = mem.setdefault("match_memory", {})
    previous = match.get("previous")
    last = notes.get("ct_b_round")
    losses = notes.get("ct_b_forward_losses", 0)
    pressure_losses = notes.get("ct_b_pressure_losses", 0)
    if previous and last and last["round"] == previous["round"]:
        won = previous["winner"] == match["team"]
        if last["forward_death"] and not won:
            losses = min(3, losses + 1)
        elif last["pressure"] and won:
            losses = max(0, losses - 1)
        pressure_losses = min(6, pressure_losses + 1) if last["pressure"] and not won else 0
        notes["ct_b_forward_losses"] = losses
        notes["ct_b_pressure_losses"] = pressure_losses
    if not obs["me"]["side"]:
        return
    current = {"round": match["round"], "forward_death": False, "pressure": False}
    notes["ct_b_round"] = current
    mem["ct_b_round"] = current
    mem["ct_b_deep"] = losses >= 2 or pressure_losses >= 6


def remember_ct_pressure(obs, mem, target=None):
    current = mem.get("ct_b_round")
    if current is None:
        return
    me = obs["me"]
    x, y = me["pos"]
    if not me["hp"] and obs["turn"] < BUY_TICKS + 130 and 594 < x < 766 and 233 < y < 366:
        current["forward_death"] = True
        current["pressure"] = True
    if obs["site"]:
        current["pressure"] = obs["site"] == "B"
    elif (target and banana_guard(target["node"])) or any(
        banana_guard(step["node"]) for step in obs["footsteps"]
    ):
        current["pressure"] = True


def buy(obs, mem):
    me, turn = obs["me"], obs["turn"]
    side, rank, cash = me["side"], me["id"] % 5, me["cash"]
    if turn == 0:
        board = obs["board"]
        mem["lineups"] = board["utility"]["lineups"]
        mem["timing"] = board["timing"]
        mem["throw_windup"] = board["utility"]["windup_ticks"]
        mem["prices"] = board["side_prices"]["CT" if side else "T"]
        mem["attack"] = "B"
        mem["defense"] = "212"
        mem["seen"] = {}
        mem["sight_radio"] = {}
        mem["enemy_down"] = set()
        party = (me, *obs["teammates"])
        mem["pistol"] = all(x["cash"] == 800 and x["primary"] is None for x in party)
        rifle_budget = mem["prices"]["rifle"] + mem["prices"]["armor"]
        mem["can_cover_captain"] = (
            not side and not me["primary"]
            and sum(x["primary"] in ("rifle", "awp") or x["cash"] >= rifle_budget for x in party) >= 4
            and buy_support(obs, mem) == ["buy_for", obs["captain_id"], "rifle"]
        )
        init_ct_memory(obs, mem)
        return {}
    mode = mem.get("buy_mode")
    if mode == "ECO":
        if not mem["can_cover_captain"]:
            return {}
        mode = "FULL"
    if turn == 1 and not side:
        return {}
    if turn == 2 and not side and mode in ("FULL", "FORCE"):
        support = buy_support(obs, mem)
        return {"action": support} if support else {}
    if turn == 3 and not side and mode == "FULL" and me["primary"] == "smg":
        prices = mem["prices"]
        equipment = sum(prices[item] for item in ("smoke", "flash") if not me[item])
        if me["armor"] < 100:
            equipment += prices["armor"]
        if cash >= prices["rifle"] + equipment:
            return {"action": ["buy", "rifle"]}
    if turn == (1 if side else 6):
        prices = mem["prices"]
        cash = me["cash"] if mode in ("FULL", "FORCE", "PISTOL") else limit_spend(obs, mem)
        plan = []
        gun = me["primary"]
        own_armor = me["armor"]
        pistol_buy = mem["pistol"] or mode == "PISTOL"
        if not gun and not pistol_buy:
            armor_cost = 0 if own_armor >= 52 else prices["armor"]
            util_cost = (0 if me["smoke"] else prices["smoke"]) + (0 if me["flash"] else prices["flash"])
            can_trade_with_rifle = not side and cash >= prices["rifle"] + armor_cost + util_cost
            if mode == "FORCE" and not can_trade_with_rifle and cash >= prices["smg"] + armor_cost:
                gun = "smg"
            elif ((side and rank == 4) or (not side and rank == 3 and mem["attack"] == "A")) and cash >= 5750:
                gun = "awp"
            elif cash >= prices["rifle"] + ((400 if own_armor else 650) if side else (0 if own_armor >= 52 else 650)):
                gun = "rifle"
            elif not side and rank >= 2 and cash >= prices["rifle"] + 200:
                gun = "rifle"
            elif cash >= prices["smg"] + (0 if own_armor else 550):
                gun = "smg"
            else:
                gun = None
            if gun:
                plan.append(gun)
                cash -= prices[gun]
        if not side and rank == 4 and mem["attack"] == "A" and gun and not me["smoke"] and cash >= 300:
            plan.append("smoke")
            cash -= 300
        nade_kinds = ("smoke", "fire", "he", "flash")
        nades = sum(int(me.get(kind, 0)) for kind in nade_kinds) + int("smoke" in plan)
        if not side and gun and mem["attack"] == "B" and not pistol_buy:
            armor_reserve = prices["armor"] if own_armor < 52 else 0
            for item in ("smoke", "flash"):
                if nades < 4 and not me[item] and cash >= armor_reserve + prices[item]:
                    plan.append(item)
                    cash -= prices[item]
                    nades += 1
        if not pistol_buy and cash >= 1000 and not me["helmet"] and own_armor < 100:
            plan.append("helmet")
            cash -= 1000
        elif cash >= 650 and own_armor < 85:
            plan.append("armor")
            cash -= 650
        elif cash >= 350 and not me["helmet"] and own_armor == 100:
            plan.append("helmet")
            cash -= 350
        elif cash >= 650 and own_armor < 100 and me["helmet"]:
            plan.append("armor")
            cash -= 650
        if not pistol_buy and not me["primary"] and not plan and me["secondary"] == "pistol" and cash >= 700:
            plan.append("deagle")
            cash -= 700
        if pistol_buy:
            util = ()
        elif side:
            util = (
                ("he", "fire", "smoke", "flash", "defuse_kit"),
                ("fire", "smoke", "flash", "he", "defuse_kit"),
                ("smoke", "defuse_kit", "fire", "he", "flash"),
                ("fire", "defuse_kit", "smoke", "he", "flash"),
                ("smoke", "he", "flash", "fire", "defuse_kit"),
            )[rank]
        elif mem["attack"] == "B":
            util = (
                ("fire", "he", "flash", "smoke"),
                ("smoke", "flash", "fire", "he"),
                ("smoke", "fire", "flash", "he"),
                ("flash", "fire", "he", "smoke"),
                ("he", "fire", "flash", "smoke"),
            )[rank]
        else:
            util = (
                ("smoke", "flash", "fire", "he"),
                ("flash", "smoke", "fire", "he"),
                ("fire", "smoke", "flash", "he"),
                ("smoke", "fire", "flash", "he"),
                ("smoke", "he", "fire", "flash"),
            )[rank]
        for item in util:
            if item not in plan and not me.get(item) and cash >= prices[item] and (item == "defuse_kit" or nades < 4):
                plan.append(item)
                cash -= prices[item]
                if item != "defuse_kit":
                    nades += 1
        if plan:
            return {"action": ["buy", *plan]}
    return {}


def best_target(obs, mem):
    me, turn = obs["me"], obs["turn"]
    pos = me["pos"]
    target = None
    best = -1e9
    for c in obs["contacts"]:
        if c["side"] == me["side"]:
            continue
        d = dist(pos, c["pos"])
        angle = off_angle(me["yaw"], yaw_to(pos, c["pos"]))
        val = c.get("hit_pct", 0) * 1.5 + min(100, c.get("exposure", 100)) / 13
        val += max(0, 100 - d) / 5 - angle * 0.16
        val += 6 if c["id"] == mem.get("target") else 0
        val += 8 if c.get("has_c4") else 0
        if c.get("source") == "defuse_sound":
            val += 8
        else:
            mem["seen"][c["id"]] = (turn, c["node"])
        blocker = c.get("blocked_by")
        if blocker is not None and blocker // 5 == me["side"]:
            val -= 120
        if val > best:
            target, best = c, val
    return target


def combat(obs, mem, target):
    me, turn = obs["me"], obs["turn"]
    if not target or turn < me.get("blind_until", 0):
        return None
    gun, ammo, reserve = me["gun"], me["ammo"], me["reserve"]
    aim = yaw_to(me["pos"], target["pos"])
    blocker = target.get("blocked_by")
    if blocker is not None and blocker // 5 == me["side"]:
        return None
    mem["target"] = target["id"]
    mem["track"] = (turn, target["node"], aim)
    if me.get("knife") or (gun != me["primary"] and me["primary"] and ammo.get(me["primary"], 0)
                           and (not ammo.get(gun, 0) or dist(me["pos"], target["pos"]) > 100)):
        return ["switch"] if awake(me, turn) else ["look", aim]
    if not ammo.get(gun, 0):
        opposite = me["secondary"] if gun == me["primary"] else me["primary"]
        if opposite and ammo.get(opposite, 0) and awake(me, turn):
            return ["switch"]
        if reserve.get(gun, 0) and awake(me, turn):
            return ["reload"]
        return ["look", aim]
    if not awake(me, turn) or me.get("reload_at", 0) > turn:
        return ["look", aim]
    return ["shoot", target["id"]]


def ct_banana_utility(obs, mem, rank, elapsed):
    me, turn = obs["me"], obs["turn"]
    if not 39 <= elapsed <= 153 or turn < me.get("next_throw_turn", 0):
        return None
    if turn - mem.get("ct_nade_attempt", -50) < 6:
        return None
    approaching = [c for c in obs["footsteps"] if area(c["node"]) in ("N", "B")]
    if rank == 0 and at(me, B_ANGLE, 13):
        if me["fire"] and elapsed <= 76:
            act = ["fire", BANANA_EDGE]
        elif me["he"] and elapsed >= 50 and (elapsed <= 72 or approaching):
            act = ["he", BANANA_HE]
        elif me["flash"] and elapsed >= 67 and approaching:
            act = ["flash", BANANA_POP]
            mem["turn_flash_away"] = turn + 14
        else:
            act = None
        if act:
            mem["ct_nade_attempt"] = turn
            return act
    if rank == 1 and at(me, SAND, 19):
        if me["smoke"] and 43 <= elapsed <= 64:
            mem["ct_nade_attempt"] = turn
            return ["smoke", BOTTOM_B, "exact"]
        if me["fire"] and elapsed <= 92 and (elapsed <= 72 or approaching):
            mem["ct_nade_attempt"] = turn
            return ["fire", BANANA_FIRE]
        if me["he"] and elapsed >= 61 and approaching:
            mem["ct_nade_attempt"] = turn
            return ["he", BANANA_FIRE]
    if rank == 3 and 70 < elapsed < 145:
        if any(area(c["node"]) == "A" for c in obs["footsteps"]):
            return lineup(me, mem, turn, "CT_SHORT_FLASH")
    return None


def fire_cover(obs):
    me = obs["me"]
    zones = [XY[z["node"]] for z in me["zones"] if z.get("kind") == "fire"]
    if not zones:
        return None
    loc = me["pos"]
    if me["side"]:
        if area(me["node"]) in ("N", "B"):
            choices = (B_ANGLE, DOOR, FIRST, CT_B, COFFINS)
        else:
            choices = (GRAVE, PIT_LIP, A_BACK, MOTO, FRONT)
    elif area(me["node"]) in ("N", "B"):
        if loc[1] >= 430:
            choices = (B_FLASH_STAGE, BOTTOM_B, 6099, 3229, 3137)
        else:
            choices = (BOTTOM_B, BENCH, HALF, TOP_B, DOOR)
    else:
        choices = (LANE, HAY, PIT_LIP, FRONT, A_BACK)
    clear = [(dist(loc, XY[node]), node) for node in choices
             if all(dist(XY[node], z) > 39 for z in zones)]
    if clear:
        return move(min(clear)[1])
    return None


def assign_b_retake(obs, mem):
    me = obs["me"]
    party = (me, *obs["teammates"])
    left = obs["fuse"] - obs["turn"]
    candidates = [x for x in party if x["id"] >= 7 and dist(x["pos"], XY[B]) > 100]
    mem["ruins_retake"] = -1
    if len(party) >= 3 and len(candidates) >= 2 and left >= 130:
        costs = routing(RUINS)[1]
        distance, owner = min((costs.get(x["node"], 10000), x["id"]) for x in candidates)
        if distance / 8 + 73 < left:
            mem["ruins_retake"] = owner


def b_retake_route(obs, mem):
    me = obs["me"]
    if mem.get("ruins_retake") != me["id"]:
        return None
    if obs["fuse"] - obs["turn"] <= 68 or len(obs["teammates"]) < 2:
        return move(B, DOOR)
    if not mem.get("through_ruins"):
        if at(me, RUINS, 17):
            mem["through_ruins"] = True
        else:
            return move(RUINS, COFFINS) if dist(me["pos"], XY[RUINS]) < 105 else move(RUINS)
    coffins_floor = 4962
    if not mem.get("through_coffins"):
        if at(me, coffins_floor, 14):
            mem["through_coffins"] = True
        else:
            return move(coffins_floor, B)
    return move(B, DOOR)


def save_primary(obs, mem):
    me = obs["me"]
    if not me["primary"] or obs["teammates"]:
        return None
    site = obs["site"]
    timing_key = "kit_defuse_ticks" if me["defuse_kit"] else "defuse_ticks"
    required = mem["timing"][timing_key]
    if me.get("use_site") == site:
        required -= me.get("progress", 0)
    if obs["fuse"] - obs["turn"] >= required:
        return None
    site_node = A if site == "A" else B
    if dist(me["pos"], XY[site_node]) >= 178:
        return ["hold", site_node]
    exit_node = mem.get("save_exit")
    if exit_node is None:
        exits = (LONG, ALT) if site == "A" else (SAND, RUINS)
        exit_node = min(exits, key=lambda node: routing(node)[1].get(me["node"], 10000))
        mem["save_exit"] = exit_node
    return move(exit_node)


def defenders(obs, mem, target, elapsed):
    me, turn = obs["me"], obs["turn"]
    rank = me["id"] - 5
    planted = obs["site"]
    a_count = sum(1 for tick, node in mem["seen"].values() if turn - tick < 60 and area(node) == "A")
    b_count = sum(1 for tick, node in mem["seen"].values() if turn - tick < 55 and area(node) == "B")
    intel_site = mem.get("ct_rotate")
    if a_count >= 2:
        intel_site = ("A", turn)
    elif b_count >= 2:
        intel_site = ("B", turn)
    if intel_site and turn - intel_site[1] > 95:
        intel_site = None
    if planted:
        if me.get("use_site") == planted:
            urgent = obs["fuse"] - turn <= (29 if me["defuse_kit"] else 55)
            if not target or urgent or me.get("progress", 0) >= 6:
                return ["use"]
        if planted == "A":
            if rank % 2 and dist(me["pos"], XY[A]) > 50:
                return move(A, PIT)
            return move(A, LANE)
        from_ruins = b_retake_route(obs, mem)
        if from_ruins:
            return from_ruins
        if rank >= 2 and dist(me["pos"], XY[B]) > 125:
            if not at(me, CT_B, 27):
                return move(CT_B)
        return move(B, COFFINS if rank < 2 else DOOR)
    flash_time = mem.get("turn_flash_away", -20)
    if flash_time - 3 <= turn <= flash_time:
        return ["hold", DOOR]
    if rank == 1 and mem.get("ct_b_deep") and mem["defense"] == "212":
        return to_hold(me, COFFINS, DOOR)
    if rank in (0, 1, 3) and not mem["pistol"]:
        thrown = ct_banana_utility(obs, mem, rank, elapsed)
        if thrown:
            return thrown
    b_open = rank < 2
    if intel_site and intel_site[0] == "B" and rank in (2, 4):
        if rank == 2:
            return to_hold(me, CT_B, DOOR)
        return to_hold(me, COFFINS, DOOR)
    if intel_site and intel_site[0] == "A" and rank == 0:
        return to_hold(me, MOTO, FRONT)
    b_pressure = mem.get("b_pressure", -100)
    if rank == 4 and elapsed >= 67 and turn - b_pressure < 56:
        return to_hold(me, 7369, CT_B)

    if b_open:
        if rank == 1 and mem["defense"] == "4B":
            return to_hold(me, SECOND_TOP, DOOR)
        if mem["pistol"]:
            if rank == 0:
                return to_hold(me, SECOND_TOP, 7207)
            return to_hold(me, COFFINS, DOOR)
        if rank == 0:
            if elapsed < 80:
                return to_hold(me, B_ANGLE, CAR)
            if elapsed < 145:
                return to_hold(me, B_ANGLE, HALF)
            return to_hold(me, FIRST, DOOR)
        if elapsed < 75:
            return to_hold(me, SAND, LOGS, 5)
        return to_hold(me, COFFINS, DOOR)
    if rank == 2:
        return to_hold(me, BACK_BOX, LANE)
    if rank == 3:
        if not mem.get("pit_route"):
            if at(me, LIBRARY, 9) or elapsed > 38:
                mem["pit_route"] = True
            else:
                return to_hold(me, LIBRARY, SHORT)
        return to_hold(me, PIT, LANE)
    if elapsed < 185:
        return to_hold(me, BRACKET, MID_PEEK)
    return to_hold(me, SHORT, MID)


def step_route(me, mem, name, path):
    index = mem.get(name, 0)
    while index + 1 < len(path):
        goal = path[index][0]
        if not at(me, goal, 6):
            break
        index += 1
    mem[name] = index
    return index


def attack_a(obs, mem, rank, elapsed):
    me, turn = obs["me"], obs["turn"]
    if rank < 2:
        path = ((STAIRS, None), (HALL, APPS), (APPS, BALCONY),
                (BALCONY, BACK_BOX), (HAY, PIT), (PIT_LIP if rank == 0 else A_BACK, LANE))
        idx = step_route(me, mem, "a_route", path)
        goal, aim = path[idx]
        mid = [x for x in obs["teammates"] if x["id"] >= 2]
        mid_ready = not mid or any(x["pos"][0] > 880 and 630 < x["pos"][1] < 735 for x in mid)
        can_exit = mem.get("go") == "A" or (elapsed >= 100 and (mid_ready or elapsed >= 131))
        if idx in (2, 3):
            if rank == 1 and elapsed >= 80 and (mid_ready or can_exit) and not mem.get("a_flash_at"):
                action = entry_flash(me, mem, turn, "APPS_FLASH")
                if action:
                    mem["a_flash_at"] = turn
                    return action
            if not can_exit:
                return to_hold(me, APPS, BALCONY, 5)
        if idx >= 4 and me["has_c4"]:
            return plant_route(obs, mem, "A")
        return to_hold(me, goal, aim if aim is not None else goal)
    post = (A_BACK, MOTO, PIT)[rank - 2]
    end_aim = (PIT, LIBRARY, PIT)[rank - 2]
    path = ((LOW, BRACKET), ((5912, MID, 5923)[rank - 2], BRACKET),
            (A_SHORT_APPROACH[rank - 2], BRACKET), (SHORT, FRONT), (LANE, PIT), (post, end_aim))
    idx = step_route(me, mem, "a_route", path)
    goal, aim = path[idx]
    if rank == 4 and 33 <= elapsed <= 47 and me["smoke"] and turn >= me.get("next_throw_turn", 0):
        return ["smoke", A_MID_SCREEN, "exact"]
    if rank == 3 and 52 <= elapsed <= 90:
        a = lineup(me, mem, turn, "MID_LONG_SMOKE")
        if a:
            return a
    if rank == 2 and 77 <= elapsed <= 145:
        a = lineup(me, mem, turn, "A_PIT_FIRE")
        if a:
            return a
    if idx >= 3 and me["has_c4"]:
        if idx >= 4 or dist(me["pos"], XY[A]) < 117:
            return plant_route(obs, mem, "A")
    if idx == 4 and elapsed < 99:
        return ["hold", PIT]
    if idx == 0 and me["pos"][0] >= 420:
        return move(goal, aim)
    return to_hold(me, goal, aim)


def attack_b_support(obs, mem, elapsed):
    me, turn = obs["me"], obs["turn"]
    captain = next((x for x in obs["teammates"] if x["id"] == obs["captain_id"]), None)
    go = mem.get("go") == "B"
    if turn < 111 and me["pos"][1] >= 423:
        if me["in_fire"]:
            return fire_cover(obs) or move(B_GRENADE_COVER, B_BEND_PEEK)
        stage_fire = any(
            z.get("kind") == "fire" and z["until"] > turn + 4 and
            dist(XY[z["node"]], XY[B_FLASH_STAGE]) < 36
            for z in me.get("zones", ())
        )
        if stage_fire:
            return to_hold(me, B_GRENADE_COVER, B_BEND_PEEK)
    flash_name = "T_STONE_POP_FLASH"
    flash_pending = me["flash"] and not mem.get("b_flash_at") and not mem.get("b_staged")
    if flash_pending and elapsed < 106:
        commanded = 0 <= turn - mem.get("captain_flash", -100) <= 28
        if commanded or go or 76 <= elapsed <= 90:
            flash = entry_flash(me, mem, turn, flash_name)
            if flash:
                mem["b_flash_at"] = turn
                return flash
    if not go and turn < 100:
        if flash_pending and flash_name not in me.get("lineups", ()):
            return move(B_FLASH_STAGE, B_BEND_PEEK)
        return to_hold(me, B_FLASH_STAGE, B_BEND_PEEK, 4)
    if not mem.get("b_staged"):
        if at(me, B_SUPPORT_STAGE, 6):
            mem["b_staged"] = True
        elif not go and elapsed < 157:
            return to_hold(me, B_SUPPORT_STAGE, B_BEND_PEEK, 6)
        else:
            mem["b_staged"] = True
    if 85 <= elapsed <= 158 and (not go or me["pos"][1] > 345):
        smoke = lineup(me, mem, turn, "B_COFFINS_SMOKE")
        if smoke:
            return smoke
    captain_crossed = captain is not None and 580 < captain["pos"][0] < 805 and captain["pos"][1] < 334
    if not (go or captain_crossed or elapsed >= (160 if captain else 127) or mem.get("b_committed")):
        return to_hold(me, B_SUPPORT_STAGE, B_BEND_PEEK, 6)
    mem["b_committed"] = True
    path = ((BENCH, B_BEND_PEEK), (CAR, B_ANGLE), (DOOR, COFFINS), (FOUNTAIN, SECOND_TOP))
    idx = step_route(me, mem, "b_route", path)
    if idx >= 2 and me["has_c4"]:
        return plant_route(obs, mem, "B")
    goal, aim = path[idx]
    return to_hold(me, goal, aim)


def attack_b(obs, mem, rank, elapsed):
    if rank == 1:
        return attack_b_support(obs, mem, elapsed)
    me, turn = obs["me"], obs["turn"]
    if rank == 4 and not me["has_c4"] and 61 <= elapsed <= 164:
        rear = [c for c in obs["footsteps"] if c["pos"][1] > me["pos"][1] + 56
                and dist(me["pos"], c["pos"]) < 140]
        if rear:
            closest = min(rear, key=lambda c: dist(me["pos"], c["pos"]))
            return ["hold", closest["node"]]
    if rank == 0 and 26 <= elapsed <= 78:
        a = lineup(me, mem, turn, "BANANA_CAR_FIRE")
        if a:
            return a
    if rank in (1, 2) and 46 <= elapsed <= 105:
        a = lineup(me, mem, turn, "B_CT_SMOKE" if rank == 1 else "B_COFFINS_SMOKE")
        if a:
            return a
    if rank == 3 and 72 <= elapsed <= 99:
        a = lineup(me, mem, turn, "T_STONE_POP_FLASH")
        if a:
            return a
    path = (
        (B_STAGING[rank], CAR), (HALF if rank % 2 == 0 else BENCH, TOP_B),
        (CAR if rank % 2 else TOP_B, DOOR), (DOOR, FIRST),
        ((NEW, FOUNTAIN, 7956, FIRST, B_ANGLE)[rank], COFFINS),
    )
    idx = step_route(me, mem, "b_route", path)
    goal, aim = path[idx]
    if idx == 1 and elapsed < 67:
        return to_hold(me, B_STAGING[rank], CAR)
    if elapsed > 71 and 1 <= idx <= 2 and rank == 2:
        a = lineup(me, mem, turn, "B_FIRST_FIRE")
        if a:
            return a
    if idx >= 3 and me["has_c4"]:
        return plant_route(obs, mem, "B")
    return to_hold(me, goal, aim)


def plant_route(obs, mem, site):
    me = obs["me"]
    goals = (A, A_PLANT_LEFT, A_PLANT_RIGHT) if site == "A" else (B, B_PLANT_LEFT)
    aim = BACK_BOX if site == "A" else COFFINS
    node = me["node"]
    if me["use_site"]:
        return ["use"]
    old = mem.get("plant_location")
    delay = 0
    if old and old[0] == site and dist(old[1], me["pos"]) < 4:
        delay = old[2] + 1
    else:
        old = (site, me["pos"], 0)
    mem["plant_location"] = (site, old[1], delay)
    if site == "A" and node in (1419, 1432, 1436, 6836, 1435, 1429):
        if delay < 15:
            return move(A_RAMP_SIDE, aim)
        if delay < 30:
            return move(FRONT, aim)
    index = min(delay // 15, 2) % len(goals)
    return move(goals[index], aim)


def recovery(obs, mem):
    drop = obs["dropped_c4"]
    if drop is None:
        mem.pop("recover", None)
        return None
    me, turn = obs["me"], obs["turn"]
    old = mem.get("recover")
    party = (me, *obs["teammates"])
    alive = {x["id"] for x in party}
    if old is None or old[0] != drop or old[1] not in alive or old[2] <= turn:
        _, costs = routing(drop)
        if old and old[0] == drop and old[2] <= turn and len(party) > 1:
            alternatives = [x for x in party if x["id"] != old[1]]
        else:
            alternatives = party
        ranked = [(costs.get(x["node"], 3000 + dist(x["pos"], XY[drop])), x["id"]) for x in alternatives]
        distance, owner = min(ranked)
        old = (drop, owner, turn + min(110, max(27, round(distance / 8) + 22)))
        mem["recover"] = old
    if old[1] == me["id"]:
        return move(drop)
    if old[0] == drop and dist(me["pos"], XY[drop]) < 250:
        if site_at(XY[drop]) == "B":
            return to_hold(me, (3771, 6804, 6814, 3621, 1033)[me["id"]], TOP_B)
        return to_hold(me, (PIT_LIP, HAY, A_BACK, MOTO, LANE)[me["id"]], SHORT)
    return None


def avoid_contact_block(obs, mem, action):
    me = obs["me"]
    if action[0] not in ("move", "walk", "strafe") or not isinstance(action[1], int):
        mem.pop("blocked_path", None)
        return action
    goal = action[1]
    if not me.get("move_blocked"):
        mem.pop("blocked_path", None)
        return action
    old = mem.get("blocked_path")
    delay = old[2] + 1 if old and old[0] == goal and dist(old[1], me["pos"]) < 5 else 1
    mem["blocked_path"] = (goal, old[1] if delay > 1 else me["pos"], delay)
    if delay < 9 or dist(me["pos"], XY[goal]) < 4:
        return action
    if me["side"] and not obs["site"]:
        return action
    _, costs = routing(goal)
    pos = me["pos"]
    current = costs.get(me["node"], 1e4)
    close = [x["pos"] for x in obs["teammates"] if dist(x["pos"], pos) < 33]
    candidates = []
    for node in EDGES[me["node"]]:
        p = XY[node]
        if dist(p, pos) < 4 or abs(XYZ[node][2] - XYZ[me["node"]][2]) > 8:
            continue
        gap = min((dist(p, o) for o in close), default=24)
        if gap > 8:
            cost = costs.get(node, current + 40)
            candidates.append((cost - min(18, gap), node))
    if candidates:
        side = min(candidates)[1]
        return move(side, action[2] if len(action) > 2 else None)
    if delay in (9, 18, 27):
        lr = "left" if (me["id"] + delay // 9) % 2 else "right"
        return ["move", lr, 36]
    return action


# The third item identifies the entrance covered by each post-plant position.
POST_B = (
    (NEW, B_NEW_RETAKE_AIM, 0), (B_SIDE, B_SIDE_RETAKE_AIM, 1), (FIRST_TOP, RUINS, 1),
    (DOOR, B_CROSS_AIM, 1), (B_ANGLE, DOOR, 2), (7955, CT_B, 0),
)


def post_positions(obs, mem):
    me, turn, site = obs["me"], obs["turn"], obs["site"]
    party = sorted((me, *obs["teammates"]), key=lambda x: x["id"])
    ids = tuple(x["id"] for x in party)
    old = mem.get("formation")
    if old and (ids == old[0] or (len(ids) > 1 and turn - old[1] < 11)):
        goal, aim = old[2][me["id"]]
        taken = (not at(me, goal, 8) and turn - old[1] >= 13 and
                 any(dist(x["pos"], XY[goal]) < 12 for x in obs["teammates"]))
        if not taken:
            return goal, aim
    slots = POST_B
    costs = [routing(goal)[1] for goal, _, _ in slots]
    table = []
    for player in party:
        row = []
        for c, (goal, _, _) in zip(costs, slots):
            travel = c.get(player["node"], 250 + dist(player["pos"], XY[goal]))
            if old and old[2].get(player["id"], (None, None))[0] != goal:
                travel += 25
            if len(party) == 1:
                travel += max(0, dist(XY[goal], XY[B]) - 58) * 2
            if player["id"] == me["id"] and any(
                dist(other["pos"], XY[goal]) < 12 for other in obs["teammates"]
            ):
                travel += 90
            row.append(travel)
        table.append(row)
    best = None
    for choices in permutations(range(len(slots)), len(party)):
        coverage = {slots[j][2] for j in choices}
        risk = 160 if len(party) >= 2 and not {0, 1}.issubset(coverage) else 0
        if len(party) <= 3 and 2 in coverage:
            risk += 100
        travel = sum(table[i][j] for i, j in enumerate(choices))
        merit = (risk + travel, choices)
        if best is None or merit < best:
            best = merit
    setup = {
        player["id"]: slots[j][:2] for player, j in zip(party, best[1])
    }
    if len(party) == 1:
        setup[me["id"]] = (setup[me["id"]][0], A if site == "A" else B)
    mem["formation"] = (ids, turn, setup)
    return setup[me["id"]]


def attackers(obs, mem, elapsed):
    me = obs["me"]
    rank = me["id"]
    attack = mem["attack"]
    if rank == 1 and elapsed < 2:
        return ["hold", ALT if attack == "A" else BOTTOM_B]
    site_node = A if attack == "A" else B
    if obs["site"]:
        site_node = A if obs["site"] == "A" else B
        left = obs["fuse"] - obs["turn"]
        if left <= 22 and not obs.get("defuse_sounds") and dist(me["pos"], XY[site_node]) < 96:
            return move(LONG if obs["site"] == "A" else SAND)
        if obs["site"] == "A":
            goal, aim = (
                (PIT_LIP, A), (A_BACK, MOTO), (A_SIDE, SHORT), (FRONT, MOTO), (LANE, SHORT)
            )[rank]
            own_alive = len(obs["teammates"]) + 1
            can_cut = own_alive >= 4 and own_alive - (5 - len(mem["enemy_down"])) >= 2
            if rank == 3 and mem.setdefault("a_cut", can_cut) and own_alive >= 3 and left > 30:
                goal, aim = MOTO, ARCH
            if rank == 4 and own_alive >= 3:
                goal, aim = SHORT, BRACKET
            if own_alive <= 2 and rank in (0, 4):
                aim = A
        else:
            goal, aim = post_positions(obs, mem)
            planted_at = mem.setdefault("b_planted_at", obs["turn"])
            if goal == B_SIDE:
                hold = XY[B_SIDE]
                if not mem.get("b_side_wide"):
                    mem["b_side_wide"] = any(
                        x["pos"][1] > XY[B][1] + 12 and 34 < dist(x["pos"], hold) < 120 and
                        off_angle(x["yaw"], yaw_to(x["pos"], hold)) <= 9
                        for x in obs["teammates"]
                    )
                if mem["b_side_wide"]:
                    goal, aim = B_SIDE_WIDE, B_SIDE_WIDE_AIM
                if rank == 1 and obs["turn"] - planted_at < 10:
                    aim = SECOND_TOP
            down = mem.get("down_report")
            if rank == 1 and down and down[0] in (FIRST_TOP, SECOND_TOP) and obs["turn"] - down[1] < 18:
                aim = down[0]
        if obs.get("defuse_sounds"):
            return move(site_node, aim)
        act = to_hold(me, goal, aim)
        return defend_plant(obs, mem, act, aim)
    if me["has_c4"] and me.get("use_site"):
        return ["use"]
    pick = recovery(obs, mem)
    if pick:
        return pick
    if elapsed > 167 and me["has_c4"]:
        if elapsed > 362 and len(obs["teammates"]) < 2:
            _, a_cost = routing(A)
            _, b_cost = routing(B)
            if a_cost.get(me["node"], 1e4) + 195 < b_cost.get(me["node"], 1e4):
                attack = "A"
            elif b_cost.get(me["node"], 1e4) + 195 < a_cost.get(me["node"], 1e4):
                attack = "B"
        return plant_route(obs, mem, attack)
    if elapsed > 218:
        if attack == "A":
            goal, aim = (
                (PIT_LIP, LANE), (A_BACK, PIT), (LANE, MOTO), (MOTO, LIBRARY), (PIT, LANE)
            )[rank]
        else:
            goal, aim = (
                (NEW, COFFINS), (FOUNTAIN, CT_B), (7956, COFFINS), (FIRST, CT_B), (DOOR, CAR)
            )[rank]
        return to_hold(me, goal, aim)
    approach_time = elapsed if not mem.get("pivot_at") else obs["turn"] - mem["pivot_at"] + 18
    if attack == "A":
        return attack_a(obs, mem, rank, approach_time)
    return attack_b(obs, mem, rank, approach_time)


def defend_plant(obs, mem, action, default_aim):
    me, turn = obs["me"], obs["turn"]
    pos = me["pos"]
    for n, heard_at in mem.get("fresh_steps", ()):
        d = dist(pos, XY[n])
        if turn - heard_at < 7 and (d < 62 or (
            d < 130 and off_angle(yaw_to(pos, XY[n]), yaw_to(pos, XY[default_aim])) < 78
        )):
            if action[0] == "hold":
                return ["hold", n]
            if d < 74:
                return move(action[1], n)
    if action[0] != "hold":
        return action
    evidence = ((t, n) for i, (t, n) in mem["sight_radio"].items()
                if i not in mem["enemy_down"] and turn - t <= 22 and dist(pos, XY[n]) < 232
                and site_at(XY[n]) == obs["site"])
    latest = max(evidence, default=None)
    if latest:
        aim = latest[1]
        main_angle = yaw_to(pos, XY[default_aim])
        if len(obs["teammates"]) <= 2 or off_angle(main_angle, yaw_to(pos, XY[aim])) < 101:
            return ["hold", aim]
    return action


def banana_guard(node):
    x, y = XY[node]
    return x < 846 and y < 368 and (y < 255 or x > 625)


def set_attack(obs, mem, site):
    if mem["attack"] == site:
        return
    mem["attack"] = site
    if obs["phase"] == "live":
        mem["pivot_at"] = obs["turn"]
        for key in ("a_route", "b_route", "b_staged", "b_committed", "plant_location", "recover", "go"):
            mem.pop(key, None)


def heavy_b(obs, mem):
    me, turn = obs["me"], obs["turn"]
    if mem["attack"] != "B" or obs["site"] or mem.get("pivot_at"):
        return False
    if obs["dropped_c4"] is not None or not 78 <= turn - BUY_TICKS <= 167:
        return False
    alive = (*obs["teammates"], me) if me["hp"] else obs["teammates"]
    if len(alive) < 2 or sum(x["pos"][1] < 209 for x in alive) >= 2:
        return False
    guard = set()
    for source in (mem["seen"], mem["sight_radio"], mem.get("steps_seen", {})):
        guard.update(i for i, (t, n) in source.items() if turn - t < 44 and banana_guard(n))
    nearby = guard - mem["enemy_down"]
    return len(nearby) >= 3 or (len(guard) >= 3 and len(nearby) >= 1 and len(alive) <= 3)


def radio(obs, mem, target=None):
    me, turn = obs["me"], obs["turn"]
    captain_id = obs["captain_id"]
    captain_order = muse_switch = False
    for msg in obs["radio"]:
        txt = msg["text"].strip().upper()
        if msg["sender"] == captain_id:
            if txt in ("BUY FULL", "BUY FORCE", "BUY ECO", "BUY PISTOL"):
                mem["buy_mode"] = txt[4:]
            elif not me["side"] and txt in ("ATTACK A", "ATTACK B", "PLAN A", "PLAN B"):
                set_attack(obs, mem, txt[-1])
                captain_order = True
            elif not me["side"] and txt == f"FLASH {me['id']}":
                mem["captain_flash"] = turn
            elif not me["side"] and txt == "GO":
                mem["go"] = mem["attack"]
                captain_order = True
            elif not me["side"] and txt in ("SWITCH", "SWITCH A", "SWITCH B") and not obs["site"]:
                site = txt[-1] if txt != "SWITCH" else ("A" if mem["attack"] == "B" else "B")
                set_attack(obs, mem, site)
                captain_order = True
            elif not me["side"] and txt == "PIVOT A" and not obs["site"]:
                set_attack(obs, mem, "A")
                captain_order = True
            elif me["side"] and txt in ("DEF 212", "DEF 4B"):
                mem["defense"] = txt[4:]
            elif me["side"] and txt in ("ENEMY A", "ENEMY B"):
                mem["ct_rotate"] = (txt[-1], turn)
        elif msg["sender"] == 4 and txt == "SWITCH A":
            muse_switch = True
        fields = txt.split()
        if fields and fields[0] == "DOWN" and (
            len(fields) == 2 or (len(fields) == 4 and fields[2] == "ENEMY")
        ) and fields[-1].isdecimal():
            node = int(fields[-1])
            if 0 <= node < len(XY) and XY[node] is not None:
                mem["down_report"] = (node, turn)
        if len(fields) == 3 and fields[0] == "C" and all(x.isdecimal() for x in fields[1:]):
            enemy, node = map(int, fields[1:])
            if 0 <= enemy < 10 and enemy // 5 != me["side"] and 0 <= node < len(XY) and XY[node] is not None:
                mem["sight_radio"][enemy] = (turn - 1, node)
    if obs["phase"] != "live":
        return None
    if muse_switch and not captain_order and not me["side"] and turn >= 160 and not obs["site"]:
        alive = {mate["id"] for mate in obs["teammates"]}
        if captain_id not in alive and 4 in alive and len(alive) + bool(me["hp"]) <= 3:
            set_attack(obs, mem, "A")
    mem["enemy_down"].update(e["victim"] for e in obs["killfeed"] if e["victim"] // 5 != me["side"])
    if not me["side"] and obs["site"] and me["hp"]:
        mem["fresh_steps"] = [(c["node"], turn) for c in obs["footsteps"]]
    if turn < me.get("radio_ready", 0) or not obs["teammates"] or obs["post_round"]:
        return None
    if not me["hp"]:
        if mem.get("reported_down"):
            return None
        fresh = [(t, n) for i, (t, n) in mem["seen"].items()
                 if i not in mem["enemy_down"] and turn - t <= 8]
        node = max(fresh)[1] if fresh else me["node"]
        mem["reported_down"] = True
        return f"DOWN {node}"
    if obs["site"] or target or mem.get("reported_pressure", -100) + 60 > turn:
        return None
    if not me["side"]:
        if mem["attack"] == "B":
            steps = mem.setdefault("steps_seen", {})
            steps.update((c["id"], (turn, c["node"])) for c in obs["footsteps"])
            if heavy_b(obs, mem):
                mem["reported_pressure"] = turn
                return "ENEMY B"
        return None
    seen = mem["seen"]
    for key in ("B", "A"):
        regions = ("N", "B") if key == "B" else ("A",)
        ids = {i for i, (t, node) in seen.items() if turn - t < 24 and area(node) in regions}
        ids.update(c["id"] for c in obs["footsteps"] if area(c["node"]) in regions)
        if len(ids - mem["enemy_down"]) >= 2:
            mem["reported_pressure"] = turn
            mem["ct_rotate"] = (key, turn)
            return "ENEMY " + key
    return None


def post_round(obs, mem):
    me, done = obs["me"], obs["post_round"]
    if obs["site"] and me.get("in_fire"):
        return move(LONG if obs["site"] == "A" else SAND)
    current = GUN_VALUE[me["primary"]]
    if me["side"] and me["primary"] == "rifle" and me.get("primary_side", 1) == 1:
        current -= 0.3
    best = None
    for item in obs["ground_weapons"]:
        d = dist(me["pos"], item["pos"])
        value = GUN_VALUE.get(item["gun"], 0)
        if item["name"] == "AK-47" and me["side"]:
            value += 0.1
        if item["gun"] == "awp" and me["id"] % 5 != 4:
            value = 3.8
        if value > current and d < min(76, max(10, done["ticks_left"] * 8)):
            score = (value - current) * 10 - d * 0.08
            if best is None or score > best[0]:
                best = (score, item)
    if best:
        item = best[1]
        if item["in_reach"]:
            return ["pickup", item["id"]]
        return move(item["node"])
    return ["wait"]


def upgrade_smg(obs, mem):
    me, turn = obs["me"], obs["turn"]
    if me["side"] or me["primary"] != "smg" or me["has_c4"] or me["in_fire"]:
        return None
    if not awake(me, turn) or me.get("blind_until", 0) > turn or me.get("reload_at", 0) > turn:
        return None
    if turn - mem.get("track", (-100,))[0] < 9:
        return None
    friends = [x for x in obs["teammates"] if dist(x["pos"], me["pos"]) < 50]
    if not friends:
        return None
    rifles = [item for item in obs["ground_weapons"] if item["gun"] == "rifle" and item["in_reach"] and item["ammo"]]
    for rifle in sorted(rifles, key=lambda item: (item["name"] != "AK-47", -item["ammo"])):
        if any(not x.get("primary") and dist(x["pos"], rifle["pos"]) < 12 for x in friends):
            continue
        return ["pickup", rifle["id"]]
    return None


def service(obs, mem, target):
    me, t = obs["me"], obs["turn"]
    gun = me["gun"]
    if not awake(me, t) or me.get("reload_at", 0) > t:
        return None
    if gun != me["primary"] and me["primary"] and me["ammo"].get(me["primary"], 0):
        if not mem.get("track") or t - mem["track"][0] > 12:
            return ["switch"]
    reload_threshold = {"pistol": 3, "deagle": 2, "smg": 6, "rifle": 6, "awp": 1}.get(gun, 0)
    last_contact = mem.get("track")
    if (
        me["side"] and gun in ("pistol", "rifle") and at(me, COFFINS)
        and last_contact and t - last_contact[0] >= 15
        and not target and not obs["footsteps"] and not obs["site"]
    ):
        reload_threshold = 8 if gun == "pistol" else 12
    if me["ammo"].get(gun, 0) <= reload_threshold and me["reserve"].get(gun, 0):
        if not mem.get("track") or t - mem["track"][0] > 8 or me["ammo"].get(gun, 0) == 0:
            return ["reload"]
    return None


def watch_smoke_exit(me, action):
    if action[0] != "hold" or not me.get("smoke_cues"):
        return action
    node = min(me["smoke_cues"], key=lambda n: dist(me["pos"], XY[n]))
    if dist(me["pos"], XY[node]) < 153:
        course = yaw_to(me["pos"], XY[action[1]])
        if off_angle(course, yaw_to(me["pos"], XY[node])) < 46:
            return ["watch_exit", node]
    return action


def decide(obs, memory):
    me, turn = obs["me"], obs["turn"]
    if obs["phase"] == "buy":
        if turn:
            radio(obs, memory)
        return buy(obs, memory)
    elapsed = turn - BUY_TICKS
    if not me["hp"]:
        remember_ct_pressure(obs, memory)
        say = radio(obs, memory)
        return {"say": say} if say else {}
    if me["side"] and obs["site"] == "B" and "ruins_retake" not in memory:
        assign_b_retake(obs, memory)
    target = best_target(obs, memory)
    remember_ct_pressure(obs, memory, target)
    say = radio(obs, memory, target)
    act = None
    if obs["post_round"]:
        act = combat(obs, memory, target) or post_round(obs, memory)
    elif me.get("throwing"):
        act = ["wait"]
    else:
        use_site = me.get("use_site")
        if not me["side"] and use_site and me["has_c4"] and (
            me.get("progress", 0) > 5 or not target or elapsed > 515
        ):
            act = ["use"]
        elif me["side"] and obs["site"]:
            act = save_primary(obs, memory)
            if not act and use_site == obs["site"] and (
                me.get("progress", 0) or obs["fuse"] - turn <= (29 if me["defuse_kit"] else 54)
            ):
                act = ["use"]
        if not act:
            act = combat(obs, memory, target)
        if not act and "own_flash" in memory:
            node, blast = memory["own_flash"]
            if blast - 3 <= turn <= blast and dist(me["pos"], XY[node]) < 215:
                act = ["look", yaw_to(XY[node], me["pos"])]
        if not act and not target:
            act = upgrade_smg(obs, memory)
        if not act:
            act = service(obs, memory, target)
        if not act:
            if me["side"]:
                act = watch_smoke_exit(me, defenders(obs, memory, target, elapsed))
            else:
                act = watch_smoke_exit(me, attackers(obs, memory, elapsed))
    if not obs["post_round"]:
        if me.get("in_fire") and act[0] in ("hold", "look", "wait", "reload", "shoot"):
            if act[0] != "shoot" or me["hp"] <= 42:
                act = fire_cover(obs) or act
        act = avoid_contact_block(obs, memory, act)
    result = {"action": act}
    if say:
        result["say"] = say
    return result

# -*- coding: utf-8 -*-
"""Gemini 4 Carbon - CS2Sim Pro Inferno Player (v19.2 - Fixed 50..99 Armor Helmet Upgrade + Dropped-C4 Rescue + Switch A/B)"""

import math
import map_dust2 as M
import loadout as L
import utility_lineups as UL

XYZ = M.XYZ
XY = M.XY
EDGES = M.EDGES
SITES = M.SITES
SITE_A = SITES["A"]      # 1406
SITE_B = SITES["B"]      # 4547

# Verified Inferno tactical nodes
N_T_SPAWN = 6593
N_CT_SPAWN = 8177
N_ALT = 5309
N_STAIRS = 6172
N_HALL = 6330
N_APPS = 6731
N_BALCONY = 3872
N_HAY = 1509
N_MINI = 4020
N_PIT = 4334
N_PIT_HIDE = 7481
N_PIT_DEEP = 7505
N_PIT_PEEK = 7161
N_PIT_LIP = 4295
N_GRAVE = 1725
N_A_BACK = 1646
N_A_SIDE = 1432
N_A_FRONT = 6796
N_A_TUCK = 3797
N_A_EAST_TUCK = 1527
N_MOTO = 7390
N_MOTO_SMK_NODE = 7389
N_LIBRARY = 7521
N_ARCH = 7090
N_LONG = 3595
N_BRACKET = 3473
N_SHORT = 6370
N_QUAD = 6374
N_LANE = 3643
N_VIP = 657
N_BOILER = 5691
N_LOW_MID = 5559
N_PEEK_MID = 5550
N_SAFE_FLANK = 6194
N_T_RAMP_SAFE = 3159
N_BAN_STAGE_HI = 3229
N_BAN_STAGE_LO = 3137
N_MID = 5918
N_MID_WALL = 8595
N_BOTTOM_BAN = 908
N_LOGS = 3479
N_LOGS_EDGE = 1162
N_BENCH = 3621
N_BEND = 3667
N_HALF_WALL = 3771
N_LISTEN = 6823
N_SAND = 3841
N_CAR = 6906
N_TOP_BAN = 6970
N_B_ANGLE = 4029
N_B_DOOR = 1670
N_B_MOUTH = 7187
N_B_FLANK = 7191
N_FIRST = 7610
N_ORANGES = 4314
N_ORANGES_TUCK = 4318
N_NEWBOX = 7710
N_BSIDE = 7956
N_COFFINS = 4962
N_COFFINS_SMK_NODE = 2438
N_CT_B_ENTRY = 7885
N_CT_B_SMK_NODE = 7838
N_CT_MID_B = 2210
N_CHURCH = 2584

# Elevated box perches
N_A_BACK_TOP = 1609
N_A_STACK_TOP = 1588
N_A_CENTER_TOP = 1461
N_A_LOW_TOP = 1484
N_COFFINS_TOP = 2382
N_COFFINS_PEEK = 4947
N_FIRST_TOP = 1852
N_SECOND_TOP = 1843


def _best_lineup_src(name):
    row = UL.LINEUPS.get(name)
    if not row or not row.sources:
        return None
    srcs = list(row.sources)
    cx = sum(XYZ[s][0] for s in srcs) / len(srcs)
    cy = sum(XYZ[s][1] for s in srcs) / len(srcs)
    return min(srcs, key=lambda s: (XYZ[s][0] - cx) ** 2 + (XYZ[s][1] - cy) ** 2)


LU_SRC = {k: _best_lineup_src(k) for k in UL.LINEUPS}
GUN_RANK = {"awp": 5, "rifle": 4, "smg": 3, "deagle": 2, "pistol": 1, None: 0}


def _dist2d(a, b):
    pa, pb = XY[a], XY[b]
    return math.hypot(pa[0] - pb[0], pa[1] - pb[1])


def _pos_dist(p1, p2):
    return math.hypot(p1[0] - p2[0], p1[1] - p2[1])


def _angle_deg(p_from, p_to):
    return int(round(math.degrees(math.atan2(p_to[1] - p_from[1], p_to[0] - p_from[0])))) % 360


def _ang_diff(a, b):
    return abs((a - b + 180) % 360 - 180)


def _classify_zone(node):
    x, y, _ = M.world(XYZ[node])
    if y > 1650 and x < 950:
        return "B" if y > 2350 else "BAN"
    if y > 2200 and x >= 950:
        return "CT"
    if x > 1550 and y < 950:
        return "A"
    if x > 1550 and y >= 950:
        return "ARCH"
    if y < 50:
        return "APS"
    if x > 550 and y < 1250:
        return "MID"
    return "T"


def _team_slot(me_id, teammates):
    ids = sorted([me_id] + [t["id"] for t in teammates])
    return ids.index(me_id) if me_id in ids else (me_id % 5)


def _smoke_until_near(obs, target_node, tol=46.0):
    best = 0
    for z in obs["me"].get("zones", []):
        if z.get("kind") == "smoke" and _dist2d(z["node"], target_node) <= tol:
            best = max(best, int(z.get("until", 0)))
    return best


def _has_active_smoke_near(obs, target_node, tol=44.0):
    return _smoke_until_near(obs, target_node, tol) > obs["turn"] + 6


def _init_round_memory(obs, memory):
    me = obs["me"]
    side = me["side"]
    enemy_start = 5 if side == 0 else 0
    memory["initialized_round"] = True
    memory["slot"] = _team_slot(me["id"], obs.get("teammates", []))
    memory["enemy_alive"] = list(range(enemy_start, enemy_start + 5))
    memory["team_alive"] = sorted([me["id"]] + [t["id"] for t in obs.get("teammates", [])])
    memory["mate_last_node"] = {t["id"]: t["node"] for t in obs.get("teammates", [])}
    memory["sightings"] = {}
    memory["zone_heat"] = {"A": 0, "B": 0, "BAN": 0, "MID": 0, "APS": 0, "ARCH": 0, "CT": 0, "T": 0}
    memory["zone_last_turn"] = {}
    memory["recent_threat_node"] = None
    memory["recent_threat_turn"] = -999
    memory["c4_seen_node"] = None
    memory["c4_seen_turn"] = -999
    memory["c4_zone"] = None
    memory["last_radio_key"] = ""
    memory["last_radio_turn"] = -99
    memory["reported_down"] = False
    memory["death_node"] = me["node"]
    memory["thrown_tags"] = {}
    memory["b_smoke_thrown"] = False
    memory["b_retreat_stage"] = 0
    memory["ban_smoke_until"] = 0
    memory["announced_ban_smk"] = 0
    memory["upper_ban_clear_turn"] = None
    memory["plant_observed_turn"] = None
    memory["recorded_opp_site"] = False
    memory["prev_pos"] = tuple(me["pos"])
    memory["was_moving"] = False
    memory["stuck_ticks"] = 0
    memory["unstuck_until"] = 0
    memory["unstuck_node"] = None
    memory["plan"] = "T_B_EXEC" if side == 0 else "CT_STD"
    memory["pivot_site"] = None
    memory["cap_buy"] = None
    memory["go_signal"] = False
    memory["go_turn"] = -999
    memory["switch_turn"] = None
    memory["dc4_ticks"] = 0
    memory["fire_hold_until"] = 0
    memory["my_post_dst"] = None
    memory["b_flash_throw_turn"] = -999

    match = obs.get("match") or {}
    cur_round = int(match.get("round", 1))
    half_len = int(match.get("half_length", 12))
    my_team = int(match.get("team", side))
    prev = match.get("previous")
    won_prev = bool(prev and prev.get("winner") == my_team)
    memory["is_pistol_round"] = (cur_round in (1, half_len + 1) and me["cash"] == 800 and me["primary"] is None)

    if match.get("mode") == "pro":
        mm = memory.setdefault("match_memory", {
            "t_idx": 0,
            "t_stats": {"T_B_EXEC": [0, 0], "T_A_SPLIT": [0, 0], "T_FAKE_B_A": [0, 0]},
            "ct_idx": 0,
            "ct_stats": {"CT_STD": [0, 0], "CT_HEAVY_B": [0, 0], "CT_DOUBLE_A": [0, 0]},
            "opp_a": 0,
            "opp_b": 0,
            "last_round": 0,
            "last_side": -1,
            "last_plan": "",
        })
        mm.setdefault("opp_a", 0)
        mm.setdefault("opp_b", 0)

        if prev and mm.get("last_round") == prev.get("round"):
            won = 1 if won_prev else 0
            lp = mm.get("last_plan", "")
            if mm.get("last_side") == 0 and lp in mm["t_stats"]:
                mm["t_stats"][lp][0] += won
                mm["t_stats"][lp][1] += 1
                if not won:
                    mm["t_idx"] = (int(mm.get("t_idx", 0)) + 1) % 3
            elif mm.get("last_side") == 1 and lp in mm["ct_stats"]:
                mm["ct_stats"][lp][0] += won
                mm["ct_stats"][lp][1] += 1
                if not won:
                    mm["ct_idx"] = (int(mm.get("ct_idx", 0)) + 1) % 2

        if me["id"] == obs.get("captain_id"):
            if side == 0:
                memory["plan"] = "T_B_EXEC"
            else:
                opp_a = int(mm.get("opp_a", 0))
                opp_b = int(mm.get("opp_b", 0))
                memory["plan"] = "CT_HEAVY_B" if (opp_b >= opp_a + 2 and opp_b >= 3) else "CT_STD"
        else:
            memory["plan"] = "T_B_EXEC" if side == 0 else "CT_STD" 

        mm["last_round"] = cur_round
        mm["last_side"] = side
        mm["last_plan"] = memory["plan"]


def _update_intel(obs, memory):
    turn = obs["turn"]
    me = obs["me"]
    side = me["side"]
    if me["hp"] > 0:
        memory["death_node"] = me["node"]
        p_now = tuple(me["pos"])
        p_old = memory.get("prev_pos", p_now)
        moved_d = _pos_dist(p_now, p_old)
        memory["prev_pos"] = p_now
        if obs["phase"] == "live" and memory.get("was_moving", False) and (me.get("move_blocked", False) or moved_d < 0.8):
            memory["stuck_ticks"] = memory.get("stuck_ticks", 0) + 1
        else:
            memory["stuck_ticks"] = 0
        memory["was_moving"] = False

    if obs.get("site") in ("A", "B"):
        if memory.get("plant_observed_turn") is None:
            memory["plant_observed_turn"] = turn
        # Record opponent site tendency in match_memory on CT side!
        if side == 1 and not memory.get("recorded_opp_site") and "match_memory" in memory:
            memory["recorded_opp_site"] = True
            k = "opp_a" if obs["site"] == "A" else "opp_b"
            memory["match_memory"][k] = int(memory["match_memory"].get(k, 0)) + 1

    prev_mate_nodes = dict(memory.get("mate_last_node", {}))
    for t in obs.get("teammates", []):
        memory["mate_last_node"][t["id"]] = t["node"]

    e_alive = memory["enemy_alive"]
    t_alive = memory["team_alive"]
    for ev in obs.get("killfeed", []):
        v = ev.get("victim")
        if v in e_alive:
            e_alive.remove(v)
            memory["sightings"].pop(v, None)
        if v in t_alive:
            t_alive.remove(v)
            dead_nd = prev_mate_nodes.get(v)
            if dead_nd is not None and v != me["id"]:
                zn = _classify_zone(dead_nd)
                # Cumulative increment on teammate deaths so 2 deaths on A/Mid ALWAYS triggers >=2 rotation!
                memory["zone_heat"][zn] = memory["zone_heat"].get(zn, 0) + 1
                memory["zone_last_turn"][zn] = turn
                memory["recent_threat_node"] = dead_nd
                memory["recent_threat_turn"] = turn

    cur_t = [t["id"] for t in obs.get("teammates", [])]
    if me["hp"] > 0:
        cur_t.append(me["id"])
    memory["team_alive"] = sorted(set(cur_t))

    if side == 0 and me["hp"] > 0:
        u_ban = _smoke_until_near(obs, N_BEND, tol=44.0)
        if u_ban > memory["ban_smoke_until"]:
            memory["ban_smoke_until"] = u_ban

        if memory.get("upper_ban_clear_turn") is None:
            vis_ban = any(
                c.get("side") != 0 and c.get("source") != "defuse_sound" and _classify_zone(c["node"]) == "BAN"
                for c in obs.get("contacts", [])
            )
            team_nodes = [me["node"]] + [t["node"] for t in obs.get("teammates", [])]
            if not vis_ban and any(_dist2d(nd, N_CAR) < 42.0 or _dist2d(nd, N_TOP_BAN) < 42.0 for nd in team_nodes):
                memory["upper_ban_clear_turn"] = turn

    cap_id = obs.get("captain_id")
    for msg in obs.get("radio", []):
        txt = (msg.get("text") or "").strip()
        up = txt.upper()
        sender = msg.get("sender")
        is_cap = (sender == cap_id)

        can_switch = is_cap or (
            side == 0
            and cap_id not in memory["team_alive"]
            and bool(memory["team_alive"])
            and sender == memory["team_alive"][0]
        )
        if can_switch and (up == "SWITCH" or up.startswith("SWITCH ")):
            parts_sw = up.split()
            want_a = (parts_sw[1] == "A") if len(parts_sw) > 1 else (memory.get("plan") == "T_B_EXEC")
            if want_a:
                memory["plan"] = "T_PIVOT_A" if (obs.get("phase") == "live" and turn > 30) else "T_A_SPLIT"
                memory["switch_turn"] = turn
            else:
                memory["plan"] = "T_B_EXEC"
                memory["switch_turn"] = None
            memory["pivot_site"] = None
            memory["go_signal"] = False
            continue

        if is_cap:
            if up.startswith("BUY "):
                bm = up.split()[1] if len(up.split()) > 1 else ""
                if bm == "FULL":
                    memory["cap_buy"] = "FULL"
                elif bm == "FORCE":
                    memory["cap_buy"] = "SMG_FORCE"
                elif bm == "ECO":
                    memory["cap_buy"] = "ECO"
                elif bm == "PISTOL":
                    memory["cap_buy"] = "PISTOL"
                continue
            if up in ("ATTACK B", "PLAN B", "PLAN:T_B_EXEC"):
                if memory.get("plan") != "T_B_EXEC" or memory.get("pivot_site") is not None:
                    memory["plan"] = "T_B_EXEC"
                    memory["pivot_site"] = None
                    memory["go_signal"] = False
                continue
            if up in ("ATTACK A", "PLAN A", "PLAN:T_A_SPLIT"):
                if memory.get("plan") != "T_A_SPLIT" or memory.get("pivot_site") is not None:
                    memory["plan"] = "T_A_SPLIT"
                    memory["pivot_site"] = None
                    memory["go_signal"] = False
                continue
            if up == "SWITCH" or up.startswith("SWITCH "):
                parts_sw = up.split()
                want_a = (parts_sw[1] == "A") if len(parts_sw) > 1 else (memory.get("plan") == "T_B_EXEC")
                if want_a:
                    memory["plan"] = "T_PIVOT_A" if (obs.get("phase") == "live" and turn > 30) else "T_A_SPLIT"
                    memory["switch_turn"] = turn
                else:
                    memory["plan"] = "T_B_EXEC"
                    memory["switch_turn"] = None
                memory["pivot_site"] = None
                memory["go_signal"] = False
                continue
            if up == "GO" or up.startswith("GO "):
                memory["go_signal"] = True
                memory["go_turn"] = turn
                continue
            if up.startswith("DEF "):
                if "4B" in up:
                    memory["plan"] = "CT_HEAVY_B"
                elif "212" in up:
                    memory["plan"] = "CT_STD"
                continue
            if txt.startswith("PLAN:"):
                memory["plan"] = txt.split(":", 1)[1]
                continue

        if up.startswith("PIVOT:") and is_cap:
            ps = up.split(":", 1)[1].strip()
            memory["plan"] = "T_A_SPLIT" if ps == "A" else "T_B_EXEC"
            memory["pivot_site"] = None
            memory["go_signal"] = False
        elif txt.startswith("SMK:"):
            memory["thrown_tags"][txt.split(":", 1)[1]] = True
        elif up.startswith("WAITB:") or up.startswith("WAIT B"):
            for tok in up.replace(":", " ").split():
                if tok.isdigit():
                    u = int(tok)
                    if turn < u <= turn + 250:
                        memory["ban_smoke_until"] = max(memory["ban_smoke_until"], u)
        elif up.startswith("ENEMY A") or up in ("ROTATE A", "HELP A"):
            memory["zone_heat"]["A"] = max(memory["zone_heat"].get("A", 0), 2)
            memory["zone_last_turn"]["A"] = turn
        elif up.startswith("ENEMY B") or up in ("ROTATE B", "HELP B"):
            memory["zone_heat"]["B"] = max(memory["zone_heat"].get("B", 0), 2)
            memory["zone_last_turn"]["B"] = turn
        elif txt.startswith("E:"):
            parts = txt.split(":")
            if len(parts) >= 5:
                zn = parts[1]
                try:
                    nd = int(parts[2])
                    cnt = int(parts[3])
                    hc4 = parts[4] == "1"
                except ValueError:
                    nd, cnt, hc4 = SITE_A, 1, False
                memory["zone_heat"][zn] = max(memory["zone_heat"].get(zn, 0), cnt)
                memory["zone_last_turn"][zn] = turn
                memory["recent_threat_node"] = nd
                memory["recent_threat_turn"] = turn
                if hc4:
                    memory["c4_seen_node"] = nd
                    memory["c4_seen_turn"] = turn
                    memory["c4_zone"] = zn
        elif up.startswith("DOWN"):
            toks = up.replace(":", " ").split()[1:]
            parsed_node = False
            for tok in toks:
                if tok.isdigit():
                    nd = int(tok)
                    if 0 <= nd < len(XYZ):
                        zn = _classify_zone(nd)
                        memory["zone_heat"][zn] = max(memory["zone_heat"].get(zn, 0), 1)
                        memory["zone_last_turn"][zn] = turn
                        memory["recent_threat_node"] = nd
                        memory["recent_threat_turn"] = turn
                        parsed_node = True
            if not parsed_node:
                for tok in toks:
                    if tok == "A":
                        memory["zone_heat"]["A"] = max(memory["zone_heat"].get("A", 0), 1)
                        memory["zone_last_turn"]["A"] = turn
                    elif tok == "B":
                        memory["zone_heat"]["B"] = max(memory["zone_heat"].get("B", 0), 1)
                        memory["zone_last_turn"]["B"] = turn
                    elif tok in ("M", "MID"):
                        memory["zone_heat"]["MID"] = max(memory["zone_heat"].get("MID", 0), 1)
                        memory["zone_last_turn"]["MID"] = turn

    if me["hp"] > 0:
        vis_enemies = [c for c in obs.get("contacts", []) if c.get("side") != side and c.get("source") != "defuse_sound"]
        for c in vis_enemies:
            eid = c["id"]
            cnd = c["node"]
            zn = _classify_zone(cnd)
            hc4 = bool(c.get("has_c4", False))
            memory["sightings"][eid] = {"node": cnd, "turn": turn, "zone": zn, "c4": hc4}
            memory["zone_last_turn"][zn] = turn
            memory["recent_threat_node"] = cnd
            memory["recent_threat_turn"] = turn
            if hc4:
                memory["c4_seen_node"] = cnd
                memory["c4_seen_turn"] = turn
                memory["c4_zone"] = zn
        if vis_enemies:
            by_z = {}
            for c in vis_enemies:
                z = _classify_zone(c["node"])
                by_z[z] = by_z.get(z, 0) + 1
            for z, cnt in by_z.items():
                memory["zone_heat"][z] = max(memory["zone_heat"].get(z, 0), cnt)

        for fs in obs.get("footsteps", []):
            fnd = fs.get("node")
            if isinstance(fnd, int):
                zn = _classify_zone(fnd)
                memory["zone_heat"][zn] = max(memory["zone_heat"].get(zn, 0), 1)
                memory["zone_last_turn"][zn] = turn
                memory["recent_threat_node"] = fnd
                memory["recent_threat_turn"] = turn

        if obs.get("dropped_c4") is not None and side == 1:
            dc4 = obs["dropped_c4"]
            memory["c4_seen_node"] = dc4
            memory["c4_seen_turn"] = turn
            memory["c4_zone"] = _classify_zone(dc4)

    for zn in list(memory["zone_heat"].keys()):
        if turn - memory["zone_last_turn"].get(zn, -999) > 85:
            memory["zone_heat"][zn] = 0


def _build_radio(obs, memory):
    turn = obs["turn"]
    me = obs["me"]
    memory.pop("pending_radio", None)
    if turn < me.get("radio_ready", 0):
        return None

    if obs["phase"] == "buy":
        if turn == 1 and me["id"] == obs.get("captain_id"):
            if me["side"] == 0:
                return "ATTACK A" if memory["plan"] == "T_A_SPLIT" else "ATTACK B"
            return "DEF 4B" if memory["plan"] == "CT_HEAVY_B" else "DEF 212"
        return None

    if me["hp"] <= 0:
        if not memory.get("reported_down"):
            memory["reported_down"] = True
            best_nd = None
            best_t = -999
            for _, info in memory["sightings"].items():
                if turn - info["turn"] <= 15 and info["turn"] > best_t:
                    best_t = info["turn"]
                    best_nd = info["node"]
            rep_nd = best_nd if best_nd is not None else memory.get("death_node", me["node"])
            return f"DOWN {rep_nd}"
        return None

    side = me["side"]
    vis_enemies = [c for c in obs.get("contacts", []) if c.get("side") != side and c.get("source") != "defuse_sound"]
    if vis_enemies and len(memory["team_alive"]) >= 2:
        hc4 = any(c.get("has_c4") for c in vis_enemies)
        lead = next((c for c in vis_enemies if c.get("has_c4")), vis_enemies[0])
        zn = _classify_zone(lead["node"])
        cnt = len(vis_enemies)
        call_txt = None
        if zn in ("B", "BAN"):
            call_txt = "ENEMY B"
        elif zn in ("A", "APS", "ARCH"):
            call_txt = "ENEMY A"
        elif zn == "MID" and (hc4 or cnt >= 2 or _dist2d(lead["node"], N_SHORT) < 145.0 or _dist2d(lead["node"], N_BOILER) < 135.0):
            call_txt = "ENEMY A"
        if call_txt and (call_txt != memory["last_radio_key"] or turn - memory["last_radio_turn"] >= 30):
            memory["last_radio_key"] = call_txt
            memory["last_radio_turn"] = turn
            return call_txt

    return None


def _buy_action(obs, memory):
    turn = obs["turn"]
    me = obs["me"]
    side = me["side"]
    slot = memory["slot"]
    cash = me["cash"]
    prices = L.SIDE_PRICES[side]
    match = obs.get("match") or {}
    rnd = int(match.get("round", 1))
    half_len = int(match.get("half_length", 12))
    scores = match.get("score", [0, 0])
    my_team = int(match.get("team", side))
    en_sc = scores[1 - my_team] if len(scores) == 2 else 0
    target_sc = int(match.get("target_score", 13))

    is_pistol = rnd in (1, half_len + 1) and cash == 800 and me["primary"] is None
    is_last_half_rnd = (rnd == half_len) or (rnd == 2 * half_len) or (rnd > 2 * half_len and (rnd - 2 * half_len) % 3 == 0)
    is_desperate = is_last_half_rnd or (en_sc >= target_sc - 1)
    primary_buy_turn = 0 if me["id"] == obs.get("captain_id") else 1

    if turn == primary_buy_turn:
        if is_pistol:
            if side == 0:
                if slot in (0, 2, 4):
                    return ["buy", "armor"]
                elif slot == 1:
                    return ["buy", "smoke", "flash", "flash"]
                else:
                    return ["buy", "smoke", "fire"]
            else:
                if slot in (0, 2, 3, 4):
                    return ["buy", "armor"]
                else:
                    return ["buy", "defuse_kit", "smoke"]

        mates = obs.get("teammates", [])
        all_units = [{"id": me["id"], "cash": cash, "primary": me["primary"]}] + [
            {"id": t["id"], "cash": t.get("cash", 0), "primary": t.get("primary")} for t in mates
        ]
        rifle_need = prices["rifle"] + prices["armor"]
        can_full_cnt = sum(1 for u in all_units if u["primary"] in ("rifle", "awp") or u["cash"] >= rifle_need)
        avg_cash = sum(u["cash"] + (2800 if u["primary"] in ("rifle", "awp") else 0) for u in all_units) / max(1, len(all_units))
        loss_streak = int(obs.get("loss_streak", 1))
        next_loss_bonus = min(3400, 1400 + 500 * loss_streak)

        prev = match.get("previous")
        won_prev = bool(prev and prev.get("winner") == my_team)

        cap_b = memory.get("cap_buy")
        rich_team_or_self = (can_full_cnt >= 3 and avg_cash >= (3400 if side == 0 else 3750)) or (cash >= (4800 if side == 0 else 5300))
        if is_desperate:
            memory["buy_tier"] = "FULL"
        elif cap_b in ("FULL", "SMG_FORCE", "ECO"):
            if cap_b == "FULL" and rnd in (2, half_len + 2) and won_prev:
                memory["buy_tier"] = "ANTI_ECO"
            elif cap_b in ("ECO", "SMG_FORCE") and rich_team_or_self and not (rnd in (2, half_len + 2) and not won_prev and cash < 3650):
                memory["buy_tier"] = "FULL"
            else:
                memory["buy_tier"] = cap_b
        elif rnd in (2, half_len + 2) and won_prev:
            memory["buy_tier"] = "ANTI_ECO"
        elif rnd in (2, half_len + 2) and not won_prev and can_full_cnt < 4:
            memory["buy_tier"] = "ECO"
        elif can_full_cnt >= 4 or avg_cash >= (3650 if side == 0 else 3950):
            memory["buy_tier"] = "FULL"
        elif can_full_cnt <= 2 and avg_cash < (2600 if side == 0 else 2950) and (avg_cash + next_loss_bonus >= (3350 if side == 0 else 3850)):
            memory["buy_tier"] = "ECO"
        else:
            memory["buy_tier"] = "SMG_FORCE"

        tier = memory["buy_tier"]
        items = []
        if tier == "ANTI_ECO":
            if not me["helmet"]:
                items.append("helmet")
            elif me["armor"] < 50:
                items.append("armor")
            if me["primary"] is None:
                items.extend(["rifle", "smg"])
            if not me["smoke"]:
                items.append("smoke")
            if side == 1 and not me["defuse_kit"] and slot in (0, 1, 2):
                items.append("defuse_kit")
            if me["flash"] < 1:
                items.append("flash")
            if not me["fire"]:
                items.append("fire")
            if not me["he"]:
                items.append("he")
            return ["buy"] + items[:9]

        if tier == "FULL":
            want_awp = (side == 1 and slot == 4 and me["primary"] is None and cash >= 6300)
            armor_need = 0 if me["armor"] > 50 else prices["armor"]
            smk_need = 0 if me["smoke"] else prices["smoke"]
            # On T side, slots 2 & 4 MUST guarantee team smokes (T_MID_SMOKE / B_COFFINS_SMOKE)!
            if side == 0 and slot in (2, 4) and me["primary"] is None and not me["smoke"] and (prices["rifle"] + armor_need <= cash < prices["rifle"] + armor_need + smk_need):
                return ["buy", "smg", "helmet", "armor", "smoke", "fire", "flash", "flash"]
            can_self_rifle = cash >= prices["rifle"] + armor_need
            if me["primary"] is None and can_self_rifle:
                if want_awp:
                    items.append("awp")
                items.append("rifle")
            if can_self_rifle or me["primary"] is not None:
                # Prioritize armor + smoke BEFORE helmet upgrade when cash < 4050 (fixes R16-R20 0-smoke T rounds!)
                helm_cost = 350 if me["armor"] == 100 else 1000
                gun_cost = prices["rifle"] if me["primary"] is None else 0
                if me["armor"] < 50:
                    if cash >= gun_cost + 1000 + smk_need:
                        items.append("helmet")
                    else:
                        items.append("armor")
                elif not me["helmet"] and cash >= gun_cost + helm_cost + smk_need + 200:
                    items.append("helmet")
            else:
                # Poor player in FULL buy: keep primary slot empty at turn 0 to receive turn 2/3 rifle drop!
                return None
            if not me["smoke"]:
                items.append("smoke")
            if side == 1 and not me["defuse_kit"] and slot in (0, 1, 2):
                items.append("defuse_kit")
            if not me["fire"] and (side == 0 or slot in (0, 1, 4)):
                items.append("fire")
            if me["flash"] < 1:
                items.append("flash")
            if not me["he"] and slot in (0, 1, 3):
                items.append("he")
            if side == 1 and not me["defuse_kit"]:
                items.append("defuse_kit")
            if not me["helmet"]:
                items.append("helmet")
            if not me["fire"]:
                items.append("fire")
            if me["flash"] < 2:
                items.append("flash")
            if items:
                return ["buy"] + items[:9]

        elif tier == "SMG_FORCE":
            want_helm = (cash >= prices["rifle"] + 1300) or (cash < prices["rifle"] + prices["armor"] and cash >= 2050)
            arm_need = (prices["helmet"] if want_helm else prices["armor"]) if me["armor"] < 50 else 0
            if me["armor"] < 50:
                items.append("helmet" if want_helm else "armor")
            if me["primary"] is None:
                if cash - arm_need >= prices["smg"]:
                    items.extend(["rifle", "smg"])
                else:
                    items.append("deagle")
            if not me["smoke"]:
                items.append("smoke")
            if side == 1 and not me["defuse_kit"] and slot in (1, 2):
                items.append("defuse_kit")
            if me["flash"] < 1:
                items.append("flash")
            if not me["fire"]:
                items.append("fire")
            if items:
                return ["buy"] + items[:8]

        else:  # ECO
            keep = 1650 if (side == 0 and loss_streak == 1) else (2050 if side == 0 else 2350)
            if me["primary"] is None and me["secondary"] == "pistol" and cash - prices["deagle"] >= keep:
                return ["buy", "deagle"]
            if not me["smoke"] and cash - prices["smoke"] >= keep + 300:
                return ["buy", "smoke"]
            return None

    if turn in (3, 4) and (memory.get("buy_tier") in ("FULL", "ANTI_ECO") or is_desperate):
        if me["primary"] in ("rifle", "awp") and cash >= prices["rifle"] + 250:
            mates = obs.get("teammates", [])
            needy = sorted(
                [t for t in mates if t.get("primary") is None],
                key=lambda x: x["id"]
            )
            donors = sorted(
                [{"id": me["id"], "cash": cash}] + [
                    {"id": t["id"], "cash": t.get("cash", 0)}
                    for t in mates
                    if t.get("primary") in ("rifle", "awp") and t.get("cash", 0) >= prices["rifle"] + 250
                ],
                key=lambda x: (-x["cash"], x["id"])
            )
            my_rk = next((i for i, d in enumerate(donors) if d["id"] == me["id"]), 99)
            if my_rk < len(needy):
                return ["buy_for", needy[my_rk]["id"], "rifle"]

    if turn == 5 and (memory.get("buy_tier") == "FULL" or is_desperate):
        items = []
        arm_need5 = prices["armor"] if me["armor"] < 50 else 0
        if me["armor"] < 50:
            items.append("armor")
        if me["primary"] is None:
            if cash - arm_need5 >= prices["smg"]:
                items.extend(["rifle", "smg"])
            else:
                items.append("deagle")
        if not me["smoke"]:
            items.append("smoke")
        if side == 1 and not me["defuse_kit"]:
            items.append("defuse_kit")
        if me["flash"] < 1:
            items.append("flash")
        if not me["fire"]:
            items.append("fire")
        if not me["helmet"] and cash >= 2500:
            items.append("helmet")
        if items and cash >= 200:
            return ["buy"] + items[:7]

    return None


def _escape_fire_node(obs, me_node):
    me = obs["me"]
    fire_nodes = [z["node"] for z in me.get("zones", []) if z.get("kind") == "fire" and z.get("until", 0) > obs["turn"]]
    visited = {me_node}
    q = [me_node]
    best = None
    best_score = -1e9
    for _ in range(8):
        nq = []
        for cur in q:
            for nb in EDGES[cur]:
                if nb in visited:
                    continue
                visited.add(nb)
                nq.append(nb)
                min_fd = min((_dist2d(nb, fn) for fn in fire_nodes), default=_dist2d(nb, me_node))
                if min_fd > 37.0:
                    return nb
                if min_fd > best_score:
                    best_score = min_fd
                    best = nb
        if not nq:
            break
        q = nq
    return best if best is not None else (EDGES[me_node][0] if EDGES[me_node] else me_node)


def _can_throw_now(obs):
    me = obs["me"]
    if me.get("knife", False) or me.get("throwing"):
        return False
    return obs["turn"] >= me.get("next_throw_turn", 0)


def _try_lineup(obs, memory, name, tag=None, announce=False, must_be_in_source=False):
    tkey = tag or name
    if memory["thrown_tags"].get(tkey):
        return None
    me = obs["me"]
    row = UL.LINEUPS.get(name)
    if not row:
        return None
    kind = row.kind
    has_item = (me.get("flash", 0) > 0) if kind == "flash" else bool(me.get(kind, False))
    if not has_item:
        return None
    if name in me.get("lineups", ()) or me["node"] in row.sources:
        if me.get("knife", False):
            return ["switch"]
        if _can_throw_now(obs):
            memory["thrown_tags"][tkey] = True
            if announce:
                memory["pending_radio"] = "SMK:" + tkey
            return [kind, row.target]
        return ["wait"]
    if must_be_in_source:
        return None
    src = LU_SRC.get(name)
    if src is not None:
        return _smart_move(obs, memory, src, row.target, allow_knife=False)
    return None


def _try_direct_smoke(obs, memory, target_node, tag, max_dist=360.0, announce=True):
    if memory["thrown_tags"].get(tag) or _has_active_smoke_near(obs, target_node):
        memory["thrown_tags"][tag] = True
        return None
    me = obs["me"]
    if not me.get("smoke"):
        return None
    if _dist2d(me["node"], target_node) <= max_dist:
        if me.get("knife", False):
            return ["switch"]
        if _can_throw_now(obs):
            memory["thrown_tags"][tag] = True
            if announce:
                memory["pending_radio"] = "SMK:" + tag
            return ["smoke", target_node, "exact"]
        return ["wait"]
    return None


def _try_direct_flash(obs, memory, target_node, tag, max_dist=180.0):
    tries = int(memory["thrown_tags"].get(tag, 0))
    if tries >= 2:
        return None
    me = obs["me"]
    cur_fl = int(me.get("flash", 0))
    if cur_fl <= 0:
        return None
    prev_fl = memory.get("_fl_before_" + tag)
    if prev_fl is not None and (cur_fl < prev_fl or me.get("throwing")):
        memory["thrown_tags"][tag] = 2
        return None
    if _dist2d(me["node"], target_node) <= max_dist:
        if me.get("knife", False):
            return ["switch"]
        if _can_throw_now(obs):
            memory["_fl_before_" + tag] = cur_fl
            memory["thrown_tags"][tag] = tries + 1
            if tag == "EXEC_B_SITE_FLASH":
                memory["b_flash_throw_turn"] = obs["turn"]
            return ["flash", target_node]
        return ["wait"]
    return None


def _smart_move(obs, memory, goal, preaim=None, walk=False, allow_knife=False):
    turn = obs["turn"]
    me = obs["me"]
    cur = me["node"]
    if cur == goal:
        if me.get("knife", False):
            return ["switch"]
        sc = me.get("smoke_cues", [])
        if sc:
            c0 = sc[0] if isinstance(sc[0], int) else sc[0].get("node")
            if isinstance(c0, int):
                return ["watch_exit", c0]
        if preaim is not None and preaim != cur:
            return ["hold", preaim]
        return ["wait"]

    if turn < memory.get("unstuck_until", 0):
        un = memory.get("unstuck_node")
        if un is not None and un != cur:
            memory["was_moving"] = True
            return ["move", un]
        return ["wait"]

    # Non-C4 player standing too close to unplanted bomb spot steps aside if a teammate is nearby trying to plant!
    if me["side"] == 0 and not me.get("has_c4") and obs.get("site") is None:
        if min(_dist2d(cur, SITE_A), _dist2d(cur, SITE_B)) < 18.0:
            if any(_pos_dist(me["pos"], t["pos"]) < 24.0 for t in obs.get("teammates", [])):
                esc_nd = N_A_BACK if _dist2d(cur, SITE_A) < _dist2d(cur, SITE_B) else N_BSIDE
                if cur != esc_nd:
                    memory["was_moving"] = True
                    return ["move", esc_nd]

    if memory.get("stuck_ticks", 0) >= 3:
        mates = obs.get("teammates", [])
        close_mates = [t for t in mates if _pos_dist(me["pos"], t["pos"]) < 18.0]
        memory["stuck_ticks"] = 0
        if close_mates and not me.get("has_c4") and (any(t["id"] < me["id"] for t in close_mates) or min(_dist2d(cur, SITE_A), _dist2d(cur, SITE_B)) < 35.0):
            best_nb = None
            best_d = -1.0
            for nb in EDGES[cur]:
                md = min(_pos_dist(XY[nb], t["pos"]) for t in close_mates)
                if md > best_d:
                    best_d = md
                    best_nb = nb
            memory["unstuck_until"] = turn + 3 + (me["id"] % 3)
            memory["unstuck_node"] = best_nb
            if best_nb is not None:
                memory["was_moving"] = True
                return ["move", best_nb]
            return ["wait"]

    d = _dist2d(cur, goal)
    memory["was_moving"] = True
    if me.get("knife", False):
        if not allow_knife or d < 100.0 or obs.get("footsteps"):
            return ["switch"]
        return ["move", goal]
    else:
        if allow_knife and not walk and d > 175.0 and not obs.get("footsteps"):
            return ["knife"]

    if walk:
        if preaim is not None and preaim != goal:
            return ["walk", goal, preaim]
        return ["walk", goal]
    if preaim is not None and preaim != goal and d < 215.0:
        return ["strafe", goal, preaim]
    return ["move", goal]


def _combat_override(obs, memory):
    turn = obs["turn"]
    me = obs["me"]
    side = me["side"]
    my_node = me["node"]
    mate_ids = {t["id"] for t in obs.get("teammates", [])}

    contacts = [c for c in obs.get("contacts", []) if c.get("side") != side]
    vis_enemies = [c for c in contacts if c.get("source") != "defuse_sound"]
    sound_targets = [c for c in contacts if c.get("source") == "defuse_sound"]

    if me.get("knife", False) and (vis_enemies or sound_targets or obs.get("footsteps")):
        return ["switch"]

    is_full_blind = turn < me.get("blind_until", 0)

    # 1. Shoot visible enemies
    if vis_enemies and not is_full_blind:
        gun = me["gun"]
        ammo = me.get("ammo", {}).get(gun, 0)
        if ammo <= 0:
            sec = me.get("secondary", "pistol")
            if gun != sec and me.get("ammo", {}).get(sec, 0) > 0:
                return ["switch"]
            return ["reload"]

        mates_Now = obs.get("teammates", [])
        def _safe_lane(c):
            if c.get("blocked_by") in mate_ids:
                return False
            de = _pos_dist(me["pos"], c["pos"])
            ae = _angle_deg(me["pos"], c["pos"])
            for tm in mates_Now:
                dm = _pos_dist(me["pos"], tm["pos"])
                if 1.0 < dm < min(de, 48.0) and _ang_diff(ae, _angle_deg(me["pos"], tm["pos"])) < 9:
                    return False
            return True
        clear_targets = [c for c in vis_enemies if _safe_lane(c)]
        if clear_targets:
            def _tprio(c):
                hpct = float(c.get("hit_pct", 0))
                exp = float(c.get("exposure", 50))
                dist = _pos_dist(me["pos"], c["pos"])
                c4_b = 18.0 if c.get("has_c4") else 0.0
                return hpct * 1.6 + exp * 0.35 + c4_b - dist * 0.08
            best = max(clear_targets, key=_tprio)
            return ["shoot", best["id"]]
        else:
            lead = vis_enemies[0]
            for nb in EDGES[my_node]:
                if all(t["node"] != nb for t in obs.get("teammates", [])):
                    return ["strafe", nb, lead["node"]]

    # 2. Escape fire
    if me.get("in_fire", False):
        sticking = False
        if me.get("progress", 0) > 0 and me.get("use_site"):
            rem = (16 - me["progress"]) if side == 0 else ((25 if me.get("defuse_kit") else 50) - me["progress"])
            if rem <= 8 and me["hp"] > 38:
                sticking = True
        if not sticking:
            memory["fire_hold_until"] = turn + 16
            esc = _escape_fire_node(obs, my_node)
            aim = vis_enemies[0]["node"] if vis_enemies else (SITE_B if _classify_zone(my_node) in ("B", "BAN") else SITE_A)
            return ["strafe", esc, aim]
    elif turn < memory.get("fire_hold_until", 0) and not vis_enemies and not sound_targets and me.get("progress", 0) == 0:
        hold_aim = SITE_B if _classify_zone(my_node) in ("B", "BAN") else SITE_A
        if my_node != hold_aim:
            return ["hold", hold_aim]

    # 3. T-side defuse sound spray through smoke OR peek bomb
    if side == 0 and obs.get("site") in ("A", "B") and not is_full_blind:
        gun = me["gun"]
        ammo = me.get("ammo", {}).get(gun, 0)
        clear_snd = [c for c in sound_targets if c.get("blocked_by") not in mate_ids]
        if clear_snd:
            if ammo <= 0:
                sec = me.get("secondary", "pistol")
                if gun != sec and me.get("ammo", {}).get(sec, 0) > 0:
                    return ["switch"]
                return ["reload"]
            return ["shoot", clear_snd[0]["id"]]
        if obs.get("defuse_sounds"):
            b_node = SITES[obs["site"]]
            if not M.static_visible(my_node, b_node):
                return _smart_move(obs, memory, b_node, b_node, allow_knife=False)
            return ["hold", b_node]

    # 4. Dodge incoming flash cue
    cues = me.get("cues", [])
    if cues and not vis_enemies and not me.get("throwing") and me.get("progress", 0) == 0:
        fc = next((c for c in cues if isinstance(c, dict) and c.get("kind") in (None, "flash")), cues[0])
        cpos = (fc.get("pos") or (XY[fc["node"]] if "node" in fc else None)) if isinstance(fc, dict) else None
        if cpos:
            ang = _angle_deg(me["pos"], cpos)
            if _ang_diff(me["yaw"], ang) < 95:
                return ["look", (ang + 165) % 360]

    # 5. Full-blind fallback
    if is_full_blind and me.get("progress", 0) == 0:
        return ["move", N_T_SPAWN if side == 0 else N_CT_SPAWN]

    # 6. Reload / switch back to primary when safe
    if not vis_enemies and not sound_targets and me.get("progress", 0) == 0 and not me.get("throwing"):
        prim = me.get("primary")
        gun = me["gun"]
        if prim and gun != prim and not me.get("knife", False):
            if me.get("ammo", {}).get(prim, 0) > 0 or me.get("reserve", {}).get(prim, 0) > 0:
                return ["switch"]
        ammo = me.get("ammo", {}).get(gun, 0)
        res = me.get("reserve", {}).get(gun, 0)
        low_t = 1 if gun == "awp" else (2 if gun == "deagle" else 10)
        if ammo <= low_t and res > 0 and not obs.get("footsteps"):
            return ["reload"]

    # 7. Ground weapon upgrade
    post = obs.get("post_round")
    if not vis_enemies and me.get("progress", 0) == 0 and turn >= me.get("ready", 0):
        late_crisis = (side == 1 and obs.get("site") is not None and (obs.get("fuse", 9999) - turn) < 65 and post is None)
        if not late_crisis:
            my_rank = GUN_RANK.get(me.get("primary"), 0)
            my_is_m4 = (me.get("primary") == "rifle" and me.get("primary_side", side) == 1)
            best_item = None
            best_val = 0
            for gw in obs.get("ground_weapons", []):
                gkind = gw.get("gun")
                gname = gw.get("name", "")
                if gw.get("ammo", 0) + gw.get("reserve", 0) <= 0:
                    continue
                rk = GUN_RANK.get(gkind, 0)
                if gkind == "awp" and memory["slot"] != 4 and my_rank >= 4:
                    continue
                val = rk * 10 + (3 if gname == "AK-47" else 0)
                my_val = my_rank * 10 + (0 if my_is_m4 else (3 if me.get("primary") == "rifle" else 0))
                if gkind in ("rifle", "awp", "smg"):
                    if val > my_val:
                        if gw.get("in_reach"):
                            return ["pickup", gw["id"]]
                        elif post is not None and val > best_val:
                            best_val = val
                            best_item = gw
                elif gkind == "deagle" and me.get("secondary") == "pistol" and gw.get("in_reach"):
                    return ["pickup", gw["id"]]
            if post is not None and best_item is not None:
                return _smart_move(obs, memory, best_item["node"], allow_knife=False)

    return None


def _reactive_aim(obs, memory, my_node, default_aim):
    turn = obs["turn"]
    fs = obs.get("footsteps", [])
    if fs:
        fnd = fs[0].get("node")
        if isinstance(fnd, int) and fnd != my_node:
            return fnd
    tn = memory.get("recent_threat_node")
    tt = memory.get("recent_threat_turn", -999)
    if tn is not None and tn != my_node and (turn - tt) <= (60 if len(memory["enemy_alive"]) <= 2 else 30):
        if _dist2d(my_node, tn) < 260.0 or M.static_visible(my_node, tn):
            return tn
    return default_aim


def _pick_free_post(obs, posts, tol=20.0):
    mates = obs.get("teammates", [])
    my_node = obs["me"]["node"]
    for dst, aim in posts:
        if my_node == dst and all(_dist2d(t["node"], dst) > 14.0 for t in mates):
            return dst, aim
    for dst, aim in posts:
        if all(_dist2d(t["node"], dst) > tol for t in mates):
            return dst, aim
    return posts[0]


def _t_post_plant(obs, memory):
    turn = obs["turn"]
    site = obs["site"]
    me = obs["me"]
    my_node = me["node"]
    alive_ids = memory["team_alive"]
    rank = alive_ids.index(me["id"]) if me["id"] in alive_ids else memory["slot"]
    fuse_rem = (obs.get("fuse") or (turn + 200)) - turn

    b_node = SITES[site]
    if me.get("fire") and not memory["thrown_tags"].get("POST_PLANT_FIRE") and len(memory["enemy_alive"]) > 0:
        if (obs.get("defuse_sounds") or fuse_rem <= 82) and not _has_active_smoke_near(obs, b_node, tol=35.0):
            if M.static_visible(my_node, b_node) and _dist2d(my_node, b_node) <= 165.0:
                if me.get("knife", False):
                    return ["switch"]
                if _can_throw_now(obs):
                    memory["thrown_tags"]["POST_PLANT_FIRE"] = True
                    return ["fire", b_node]
                return ["wait"]
        elif site == "B" and fuse_rem <= 115 and not _has_active_smoke_near(obs, N_CT_B_SMK_NODE, tol=38.0):
            if M.static_visible(my_node, N_CT_B_ENTRY) and _dist2d(my_node, N_CT_B_ENTRY) <= 145.0:
                if me.get("knife", False):
                    return ["switch"]
                if _can_throw_now(obs):
                    memory["thrown_tags"]["POST_PLANT_FIRE"] = True
                    return ["fire", N_CT_B_ENTRY]
                return ["wait"]

    if site == "B":
        if me.get("smoke"):
            if not memory["thrown_tags"].get("POST_B_CT_SMK") and not _has_active_smoke_near(obs, N_CT_B_SMK_NODE):
                smk = _try_direct_smoke(obs, memory, N_CT_B_SMK_NODE, "POST_B_CT_SMK", max_dist=295.0, announce=False)
                if smk:
                    return smk
            if not memory["thrown_tags"].get("POST_B_COF_SMK") and not _has_active_smoke_near(obs, N_COFFINS_SMK_NODE):
                smk = _try_direct_smoke(obs, memory, N_COFFINS_SMK_NODE, "POST_B_COF_SMK", max_dist=295.0, announce=False)
                if smk:
                    return smk

        posts = [
            (N_BSIDE, N_CT_B_ENTRY),
            (N_B_MOUTH, N_CT_B_ENTRY),
            (N_FIRST, N_COFFINS),
            (N_ORANGES_TUCK, SITE_B),
            (N_NEWBOX, N_CT_B_ENTRY),
            (N_B_FLANK, N_TOP_BAN),
        ]
        dst, default_aim = _pick_free_post(obs, posts)
        aim = _reactive_aim(obs, memory, my_node, default_aim)
        return _smart_move(obs, memory, dst, aim, walk=False, allow_knife=False)

    else:
        if me.get("smoke") and not memory["thrown_tags"].get("POST_A_MOTO_SMK") and not _has_active_smoke_near(obs, N_MOTO_SMK_NODE):
            smk = _try_direct_smoke(obs, memory, N_MOTO_SMK_NODE, "POST_A_MOTO_SMK", max_dist=310.0, announce=False)
            if smk:
                return smk

        in_pit_area = _dist2d(my_node, N_PIT_HIDE) < 75.0
        if in_pit_area:
            if fuse_rem < 65 or (len(alive_ids) == 1 and fuse_rem < 110):
                dst, default_aim = N_GRAVE, SITE_A
            else:
                dst, default_aim = (N_PIT_DEEP if rank == 0 else N_PIT_PEEK), N_MOTO
        else:
            posts = [
                (N_A_BACK, N_MOTO),
                (N_A_TUCK, N_PIT_LIP),
                (N_A_EAST_TUCK, N_A_FRONT),
                (N_A_SIDE, N_MOTO),
                (N_GRAVE, SITE_A),
            ]
            dst, default_aim = _pick_free_post(obs, posts)
        aim = _reactive_aim(obs, memory, my_node, default_aim)
        return _smart_move(obs, memory, dst, aim, walk=False, allow_knife=False)


def _decide_t(obs, memory):
    turn = obs["turn"]
    t_sec = (turn - 10) * 0.2
    me = obs["me"]
    my_node = me["node"]
    slot = memory["slot"]

    if obs.get("post_round") is not None:
        return ["hold", my_node]

    if turn < 10 + slot * 2:
        return ["hold", N_PEEK_MID]

    if obs.get("site") in ("A", "B"):
        return _t_post_plant(obs, memory)

    dc4 = obs.get("dropped_c4")
    if dc4 is not None and not me.get("has_c4"):
        memory["dc4_ticks"] = memory.get("dc4_ticks", 0) + 1
        mates = obs.get("teammates", [])
        dists = sorted([(_dist2d(my_node, dc4), me["id"])] + [(_dist2d(t["node"], dc4), t["id"]) for t in mates])
        my_rk = next((i for i, (_, uid) in enumerate(dists) if uid == me["id"]), 0)
        dc4_wait = 40 if (memory.get("plan") == "T_PIVOT_A" and _classify_zone(dc4) in ("B", "BAN")) else 18
        if my_rk == 0 or memory["dc4_ticks"] >= dc4_wait or turn > 330:
            if _dist2d(dc4, SITE_B) < 145.0:
                if me.get("flash", 0) > 0 and int(memory["thrown_tags"].get("EXEC_B_SITE_FLASH", 0)) < 2 and _dist2d(my_node, N_SECOND_TOP) <= 105.0:
                    fl = _try_direct_flash(obs, memory, N_SECOND_TOP, "EXEC_B_SITE_FLASH", max_dist=105.0)
                    if fl:
                        return fl
                wy_me = M.world(XYZ[my_node])[1]
                if turn < memory.get("b_flash_throw_turn", -999) + 7 and 2120.0 <= wy_me < 2345.0:
                    return ["hold", N_BSIDE]
            dc4_def_aim = N_BSIDE if _classify_zone(dc4) in ("B", "BAN") else N_A_BACK_TOP
            dc4_aim = _reactive_aim(obs, memory, my_node, dc4_def_aim)
            return _smart_move(obs, memory, dc4, dc4_aim, allow_knife=False)
    else:
        memory["dc4_ticks"] = 0

    plan = memory["plan"]
    if memory.get("pivot_site") == "A":
        plan = "T_PIVOT_A"

    if turn > 425:
        near_b = _dist2d(my_node, SITE_B) < _dist2d(my_node, SITE_A)
        if me.get("has_c4"):
            if me.get("use_site"):
                return ["use"]
            tgt_site = SITE_B if near_b else SITE_A
            return _smart_move(obs, memory, tgt_site, tgt_site, allow_knife=False)
        guard_nd = N_BSIDE if near_b else N_A_BACK
        return _smart_move(obs, memory, guard_nd, SITE_B if near_b else N_MOTO, allow_knife=False)

    if me.get("has_c4") and me.get("use_site"):
        return ["use"]

    # === PLAN 1: T_B_EXEC (v17: 0-lag Staging at 3479 + Push Together on GO + Guaranteed 7838 Smoke + 1843 Perch Breaker) ===
    if plan == "T_B_EXEC":
        go_now = bool(memory.get("go_signal"))
        ban_smk_until = memory.get("ban_smoke_until", 0)
        fire_blocking = any(
            z.get("kind") == "fire" and z.get("until", 0) > turn
            and min(_dist2d(z["node"], N_BEND), _dist2d(z["node"], N_BOTTOM_BAN), _dist2d(z["node"], N_LOGS)) < 58
            for z in me.get("zones", [])
        )

        already_past_bend = _dist2d(my_node, N_CAR) < 125.0 or _dist2d(my_node, SITE_B) < 210.0
        if not already_past_bend and fire_blocking and turn < 165:
            return _smart_move(obs, memory, N_BAN_STAGE_HI, N_BEND)

        # Proven v17 tight staging at 3479/3621 (turn < 98) so 0/1/2 form simultaneous 3-gun trade on 6@6823 at GO!
        if not already_past_bend and not go_now and (turn < 98 or (turn < ban_smk_until - 4 and turn < 190)):
            stage_nd, _ = _pick_free_post(obs, [(N_LOGS, N_BEND), (N_BENCH, N_BEND), (N_BAN_STAGE_HI, N_BEND)], tol=12.0)
            return _smart_move(obs, memory, stage_nd, N_BEND, allow_knife=(t_sec < 4.5))

        # Keep rifle out to trade-kill 6@6823 & 5@4029 until upper Banana (Car 6906) is reached with 0 BAN contacts!
        ub_clear = memory.get("upper_ban_clear_turn")
        if ub_clear is None and turn < 290:
            aim_ub = _reactive_aim(obs, memory, my_node, N_B_ANGLE)
            return _smart_move(obs, memory, N_CAR, aim_ub)

        # Guaranteed pre-entry utility from Car/TopBanana (no go_turn+28 expiration!):
        # 1) 7838 B-CT smoke  2) B_SECOND_FIRE (burns 1843 second_top!)  3) Flash 1843 (blinds second_top/first_top/site/bside!)
        in_site_already = _dist2d(my_node, SITE_B) < 92.0
        if not in_site_already and turn < 365:
            if me.get("smoke") and not memory["thrown_tags"].get("EXEC_B_CT_SMK") and not _has_active_smoke_near(obs, 7838):
                lu = _try_lineup(obs, memory, "B_CT_CAR_SMOKE", "EXEC_B_CT_SMK", announce=False, must_be_in_source=True)
                if lu:
                    return lu
                if _dist2d(my_node, N_CT_B_SMK_NODE) <= 235.0:
                    smk = _try_direct_smoke(obs, memory, N_CT_B_SMK_NODE, "EXEC_B_CT_SMK", max_dist=235.0, announce=False)
                    if smk:
                        return smk
                return _smart_move(obs, memory, N_CAR, N_B_DOOR)
            if me.get("fire") and me["hp"] > 38 and not memory["thrown_tags"].get("EXEC_B_2ND_FIRE"):
                lu = _try_lineup(obs, memory, "B_SECOND_FIRE", "EXEC_B_2ND_FIRE", must_be_in_source=True)
                if lu:
                    return lu
                lu1 = _try_lineup(obs, memory, "B_FIRST_FIRE", "EXEC_B_2ND_FIRE", must_be_in_source=True)
                if lu1:
                    return lu1
            if me.get("flash", 0) > 0 and int(memory["thrown_tags"].get("EXEC_B_SITE_FLASH", 0)) < 2 and _dist2d(my_node, N_SECOND_TOP) <= 105.0:
                fl = _try_direct_flash(obs, memory, N_SECOND_TOP, "EXEC_B_SITE_FLASH", max_dist=105.0)
                if fl:
                    return fl

        wy_b = M.world(XYZ[my_node])[1]
        if turn < memory.get("b_flash_throw_turn", -999) + 7 and 2230.0 <= wy_b < 2345.0:
            return ["hold", N_BSIDE]
        if 2120.0 <= wy_b < 2525.0:
            door_aim = _reactive_aim(obs, memory, my_node, N_BSIDE)
        elif 2525.0 <= wy_b < 2620.0 and _dist2d(my_node, N_FIRST) < 68.0:
            door_aim = _reactive_aim(obs, memory, my_node, N_SECOND_TOP)
        else:
            door_aim = None
        if me.get("has_c4"):
            return _smart_move(obs, memory, SITE_B, door_aim if door_aim is not None else N_BSIDE)
        entry_posts = [
            (N_NEWBOX, N_BSIDE),
            (N_BSIDE, N_CT_B_ENTRY),
            (N_ORANGES, N_SECOND_TOP),
            (N_FIRST, N_FIRST_TOP),
        ]
        edst, eaim = _pick_free_post(obs, entry_posts, tol=16.0)
        return _smart_move(obs, memory, edst, door_aim if door_aim is not None else _reactive_aim(obs, memory, my_node, eaim))

    # === PLAN 2: T_A_SPLIT (Extended 27.0s Stage 3 so A_MINI_FIRE & Short Pop-Flash ALWAYS fire before A entry!) ===
    if plan in ("T_A_SPLIT", "T_PIVOT_A"):
        sw_t = memory.get("switch_turn")
        t_adj = t_sec if plan == "T_A_SPLIT" else (10.5 + (turn - sw_t) * 0.2 if sw_t is not None else max(10.5, t_sec - 12.0))

        if t_adj < 9.0:
            if slot == 4 and not memory["thrown_tags"].get("T_MID_SMK") and not _has_active_smoke_near(obs, 8597):
                lu = _try_lineup(obs, memory, "T_MID_SMOKE", "T_MID_SMK", announce=False)
                if lu:
                    return lu
            if slot == 1:
                lu = _try_lineup(obs, memory, "A_LONG_SMOKE", "A_LNG_SMK", announce=True)
                if lu:
                    return lu
                return _smart_move(obs, memory, N_ALT, N_VIP, allow_knife=(t_sec < 3.0))
            if slot == 3:
                return _smart_move(obs, memory, N_STAIRS, N_VIP, allow_knife=(t_sec < 3.0))
            return _smart_move(obs, memory, N_T_RAMP_SAFE, N_PEEK_MID, allow_knife=(t_sec < 3.0))

        if t_adj < 16.5:
            if slot in (0, 2) and me.get("smoke") and not memory["thrown_tags"].get("BRACKET_3473_SMK") and not _has_active_smoke_near(obs, N_BRACKET):
                if _dist2d(my_node, N_PEEK_MID) > 45.0:
                    return _smart_move(obs, memory, N_PEEK_MID, N_BRACKET)
                smk = _try_direct_smoke(obs, memory, N_BRACKET, "BRACKET_3473_SMK", max_dist=360.0, announce=False)
                if smk:
                    return smk
            if slot == 4 and not memory["thrown_tags"].get("A_MOTO_SMK"):
                lu = _try_lineup(obs, memory, "A_MOTO_SMOKE", "A_MOTO_SMK", announce=True)
                if lu:
                    return lu
            if slot in (1, 3) and not me.get("has_c4"):
                return _smart_move(obs, memory, N_APPS, N_BALCONY)
            return _smart_move(obs, memory, N_LOW_MID, N_VIP)

        if t_adj < 27.0:
            if slot in (1, 3) and not me.get("has_c4"):
                if slot == 3:
                    lu = _try_lineup(obs, memory, "APPS_FLASH")
                    if lu:
                        return lu
                return _smart_move(obs, memory, N_APPS, N_BALCONY)
            if slot in (0, 2, 4) and not memory["thrown_tags"].get("A_PIT_BLIND_SMK"):
                smk = _try_direct_smoke(obs, memory, N_PIT_LIP, "A_PIT_BLIND_SMK", max_dist=330.0, announce=True)
                if smk:
                    return smk
            if slot == 0:
                lu = _try_lineup(obs, memory, "A_PIT_FIRE")
                if lu:
                    return lu
            if slot in (2, 4):
                lu = _try_lineup(obs, memory, "A_MINI_FIRE", "EXEC_A_MINI_FIRE")
                if lu:
                    return lu
            # Pop flash onto A-Site (1406) once at Short (< 165 radar units) to blind 1609 (a_back_top)!
            if slot in (0, 2, 4) and _dist2d(my_node, SITE_A) < 165.0:
                fl = _try_direct_flash(obs, memory, SITE_A, "SHORT_A_SITE_FLASH", max_dist=170.0)
                if fl:
                    return fl
            return _smart_move(obs, memory, N_SHORT, N_A_BACK_TOP)

        if me.get("has_c4"):
            return _smart_move(obs, memory, SITE_A, N_A_BACK_TOP)
        if slot == 1:
            return _smart_move(obs, memory, N_PIT_DEEP, N_PIT_LIP)
        elif slot == 3:
            return _smart_move(obs, memory, N_PIT_LIP, N_A_BACK_TOP)
        elif slot == 0:
            return _smart_move(obs, memory, N_A_SIDE, N_A_BACK_TOP)
        elif slot == 2:
            return _smart_move(obs, memory, N_A_TUCK, N_A_BACK_TOP)
        else:
            return _smart_move(obs, memory, N_A_BACK, N_MOTO)

    # === PLAN 3: T_FAKE_B_A ===
    if t_sec < 15.0:
        if slot == 0:
            lu = _try_lineup(obs, memory, "BANANA_CAR_FIRE")
            if lu:
                return lu
            return _smart_move(obs, memory, N_BAN_STAGE_HI, N_BEND, allow_knife=(t_sec < 3.5))
        elif slot == 1:
            return _smart_move(obs, memory, N_BAN_STAGE_HI, N_BEND, allow_knife=(t_sec < 3.5))
        elif slot == 2:
            lu = _try_lineup(obs, memory, "T_MID_SMOKE", "T_MID_SMK", announce=True)
            if lu:
                return lu
            return _smart_move(obs, memory, N_T_RAMP_SAFE, N_PEEK_MID, allow_knife=(t_sec < 3.0))
        elif slot == 3 and not me.get("has_c4"):
            return _smart_move(obs, memory, N_STAIRS, N_VIP, allow_knife=(t_sec < 3.0))
        else:
            return _smart_move(obs, memory, N_T_RAMP_SAFE, N_PEEK_MID, allow_knife=(t_sec < 3.0))

    if t_sec < 21.5:
        if slot in (2, 4) and not memory["thrown_tags"].get("BRACKET_3473_SMK"):
            if _dist2d(my_node, N_PEEK_MID) > 45.0:
                return _smart_move(obs, memory, N_PEEK_MID, N_MID, walk=False)
            smk = _try_direct_smoke(obs, memory, N_BRACKET, "BRACKET_3473_SMK", max_dist=360.0, announce=True)
            if smk:
                return smk
        if slot == 1:
            lu = _try_lineup(obs, memory, "A_MOTO_SMOKE", "A_MOTO_SMK", announce=True)
            if lu:
                return lu
        if slot == 3 and not me.get("has_c4"):
            return _smart_move(obs, memory, N_APPS, N_BALCONY, walk=True)
        return _smart_move(obs, memory, N_LOW_MID, N_VIP, walk=True)

    if t_sec < 28.5:
        if slot in (0, 1, 2, 4) and not memory["thrown_tags"].get("A_PIT_BLIND_SMK"):
            smk = _try_direct_smoke(obs, memory, N_PIT_LIP, "A_PIT_BLIND_SMK", max_dist=330.0, announce=True)
            if smk:
                return smk
        if slot == 0:
            lu = _try_lineup(obs, memory, "A_PIT_FIRE")
            if lu:
                return lu
        if slot in (2, 4):
            lu = _try_lineup(obs, memory, "A_MINI_FIRE", "EXEC_A_MINI_FIRE")
            if lu:
                return lu
        if slot == 3 and not me.get("has_c4"):
            lu = _try_lineup(obs, memory, "APPS_FLASH")
            if lu:
                return lu
            return _smart_move(obs, memory, N_APPS, N_BALCONY, walk=True)
        if slot in (0, 1, 2, 4) and _dist2d(my_node, SITE_A) < 165.0:
            fl = _try_direct_flash(obs, memory, SITE_A, "SHORT_A_SITE_FLASH", max_dist=170.0)
            if fl:
                return fl
        return _smart_move(obs, memory, N_SHORT, N_A_BACK_TOP, walk=False)

    if me.get("has_c4"):
        return _smart_move(obs, memory, SITE_A, N_A_BACK_TOP)
    if slot == 0:
        return _smart_move(obs, memory, N_A_SIDE, N_A_BACK_TOP)
    elif slot == 1:
        return _smart_move(obs, memory, N_A_BACK, N_MOTO)
    elif slot == 2:
        return _smart_move(obs, memory, SITE_A, N_A_BACK_TOP)
    elif slot == 3:
        return _smart_move(obs, memory, N_PIT_DEEP, N_PIT_LIP)
    else:
        return _smart_move(obs, memory, N_A_EAST_TUCK, N_A_BACK_TOP)


def _ct_retake(obs, memory, site):
    turn = obs["turn"]
    me = obs["me"]
    my_node = me["node"]
    mates = obs.get("teammates", [])
    b_node = SITES[site]
    fuse_rem = (obs.get("fuse") or (turn + 200)) - turn

    wx, wy, _ = M.world(XYZ[my_node])
    if site == "B" and wy < 2150 and _dist2d(my_node, N_CT_MID_B) > 100.0:
        return _smart_move(obs, memory, N_CT_MID_B, N_CT_B_ENTRY, allow_knife=(_dist2d(my_node, N_CT_MID_B) > 180.0))

    candidates = [{"id": me["id"], "node": my_node, "kit": bool(me.get("defuse_kit"))}] + [
        {"id": t["id"], "node": t["node"], "kit": bool(t.get("defuse_kit", False))} for t in mates
    ]
    def _dscore(u):
        return _dist2d(u["node"], b_node) - (28.0 if u["kit"] else 0.0) + u["id"] * 0.01
    designated_id = min(candidates, key=_dscore)["id"]
    am_defuser = (me["id"] == designated_id) or (len(memory["enemy_alive"]) == 0 and bool(me.get("use_site")))

    if me.get("progress", 0) > 0 and me.get("use_site") == site:
        return ["use"]

    if am_defuser and me.get("use_site") == site:
        need_ticks = 25 if me.get("defuse_kit") else 50
        if len(memory["enemy_alive"]) > 0 and me.get("smoke") and not memory["thrown_tags"].get("DEF_SMK"):
            if fuse_rem > need_ticks + 22 and _can_throw_now(obs):
                memory["thrown_tags"]["DEF_SMK"] = True
                return ["smoke", b_node, "exact"]
        return ["use"]

    d_me = _dist2d(my_node, b_node)
    if len(memory["enemy_alive"]) >= 1 and mates and fuse_rem > 115 and 55.0 < d_me < 130.0:
        near_mates = sum(1 for t in mates if _dist2d(t["node"], b_node) < 135.0)
        coming_mates = sum(1 for t in mates if 135.0 <= _dist2d(t["node"], b_node) < 380.0)
        if near_mates == 0 and coming_mates > 0:
            return ["hold", b_node]

    # On A retake, burn deep Pit (7567) from Arch/Moto if holding fire (counters Coach 7505->7161 Pit Clutch!)
    if site == "A" and not am_defuser and me.get("fire") and not memory["thrown_tags"].get("RETAKE_PIT_FIRE"):
        lu = _try_lineup(obs, memory, "A_ARCH_PIT_FIRE", "RETAKE_PIT_FIRE", must_be_in_source=True)
        if lu:
            return lu

    if am_defuser:
        return _smart_move(obs, memory, b_node, N_PIT_PEEK if site == "A" else b_node, allow_knife=(d_me > 195.0))

    if site == "B":
        if memory["slot"] % 2 == 0 and d_me > 95.0:
            return _smart_move(obs, memory, N_COFFINS, SITE_B, allow_knife=(d_me > 195.0))
        sweep = [N_BSIDE, N_ORANGES_TUCK, N_B_MOUTH, N_NEWBOX]
    else:
        # Explicitly sweep Pit Peek (7161) & Deep Pit (7505) to shut down 1v2 Pit clutches!
        sweep = [N_PIT_PEEK, N_A_BACK, N_PIT_DEEP, N_A_TUCK]
    tgt = sweep[memory["slot"] % len(sweep)]
    if d_me > 90.0:
        return _smart_move(obs, memory, b_node, b_node, allow_knife=(d_me > 195.0))
    return _smart_move(obs, memory, tgt, N_PIT_DEEP if site == "A" else b_node, allow_knife=False)


def _decide_ct(obs, memory):
    turn = obs["turn"]
    t_sec = (turn - 10) * 0.2
    me = obs["me"]
    my_node = me["node"]
    slot = memory["slot"]
    plan = memory["plan"]

    if obs.get("post_round") is not None:
        return ["hold", my_node]

    if obs.get("site") in ("A", "B"):
        return _ct_retake(obs, memory, obs["site"])

    if memory.get("c4_seen_node") is not None and obs.get("dropped_c4") is not None:
        dc4 = obs["dropped_c4"]
        if _dist2d(my_node, dc4) < 180.0:
            return _smart_move(obs, memory, dc4, dc4, allow_knife=False)

    b_heat = memory["zone_heat"].get("B", 0) + memory["zone_heat"].get("BAN", 0)
    a_heat = memory["zone_heat"].get("A", 0) + memory["zone_heat"].get("APS", 0) + memory["zone_heat"].get("MID", 0)
    c4_at_b = (memory.get("c4_zone") in ("B", "BAN") and turn - memory.get("c4_seen_turn", -999) < 75)
    c4_at_a = (memory.get("c4_zone") in ("A", "APS", "MID", "ARCH") and turn - memory.get("c4_seen_turn", -999) < 75)

    if slot in (0, 1):
        if (c4_at_a or memory["zone_heat"].get("A", 0) >= 2) and b_heat == 0 and slot == 0:
            return _smart_move(obs, memory, N_MOTO, N_A_FRONT, allow_knife=True)

        if slot == 0:
            if t_sec < 9.5 and me.get("he") and not memory["thrown_tags"].get("CT_BAN_HE"):
                lu = _try_lineup(obs, memory, "CT_BANANA_HE", "CT_BAN_HE")
                if lu:
                    return lu
            ban_pressured = b_heat >= 2 or (turn - memory["zone_last_turn"].get("BAN", -999) < 35 and t_sec > 15.0)
            if ban_pressured or t_sec > 25.0:
                memory["b_retreat_stage"] = max(memory["b_retreat_stage"], 1)
                perch = N_FIRST_TOP if plan != "CT_HEAVY_B" else N_SECOND_TOP
                return _smart_move(obs, memory, perch, N_B_DOOR, allow_knife=False)
            return _smart_move(obs, memory, N_B_ANGLE, N_LOGS_EDGE, allow_knife=(t_sec < 6.8))

        else:
            if t_sec < 10.0 and plan == "CT_HEAVY_B" and me.get("fire") and not memory["thrown_tags"].get("CT_BAN_FIRE"):
                lu = _try_lineup(obs, memory, "CT_BANANA_FIRE", "CT_BAN_FIRE")
                if lu:
                    return lu
            heard_ban = bool(obs.get("footsteps")) or memory["zone_heat"].get("BAN", 0) >= 1
            if heard_ban and me.get("smoke") and not memory["b_smoke_thrown"] and _dist2d(my_node, N_BEND) < 220.0:
                if me.get("knife", False):
                    return ["switch"]
                if _can_throw_now(obs):
                    memory["b_smoke_thrown"] = True
                    return ["smoke", N_BEND, "exact"]
                return ["wait"]
            if memory["b_retreat_stage"] >= 1 or memory["b_smoke_thrown"] or b_heat >= 2 or t_sec > 28.0:
                anchor = N_COFFINS_PEEK if plan == "CT_HEAVY_B" else N_CT_B_ENTRY
                return _smart_move(obs, memory, anchor, N_B_DOOR, allow_knife=False)
            return _smart_move(obs, memory, N_LISTEN, N_BEND, allow_knife=(t_sec < 6.5))

    if slot == 2:
        if plan == "CT_HEAVY_B":
            if c4_at_a or (a_heat >= 2 and not c4_at_b):
                return _smart_move(obs, memory, N_A_CENTER_TOP, N_SHORT, allow_knife=(_dist2d(my_node, SITE_A) > 195.0))
            b_dst, b_aim = _pick_free_post(obs, [(N_COFFINS_TOP, N_B_DOOR), (N_CT_B_ENTRY, N_B_DOOR), (N_SECOND_TOP, N_B_DOOR)], tol=16.0)
            return _smart_move(obs, memory, b_dst, _reactive_aim(obs, memory, my_node, b_aim), allow_knife=(t_sec < 6.0))

        if t_sec < 3.0 and me.get("smoke") and me.get("primary") != "awp" and not memory["thrown_tags"].get("CT_BMID_SMK") and not _has_active_smoke_near(obs, 5569):
            lu = _try_lineup(obs, memory, "CT_BOTTOM_MID_SMOKE", "CT_BMID_SMK", announce=False)
            if lu:
                return lu

        mates = obs.get("teammates", [])
        b_mates_alive = sum(
            1 for t in mates
            if _classify_zone(t["node"]) in ("B", "BAN") or _dist2d(t["node"], SITE_B) < 230.0
        )
        b_undefended = (turn >= 55 and len(mates) >= 1 and b_mates_alive == 0 and (b_heat >= 1 or len(mates) <= 2))
        direct_a_heat = memory["zone_heat"].get("A", 0) + memory["zone_heat"].get("APS", 0)
        if (c4_at_b or b_heat >= 2 or b_undefended) and direct_a_heat == 0 and not c4_at_a:
            posts = [(N_CT_B_ENTRY, N_B_DOOR), (N_COFFINS_TOP, N_B_DOOR)] if b_mates_alive == 0 else [(N_COFFINS_TOP, N_B_DOOR), (N_CT_B_ENTRY, N_B_DOOR)]
            rot_dst, rot_aim = _pick_free_post(obs, posts, tol=16.0)
            return _smart_move(obs, memory, rot_dst, _reactive_aim(obs, memory, my_node, rot_aim), allow_knife=(_dist2d(my_node, SITE_B) > 195.0))

        if me.get("primary") == "awp" and not _has_active_smoke_near(obs, 8597, tol=48.0) and not _has_active_smoke_near(obs, 3473, tol=48.0):
            return _smart_move(obs, memory, N_BRACKET, _reactive_aim(obs, memory, my_node, N_PEEK_MID), allow_knife=(t_sec < 5.5))

        a_posts = [(N_A_CENTER_TOP, N_SHORT), (N_A_STACK_TOP, N_HAY), (N_A_LOW_TOP, N_SHORT)]
        adst, aaim = _pick_free_post(obs, a_posts, tol=16.0)
        return _smart_move(obs, memory, adst, _reactive_aim(obs, memory, my_node, aaim), allow_knife=(t_sec < 5.2))

    if slot == 3:
        if t_sec < 3.0 and me.get("smoke") and not memory["thrown_tags"].get("CT_BMID_SMK"):
            lu = _try_lineup(obs, memory, "CT_BOTTOM_MID_SMOKE", "CT_BMID_SMK")
            if lu:
                return lu
        if c4_at_b and memory["zone_heat"].get("B", 0) >= 2 and a_heat == 0 and t_sec > 35.0:
            return _smart_move(obs, memory, N_CT_B_ENTRY, N_B_DOOR, allow_knife=(_dist2d(my_node, SITE_B) > 195.0))
        pit_pos = N_MINI if plan == "CT_DOUBLE_A" else N_PIT_HIDE
        return _smart_move(obs, memory, pit_pos, _reactive_aim(obs, memory, my_node, N_LANE), allow_knife=(t_sec < 5.5))

    # Slot 4 (s9): Hold Bracket (3473) ONLY when armed with AWP! With Rifle/Pistol, hold Arch (7090) / A_CENTER_TOP (1461)
    # so we NEVER give T a free opening AK 1-tap in Mid (fixes R15, R19, R23) AND stay 6s from B!
    if c4_at_b or b_heat >= 2:
        return _smart_move(obs, memory, N_COFFINS_TOP, N_B_DOOR, allow_knife=(_dist2d(my_node, SITE_B) > 195.0))
    if me.get("primary") == "awp" and not _has_active_smoke_near(obs, 8597, tol=48.0) and not _has_active_smoke_near(obs, 3473, tol=48.0):
        return _smart_move(obs, memory, N_BRACKET, N_PEEK_MID, allow_knife=(t_sec < 6.0))
    # Active 3-gun A crossfire (1609/1588 + 7481 Pit + 1461 a_center_top watching Short 6370), 0% Mid 5863 exposure!
    return _smart_move(obs, memory, N_A_CENTER_TOP, _reactive_aim(obs, memory, my_node, N_SHORT), allow_knife=(t_sec < 5.2))


def _decide_inner(obs, memory):
    if obs["turn"] == 0 or not memory.get("initialized_round"):
        _init_round_memory(obs, memory)

    _update_intel(obs, memory)
    say = _build_radio(obs, memory)

    me = obs["me"]
    if me["hp"] <= 0:
        return {"say": say} if say else {}

    if obs["phase"] == "buy":
        act = _buy_action(obs, memory)
        res = {}
        if act:
            res["action"] = act
        if say:
            res["say"] = say
        return res

    act = _combat_override(obs, memory)
    if not act:
        if me["side"] == 0:
            act = _decide_t(obs, memory)
        else:
            act = _decide_ct(obs, memory)

    res = {}
    if act:
        res["action"] = act
    if say:
        res["say"] = say
    return res


def decide(obs, memory):
    try:
        return _decide_inner(obs, memory)
    except Exception:
        me = obs.get("me", {})
        if not me.get("hp", 0) or obs.get("phase") == "buy":
            return {}
        side = me.get("side", 0)
        for c in obs.get("contacts", []):
            if c.get("side") != side and c.get("source") != "defuse_sound":
                return {"action": ["shoot", c["id"]]}
        return {"action": ["move", SITE_B if side == 0 else SITE_A]}

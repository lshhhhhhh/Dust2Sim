"""Inferno 5-seat bot, T=0-4 / CT=5-9."""
import json

try:
    from league import XYZ as _XYZ
except Exception:
    _XYZ = None

SITE_NODE = {"A": 1406, "B": 4547}


def _plan_of(txt):
    """Accept both ATTACK X and PLAN X (captain protocol, buy or live)."""
    if not txt:
        return None
    t = txt.strip().upper().replace(":", " ")
    parts = t.split()
    if len(parts) >= 2 and parts[0] in ("ATTACK", "PLAN") and parts[-1] in ("A", "B"):
        return parts[-1]
    return None


def _mm_update(obs, memory, side):
    """Pro single-map personal notes: consecutive T-side losses (own seat view).

    Stores our own side per round so that a CT round is never counted as a T
    round after the half swap. Only signed terms, all keys are strings.
    """
    match = obs.get("match") or {}
    if match.get("mode") != "pro":
        return None
    nm = memory.get("match_memory")
    if not isinstance(nm, dict):
        nm = {}
        memory["match_memory"] = nm
    sides = nm.get("sides")
    if not isinstance(sides, dict):
        sides = {}
        nm["sides"] = sides
    rnd = match.get("round")
    if rnd is not None:
        sides[str(rnd)] = 0 if side == 0 else 1
        if len(sides) > 60:
            for k in sorted(sides, key=lambda z: int(z))[:-40]:
                sides.pop(k, None)
    plans = nm.get("plans")
    if not isinstance(plans, dict):
        plans = {}
        nm["plans"] = plans
    loss = nm.get("loss")
    if not isinstance(loss, dict):
        loss = {"A": 0, "B": 0}
        nm["loss"] = loss
    if len(plans) > 60:
        for k in sorted(plans, key=lambda z: int(z))[:-40]:
            plans.pop(k, None)
    prev = match.get("previous")
    if prev and nm.get("last_round") != prev.get("round"):
        pr = prev.get("round")
        nm["last_round"] = pr
        was_t = sides.get(str(pr), 0 if side == 0 else 1) == 0
        lost = prev.get("winner") != match.get("team")
        if was_t:
            pl_used = plans.get(str(pr))
            if pl_used in ("A", "B"):
                loss[pl_used] = (int(loss.get(pl_used) or 0) + 1) if lost else 0
            nm["t_loss"] = (int(nm.get("t_loss") or 0) + 1) if lost else 0
    return nm


def _near(me, node, rad=14.0):
    if node is None:
        return False
    if _XYZ is not None:
        try:
            p = _XYZ[node]
            q = me.get("pos")
            if q:
                dx = p[0] - q[0]; dy = p[1] - q[1]
                return dx * dx + dy * dy <= rad * rad
        except Exception:
            pass
    return me.get("node") == node


def _mate_at(obs, me, node, rad2=42.0):
    try:
        q = _XYZ[node]
    except Exception:
        return None
    for t in (obs.get("teammates") or []):
        p = t.get("pos")
        if not p or t.get("id") == me.get("id"):
            continue
        if (p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 <= rad2:
            return t
    return None


def _nav(obs, memory, route, look=None, tag="r", knife=False):
    me = obs["me"]
    if memory.get("rtag") != tag:
        memory["rtag"] = tag
        memory["ri"] = 0
    i = memory.get("ri", 0)
    while i < len(route) and _near(me, route[i], 15.0):
        i += 1
    memory["ri"] = i
    if i >= len(route):
        if me.get("knife"):
            return {"action": ["switch"]}
        if look:
            return {"action": ["hold", look]}
        return {"action": ["wait"]}
    nxt = route[i]
    # single-file discipline: pause for a teammate standing on the next node, but never deadlock
    if _mate_at(obs, me, nxt) is not None:
        if memory.get("blk_n") == nxt:
            memory["blk_t"] = memory.get("blk_t", 0) + 1
        else:
            memory["blk_n"] = nxt
            memory["blk_t"] = 1
        if memory.get("blk_t", 0) < 6:
            if me.get("knife"):
                return {"action": ["wait"]}
            return {"action": ["hold", look or nxt]}
    else:
        memory["blk_t"] = 0
        memory["blk_n"] = None
    if knife:
        if not me.get("knife"):
            return {"action": ["knife"]}
        return {"action": ["move", nxt]}
    if me.get("knife"):
        return {"action": ["switch"]}
    if look:
        return {"action": ["strafe", nxt, look]}
    return {"action": ["move", nxt]}


PLANT_AT = {
    "A": [(1406, 16), (1393, 20), (1405, 30), (1446, 40), (1509, 60), (1725, 80)],
    "B": [(4547, 16), (4547, 24), (4547, 32), (4547, 42), (4547, 55), (4547, 70)],
}


def _should_plant(obs, plan):
    me = obs["me"]
    if obs.get("turn", 0) >= 16 and _near(me, SITE_NODE[plan], 30.0):
        return True
    t = obs.get("turn", 0)
    if not me.get("has_c4"):
        return False
    left = obs.get("_alive", 5)
    for (n, at) in PLANT_AT[plan]:
        if _near(me, n, 26.0) and t >= at + 10:
            if left <= 2 or (left == 3 and t >= at + 10):
                return True
            if t >= at + 40 + 15 * (left - 2):
                return True
            if t >= 330:
                return True
    return False


RA = [5309, 3047, 5918, 6370, 3643, 1432]
RB = [908, 3479, 6906, 6970, 1670, 4547]
T_PLANS = {
    "A": {
        "stall": [5309, 5309, 5309, 5309, 5309],
        "until": 0,
        "routes": [
            [6556, 6532, 6531, 1052, 1048, 1038, 6342, 6295, 904, 6259, 3360, 891, 6257, 3364, 911, 6261, 6161, 6164, 6167, 6122, 730, 6120, 682, 537, 3155, 5878, 5881, 563, 5743, 442, 5757, 451, 5755, 481, 532, 3124, 487, 3112, 3111, 464, 3108, 457, 3107, 456, 447, 437, 5547, 5550, 333, 5565, 357, 2960, 356, 317, 5534, 5570, 5574, 2924, 5581, 2928, 2929, 548, 5920, 5912, 5906, 5909, 5910, 6069, 8595, 8597, 8599, 3277, 3274, 3275, 3276, 6410, 6413, 1024, 984, 6357, 6347, 6346, 3420, 3422, 6369, 6499, 1077, 3505, 6491, 6493, 1212, 6675, 6677, 6679, 6681, 1293, 6747, 6829, 6836, 1432],
            [6556, 6532, 6531, 1052, 1048, 1038, 6342, 6295, 904, 6259, 3360, 891, 6257, 3364, 911, 6261, 6161, 6164, 6167, 6122, 730, 6120, 682, 537, 3155, 5878, 5881, 563, 5743, 442, 5757, 451, 5755, 481, 532, 3124, 487, 3112, 3111, 464, 3108, 457, 3107, 456, 447, 437, 5547, 5550, 333, 5565, 357, 2960, 356, 317, 5534, 5570, 5574, 2924, 5581, 2928, 2929, 548, 5920, 5912, 5906, 5909, 5910, 6069, 8595, 8597, 8599, 3277, 3274, 3275, 3276, 6410, 6413, 1024, 984, 6357, 6347, 6346, 3420, 3422, 6369, 6499, 1077, 3505, 6491, 6493, 1212, 6675, 6677, 6679, 6681, 1293, 3715, 6831, 1411, 3834, 1525, 6997, 6999, 1612, 7096, 7098, 7148, 7298, 1725],
            [6556, 6532, 6531, 1052, 1048, 1038, 6342, 6295, 904, 6259, 3360, 891, 6257, 3364, 911, 6261, 6161, 6164, 6167, 6122, 730, 6120, 682, 537, 3155, 5878, 5881, 563, 5743, 442, 5757, 451, 5755, 481, 532, 3124, 487, 3112, 3111, 464, 3108, 457, 3107, 456, 447, 437, 5547, 5550, 333, 5565, 357, 2960, 356, 317, 5534, 5570, 5574, 2924, 5581, 2928, 2929, 548, 5920, 5912, 5906, 5909, 5910, 6069, 8595, 8597, 8599, 3277, 3274, 3275, 3276, 6410, 6413, 1024, 984, 6357, 6347, 6346, 3420, 3422, 6369, 6499, 1077, 3505, 6491, 6493, 1212, 6675, 6677, 6679, 6681, 1293, 6747, 6829, 6836, 1436, 3844, 6833, 3828, 6813, 1406],
            [6556, 6532, 6531, 1052, 1048, 1038, 6342, 6295, 904, 6259, 3360, 891, 6257, 3364, 911, 6261, 6161, 6164, 6167, 6122, 730, 6120, 682, 537, 3155, 5878, 5881, 563, 5743, 442, 5757, 451, 5755, 481, 532, 3124, 487, 3112, 3111, 464, 3108, 457, 3107, 456, 447, 437, 5547, 5550, 333, 5565, 357, 2960, 356, 317, 5534, 5570, 5574, 2924, 5581, 2928, 2929, 548, 5920, 5912, 5906, 5909, 5910, 6069, 8595, 8597, 8599, 3277, 3274, 3275, 3276, 6410, 6413, 1024, 984, 6357, 6347, 6346, 3420, 3422, 6369, 6499, 1077, 3505, 6491, 3507, 1215, 3643, 3644, 1219, 3647, 3648, 6684, 6685, 1466, 1511, 6925, 7039, 7042, 7139, 7143, 7274, 4209, 7386, 4272, 4273, 4295],
            [6556, 6532, 6531, 1052, 1048, 1038, 6342, 6295, 904, 6259, 3360, 891, 6257, 3364, 911, 6261, 6161, 6164, 6167, 6122, 730, 6120, 682, 537, 3155, 5878, 5881, 563, 5743, 442, 5757, 451, 5755, 481, 532, 3124, 487, 3112, 3111, 464, 3108, 457, 3107, 456, 447, 437, 5547, 5550, 333, 5565, 357, 2960, 356, 317, 5534, 5570, 5574, 2924, 5581, 2928, 2929, 548, 5920, 5912, 5906, 5909, 5910, 6069, 8595, 8597, 8599, 3277, 3274, 3275, 3276, 6410, 6413, 1024, 984, 6357, 6347, 6346, 3420, 3422, 6369, 6499, 1077, 3505, 6491, 6493, 1212, 6675, 6677, 6679, 6681, 1293, 3715, 6831, 1411, 3834, 1525, 6997, 6999, 1612, 7096, 7098, 7148, 7298, 1725],
        ],
        # seat 2 (mine) post: 1496, 29u from 1406, clear sightline (62u) into pit 7481.
        # captain: CT8 CT-side pit camper (7481) killed our A entries -> pre-aim pit.
        "pos": [1432, 1725, 1496, 4295, 1725],
        "look": [6796, 3643, 7481, 3643, 7521],
        "plant": 2,
        "util": [],
    },
    "B": {
        "stall": [908, 908, 908, 908, 908],
        "until": 0,
        "routes": [
            [6556, 6532, 6531, 1052, 1048, 1038, 6342, 6295, 904, 6259, 3360, 891, 6257, 3364, 911, 6261, 6161, 6164, 6167, 6122, 730, 6120, 682, 537, 3155, 5878, 5881, 563, 5743, 442, 5757, 451, 5755, 481, 532, 5826, 3137, 5857, 5859, 488, 3122, 477, 3120, 476, 5801, 5793, 5795, 5820, 646, 3229, 3230, 703, 3253, 3254, 831, 3314, 6277, 6280, 6425, 1033, 6463, 6467, 1171, 1173, 3587, 6665, 3621, 6715, 3696, 3752, 6804, 6814, 3821, 6845, 6908, 1501, 3963, 6920, 1551, 6965, 1554, 4028, 7172, 7190, 7191, 7192, 7193, 7194, 7195, 1858, 7560, 7561, 7624, 7625, 7695, 4515, 2001, 2034, 4547],
            [6556, 6532, 6531, 1052, 1048, 1038, 6342, 6295, 904, 6259, 3360, 891, 6257, 3364, 911, 6261, 6161, 6164, 6167, 6122, 730, 6120, 682, 537, 3155, 5878, 5881, 563, 5743, 442, 5757, 451, 5755, 481, 532, 5826, 3137, 5857, 5859, 488, 3122, 477, 3120, 476, 5801, 5793, 5795, 5820, 646, 3229, 3230, 703, 3253, 3254, 831, 3314, 6277, 6280, 6425, 1033, 6463, 6467, 1171, 1173, 3587, 6665, 3621, 6715, 3696, 3752, 6804, 6814, 3821, 6845, 6908, 1501, 3963, 6920, 1551, 6965, 1554, 4028, 7172, 7190, 7191, 7192, 7193, 7194, 7195, 1858, 7560, 7561, 7624, 7625, 2002, 4516, 2087, 2138, 7857, 7866, 7909, 7956],
            [6556, 6532, 6531, 1052, 1048, 1038, 6342, 6295, 904, 6259, 3360, 891, 6257, 3364, 911, 6261, 6161, 6164, 6167, 6122, 730, 6120, 682, 537, 3155, 5878, 5881, 563, 5743, 442, 5757, 451, 5755, 481, 532, 5826, 3137, 5857, 5859, 488, 3122, 477, 3120, 476, 5801, 5793, 5795, 5820, 646, 3229, 3230, 703, 3253, 3254, 831, 3314, 6277, 6280, 6425, 1033, 6463, 6467, 1171, 1173, 3587, 6665, 3621, 6715, 3696, 3752, 6804, 6814, 3821, 6845, 6908, 1501, 3963, 6920, 1551, 6965, 1554, 4028, 7172, 7190, 7191, 7192, 7193, 7194, 7195, 1858, 7560, 7561, 7624, 7625, 7695, 4515, 2001, 2034, 4547],
            [6556, 6532, 6531, 1052, 1048, 1038, 6342, 6295, 904, 6259, 3360, 891, 6257, 3364, 911, 6261, 6161, 6164, 6167, 6122, 730, 6120, 682, 537, 3155, 5878, 5881, 563, 5743, 442, 5757, 451, 5755, 481, 532, 5826, 3137, 5857, 5859, 488, 3122, 477, 3120, 476, 5801, 5793, 5795, 5820, 646, 3229, 3230, 703, 3253, 3254, 831, 3314, 6277, 6280, 6425, 1033, 6463, 6467, 1171, 1173, 3587, 6665, 3621, 6715, 3696, 3752, 6804, 6814, 3821, 6845, 6908, 1501, 3963, 6920, 1551, 6965, 1554, 4028, 7172, 7190, 7191, 7192, 7193, 7194, 7195, 1858, 7560, 7561, 7624, 7625, 2002, 4516, 2087, 2138, 7857, 2165, 7910, 7957, 7962, 4779, 4783, 7974, 8202],
            [6556, 6532, 6531, 1052, 1048, 1038, 6342, 6295, 904, 6259, 3360, 891, 6257, 3364, 911, 6261, 6161, 6164, 6167, 6122, 730, 6120, 682, 537, 3155, 5878, 5881, 563, 5743, 442, 5757, 451, 5755, 481, 532, 5826, 3137, 5857, 5859, 488, 3122, 477, 3120, 476, 5801, 5793, 5795, 5820, 646, 3229, 3230, 703, 3253, 3254, 831, 3314, 6277, 6280, 6425, 1033, 6463, 6467, 1171, 1173, 3587, 6665, 3621, 6715, 3696, 3752, 6804, 6814, 3821, 6845, 6908, 1501, 3963, 6920, 1551, 6965, 1554, 4028, 7172, 7190, 7191, 7192, 7193, 7194, 7195, 1858, 7560, 7561, 7624, 7625, 2002, 4516, 2087, 2138, 7857, 7866, 7909, 7956],
        ],
        "pos": [4547, 7956, 4547, 8202, 7956],
        "look": [7610, 7207, 7207, 7207, 7610],
        "plant": 2,
        "util": [],
    },
}

CT_HOME = {
    5: ([4029], 1162),
    6: ([3841], 1162),
    7: ([1843], 7207),
    8: ([7481], 3643),
    9: ([3473], 5550),
}
CT_STOP = {5: 4029, 6: 3841}
CT_UTIL = [
    (5, 10.6, "fire", 910, 4029),
    (6, 11.0, "flash", 3667, 3841),
    (6, 12.6, "smoke", 7838, 3841),
]
# after rotating: (route, look)
CT_ROT_A = {
    5: ([1432], 6796),
    6: ([1646], 6796),
    7: ([1609], 3872),
    8: ([7481], 3643),
    9: ([1509], 1509),
}
CT_ROT_B = {
    5: ([4029], 1162),
    6: ([3841], 1162),
    7: ([1843], 7207),
    8: ([4947], 1670),
    9: ([4361], 7207),
}


def _buy(obs, memory, mid, side):
    me = obs["me"]
    if me.get("primary") or me.get("gun") == "rifle":
        return None
    cash = me.get("cash", 0)
    t = obs.get("turn", 0)
    if t > 3:
        return None
    if side == 0:
        # captain call (5th pause): R14 T-side pure eco -> empty buy list for all seats
        rnd_t = (obs.get("match") or {}).get("round")
        if rnd_t is None:
            rnd_t = memory.get("_rnd")
        if rnd_t == 14:
            return None
        if mid == 2:
            if cash >= 3850:
                return ["buy", "rifle", "armor", "flash", "smoke"]
            if cash >= 3550:
                return ["buy", "rifle", "armor", "flash"]
            if cash >= 3350:
                return ["buy", "rifle", "armor"]
            if cash >= 2700:
                return ["buy", "rifle"]
            if cash >= 2000:
                return ["buy", "smg", "armor"]
            if cash >= 1050:
                return ["buy", "smg"]
            if cash >= 650:
                return ["buy", "armor"]
            return None
        if cash >= 3950:
            if mid in (0, 1, 4):
                return ["buy", "rifle", "armor", "smoke", "flash"]
            return ["buy", "rifle", "armor", "fire"]
        if cash >= 3350:
            return ["buy", "rifle", "armor"]
        if cash >= 2700:
            return ["buy", "rifle"]
        if cash >= 2000:
            return ["buy", "smg", "armor"]
        if cash >= 1050:
            return ["buy", "smg"]
        if cash >= 650:
            return ["buy", "armor"]
        return None
    rnd = (obs.get("match") or {}).get("round")
    if rnd is None:
        rnd = memory.get("_rnd")
    if rnd in (3, 5):
        nm = memory.get("match_memory")
        if not isinstance(nm, dict):
            nm = {}
            memory["match_memory"] = nm
        nm["eco_r"] = rnd
        return None
    if cash >= 4050:
        return ["buy", "rifle", "armor", "defuse_kit"]
    if cash >= 3850 and mid == 6:
        return ["buy", "rifle", "armor", "smoke"]
    if cash >= 3850 and mid == 5:
        return ["buy", "rifle", "armor", "fire"]
    if cash >= 3550:
        return ["buy", "rifle", "armor"]
    if cash >= 2900:
        return ["buy", "rifle"]
    if cash >= 2000:
        return ["buy", "smg", "armor"]
    if cash >= 1250:
        return ["buy", "smg"]
    if cash >= 650:
        return ["buy", "armor"]
    return None


def _try_util(obs, memory, table, mid):
    me = obs["me"]
    t = (obs.get("turn", 0) - 10) * 0.2
    if t < 0:
        return None
    for row in table:
        pid, ts, kind, target = row[:4]
        src = row[4] if len(row) > 4 else None
        if pid != mid:
            continue
        if t < ts or memory.get("u_%s_%s" % (kind, target)):
            continue
        if src is not None and not _near(me, src, 45.0):
            if t > ts + 25.0:
                memory["u_%s_%s" % (kind, target)] = 1
            continue
        if not me.get(kind):
            memory["u_%s_%s" % (kind, target)] = 1
            continue
        if not me.get("throwing") and obs.get("turn", 0) >= me.get("next_throw_turn", 0):
            memory["u_%s_%s" % (kind, target)] = 1
            return {"action": [kind, target]}
    return None


def _fight(obs, memory):
    me = obs["me"]
    if not me.get("hp"):
        return None
    cons0 = [c for c in obs.get("contacts", []) if c.get("side") != me.get("side") and (c.get("hit_pct") or 0) > 0]
    if cons0 and me.get("knife"):
        return {"action": ["switch"]}
    if obs.get("turn", 0) < me.get("ready", 0):
        return None
    if me.get("blind_until", 0) > obs.get("turn", 0):
        return None
    gun = me.get("gun")
    ammo = (me.get("ammo") or {}).get(gun)
    if ammo is not None and ammo <= 0:
        res = (me.get("reserve") or {}).get(gun, 0)
        if res and obs.get("turn", 0) >= me.get("reload_at", 0):
            return {"action": ["reload"]}
        if me.get("secondary") and me.get("gun") != "pistol":
            return {"action": ["switch"]}
    cons = [c for c in obs.get("contacts", []) if c.get("side") != me.get("side") and (c.get("hit_pct") or 0) > 0]
    cons.sort(key=lambda c: -(c.get("hit_pct", 0) or 0))
    if not cons:
        return None
    return {"action": ["shoot", cons[0]["id"]]}


def _decide_t(obs, memory, mid, site):
    me = obs["me"]
    if not me.get("hp"):
        return _dead_comm(obs, memory, mid)
    f = _fight(obs, memory)
    if f:
        return f
    plan = memory.get("plan") or "B"
    if mid == 2 and plan == "B":
        return _t2_b(obs, memory, site)
    P = T_PLANS[plan]
    car = bool(me.get("has_c4"))
    role = mid
    if car and site is None:
        role = P["plant"]
    if site is not None:
        target = P["pos"][mid]
        look = P["look"][mid]
        if _near(me, target, 16.0):
            return {"action": ["hold", look]}
        return _nav(obs, memory, [target], look, "post" + plan + str(mid), knife=True)
    drop = obs.get("dropped_c4")
    dn = None
    if drop is not None:
        dn = drop if isinstance(drop, int) else (drop.get("node") if isinstance(drop, dict) else None)
    if dn is None and site is None and memory.get("saw_carrier") == 1 and not car:
        # carrier died: treat site node as rendezvous for the plan
        sn = SITE_NODE[plan]
        if not _near(me, sn, 24.0):
            return _nav(obs, memory, [sn], None, "c4hunt" + plan, knife=True)
    if me.get("has_c4"):
        memory["saw_carrier"] = 1
    if dn is not None and site is None:
        # nearest living T goes for the bomb; others use their role route
        mates = [me] + [t for t in obs.get("teammates", []) if t.get("hp")]
        try:
            dpos = _XYZ[dn]
        except Exception:
            dpos = None
        go = False
        if dpos is not None:
            def _d(u):
                p = u.get("pos")
                if not p:
                    return 1e9
                return (p[0] - dpos[0]) ** 2 + (p[1] - dpos[1]) ** 2
            go = me is min(mates, key=_d)
        if go and not car:
            if _near(me, dn, 16.0):
                return {"action": ["wait"]}
            return _nav(obs, memory, [dn], None, "getc4")
    if car:
        sn = SITE_NODE[plan]
        # objective_reach is 14.0: only press use when truly on the site node
        # (a 30-unit window here would spam a failed "use" from 6833 and never plant).
        if _near(me, sn, 12.0) or me.get("use_site"):
            if me.get("knife"):
                return {"action": ["switch"]}
            if obs.get("turn", 0) >= 20:
                return {"action": ["use"]}
        route = P["routes"][P["plant"]] + [sn]
        act = _nav(obs, memory, route, None, "carry" + plan, knife=True)
        if act.get("action", [None])[0] == "hold":
            # _nav says we ran out of route: walk the last stretch explicitly
            return {"action": ["move", sn]}
        return act
    u = _try_util(obs, memory, P["util"], role)
    if u:
        return u
    # 2.1.2 standard lineups: if standing at a source node, throw available smoke/fire
    bd = obs.get("board") or {}
    lu = bd.get("utility", {}).get("lineups", {}) if obs.get("turn", 0) < 12 else None
    if lu is not None:
        memory["lu"] = lu
    lu = memory.get("lu") or {}
    if plan != "A" and not me.get("throwing") and obs.get("turn", 0) >= me.get("next_throw_turn", 0):
        for nm in (me.get("lineups") or ()):
            row = lu.get(nm)
            if not row:
                continue
            kind = row.get("kind")
            if kind in ("smoke", "fire") and me.get(kind) and not memory.get("u_lu_" + nm):
                memory["u_lu_" + nm] = 1
                return {"action": [kind, row.get("target", row.get("to"))]}
    # stagger start so teammates do not jam on the same nodes
    if memory.get("started") is None and obs.get("turn", 0) >= 10 + 3 * (mid % 5):
        memory["started"] = 1
    if not memory.get("started"):
        return {"action": ["wait"]}
    target = P["pos"][role]
    look = P["look"][role]
    route = P["routes"][role]
    if _near(me, target, 16.0):
        return {"action": ["hold", look]}
    st = (P.get("stall") or [None]*5)[role]
    if st is not None and obs.get("turn", 0) < P.get("until", 0):
        if _near(me, st, 22.0):
            return {"action": ["wait"]}
        return _nav(obs, memory, [st], None, "stall" + str(st), knife=True)
    return _nav(obs, memory, route + [target], look, plan + str(mid), knife=True)



# ---------------- Tv1 (team plan v1) for seat 2, all-B banana ----------------
T2 = {
    "rally": 3253, "aim": 3841,
    "push": [6462, 3771, 6906],
    "door": 6965, "door_look": 1670,
    "enter": [1670, 4547],
    "site": 4547, "post": 1895, "post_look": 4962,
    "in_look": 7956, "peek": 4947,
}


def _t2_b(obs, memory, site):
    me = obs["me"]
    turn = obs.get("turn", 0)
    k = turn - 10
    C = T2
    for msg in obs.get("radio", []):
        txt = msg.get("text", "") or ""
        if "POP0" in txt:
            memory["pop0"] = 1
        if "POP1" in txt:
            memory["pop1"] = 1
        if "GO1" in txt:
            memory["go1"] = 1
        if "SMK 7838" in txt:
            memory["smk7838"] = 1
    car = bool(me.get("has_c4"))
    if car:
        memory["saw_carrier"] = 1
    # --- reported/felt hazards ---
    fire_zone = turn < 155 and me.get("pos") and me["pos"][0] > 650 and me["pos"][1] < 325
    if me.get("in_fire"):
        fire_zone = True
    dead_ids = set()
    for ev in (obs.get("killfeed") or []):
        try:
            if ev.get("victim") is not None:
                dead_ids.add(ev.get("victim"))
        except Exception:
            pass
    for did in dead_ids:
        memory["dead_%s" % did] = 1
    c6_dead = bool(memory.get("dead_6"))
    c5_dead = bool(memory.get("dead_5"))

    # --- planted B: post at 1895 hold 4962 (fallback 7690 hold 4547) ---
    if site == "B":
        post = 1895
        plook = 4962
        # R13: CT retake came from the EAST CT-home corridor (7769 -> 7817) while we all
        # held north (4962/8506/8120) and died with 0 fire.  Aim east instead when the
        # banana pair (enemy 5/6) is dead, or at any fresh enemy node from "EN [...]" radio.
        _en = None
        for _m in (obs.get("radio") or []):
            _t = (_m.get("text") or "").strip()
            if _t.upper().startswith("EN"):
                _p = _t[2:].replace("[", " ").replace("]", " ").replace(",", " ").split()
                try:
                    _n = int(_p[1])
                except Exception:
                    continue
                if 0 <= _n < (len(_XYZ) if _XYZ else 8615):
                    memory["en_node"] = _n
                    memory["en_turn"] = turn
        _en = memory.get("en_node")
        if _en is not None and (memory.get("en_turn") is not None) and turn - memory["en_turn"] <= 45 \
                and turn >= memory["en_turn"]:
            plook = _en
        elif c5_dead and c6_dead:
            plook = 7769
        if _mate_at(obs, me, post, 36.0) is not None and not _near(me, post, 20.0):
            post = 7690
            plook = 4547
        if _near(me, post, 18.0):
            if me.get("knife"):
                return {"action": ["switch"]}
            return {"action": ["hold", plook]}
        return _nav(obs, memory, [1670, 1895] if post == 1895 else [7690], plook, "t2post", knife=True)

    # --- dropped c4: nearest living T picks immediately; after 12 ticks all go ---
    drop = obs.get("dropped_c4")
    dn = None
    if drop is not None:
        dn = drop if isinstance(drop, int) else (drop.get("node") if isinstance(drop, dict) else None)
    if dn is not None and not car:
        # hot-zone guard: bomb dropped in CT6's pre-push / A-lane kill zone (x>615,y<430)
        # before turn 150 while CT6 is alive -> do NOT chase (G173 R14/15/17, G172 R5, G163 R11:
        # carrier 3 died at 6804 turn 80-95, my chase died at 6463/6467/1173 turn 97-103).
        try:
            _dp = _XYZ[dn]
            if (_dp[0] > 615 and _dp[1] < 430 and turn < 150 and not c6_dead) or \
               (_dp[0] > 660 and _dp[1] < 330 and turn < 158 and not c6_dead):
                dn = None
        except Exception:
            pass
    if dn is not None and not car:
        if memory.get("t2dc_t") is None or memory.get("t2dc_node") != dn:
            memory["t2dc_t"] = turn
            memory["t2dc_node"] = dn
        late = turn - (memory.get("t2dc_t") or turn) >= 12
        if late:
            go = True
        else:
            mates = [me] + [t for t in obs.get("teammates", []) if t.get("hp")]
            try:
                dpos = _XYZ[dn]
            except Exception:
                dpos = None
            go = True
            if dpos is not None:
                def _d(u):
                    p = u.get("pos")
                    if not p:
                        return 1e9
                    return (p[0] - dpos[0]) ** 2 + (p[1] - dpos[1]) ** 2
                go = me is min(mates, key=_d)
        if go:
            if _near(me, dn, 14.0):
                return {"action": ["wait"]}
            return _nav(obs, memory, [dn], None, "t2c4", knife=True)

    # --- stage 0: leave spawn immediately (knife out) and rally at 3253 ---
    started = memory.get("pop0") or turn >= 132
    if not started:
        if _near(me, C["rally"], 16.0):
            return {"action": ["hold", C["aim"]]}
        return _nav(obs, memory, [C["rally"]], C["aim"], "t2rally", knife=True)
    # push delay after trigger: carrier leads, others 2 ticks later
    if memory.get("t2push_at") is None:
        memory["t2push_at"] = turn + (8 if car else 2)
    if turn < memory["t2push_at"]:
        return {"action": ["hold", C["aim"]]}

    # --- fire-lane guard: never enter the burning car zone before turn 152 ---
    if turn < 152 and not car and me.get("pos") and me["pos"][0] > 650 and me["pos"][1] < 325:
        turn = turn  # noop
    if turn < 152 and car and me.get("pos") and me["pos"][0] > 650 and me["pos"][1] < 325:
        if _near(me, 6715, 24.0):
            return {"action": ["hold", 3841]}
        return _nav(obs, memory, [6715], 3841, "t2pre", knife=True)

    # --- carrier: straight to 4547 and plant (never stop at 7192/7193) ---
    if car:
        if me.get("use_site") == "B" or _near(me, C["site"], 14.0):
            if me.get("knife"):
                return {"action": ["switch"]}
            return {"action": ["use"]}
        route = C["push"] + [C["door"], C["enter"][0], C["enter"][1], C["site"]]
        act = _nav(obs, memory, route, None, "t2carry", knife=True)
        return act

    # --- non carrier: push to 6906 (route via 3771/6906) ---
    if fire_zone and turn < 152:
        # stand back out of the fire lane at 6715 (or 6468) and aim banana
        if _near(me, 6715, 22.0) or _near(me, 6468, 22.0):
            return {"action": ["hold", 3841]}
        return _nav(obs, memory, [6715], 3841, "t2pre", knife=True)
    if not _near(me, C["aim"], 16.0):
        return _nav(obs, memory, C["push"], 6906, "t2push", knife=True)
    memory["t2at_aim"] = 1
    # stage 2: door 6965, wait for POP1/GO1 or turn>=200 (or CT5/6 both dead)
    ready_go = memory.get("pop1") or memory.get("go1") or turn >= 200 or (c5_dead and c6_dead and turn >= 160)
    if (not memory.get("my_pop1")) and (not memory.get("pop1")) and (not memory.get("go1")) \
            and me.get("flash") and turn >= 165 and (not me.get("throwing")) \
            and turn >= me.get("next_throw_turn", 0) and _near(me, C["door"], 16.0):
        memory["my_pop1"] = 1
        memory["pop1"] = 1
        return {"action": ["flash", C["site"]], "say": "POP1"}
    if not ready_go:
        if _near(me, C["door"], 14.0):
            if me.get("knife"):
                return {"action": ["switch"]}
            return {"action": ["hold", C["door_look"]]}
        return _nav(obs, memory, [C["door"]], C["door_look"], "t2door", knife=True)
    # stage 3: enter 1670 -> 4547, then post 1895 hold 4962
    if not _near(me, C["site"], 18.0):
        # enter pre-aimed (no knife) at CT5's 7956 corner; CT5 dead -> 1843 / 1936 peek line
        lk = C["in_look"] if not c5_dead else 1843
        return _nav(obs, memory, C["enter"], lk, "t2enter", knife=False)
    if me.get("knife"):
        return {"action": ["switch"]}
    if _near(me, C["post"], 16.0):
        return {"action": ["hold", C["post_look"]]}
    return _nav(obs, memory, [C["post"]], C["post_look"], "t2post", knife=True)


def _dead_comm(obs, memory, mid):
    if memory.get("reported_down"):
        return {}
    me = obs["me"]
    if obs.get("turn", 0) >= me.get("radio_ready", 0):
        memory["reported_down"] = 1
        return {"say": "DOWN %s %s" % (me.get("node"), memory.get("spot", ""))}
    return {}


def _which_site(node):
    if _XYZ is None or node is None:
        return None
    try:
        x, y = _XYZ[node][0], _XYZ[node][1]
    except Exception:
        return None
    da = (x - 999.09) ** 2 + (y - 650.57) ** 2
    db = (x - 680.7) ** 2 + (y - 119.87) ** 2
    return "A" if da < db else "B"


def _decide_ct(obs, memory, mid, site):
    me = obs["me"]
    if not me.get("hp"):
        return _dead_comm(obs, memory, mid)
    for msg in obs.get("radio", []):
        txt = msg.get("text", "")
        if txt.startswith("ROTATE ") or txt.startswith("ROT "):
            memory["rot"] = txt[-1]
        elif txt.startswith("DOWN "):
            try:
                dn = int(txt.split()[1])
            except Exception:
                dn = None
            w = _which_site(dn)
            if w and not memory.get("rot"):
                memory["rot"] = w
    say = None
    if site and not memory.get("told") and obs.get("turn", 0) >= me.get("radio_ready", 0):
        memory["told"] = 1
        memory["rot"] = site
        say = "ROTATE " + site
    f = _fight(obs, memory)
    if f:
        if say:
            f["say"] = say
        return f
    if say:
        memory["_say"] = say
    if site is not None:
        # defuse
        sn = SITE_NODE.get(site)
        fuse_left = None
        if obs.get("fuse") is not None:
            fuse_left = (obs["fuse"] - obs.get("turn", 0)) * 0.2
        if sn is not None and (me.get("use_site") == site or _near(me, sn, 12.0)):
            need = 1.0 if me.get("defuse_kit") else 5.0
            if fuse_left is None or fuse_left > need - 0.4:
                return {"action": ["use"]}
            return {"action": ["wait"]}
        if sn is not None and _near(me, sn, 40.0):
            # close but not on node: walk onto site node
            return _nav(obs, memory, [sn], None, "defclose" + site)
        if sn is not None:
            if memory.get("def_stuck_node") == me.get("node") and memory.get("def_stuck", 0) > 6:
                for alt in (1609, 1646, 1725, 1432, 1509, 1393):
                    if not _near(me, alt, 16.0):
                        return _nav(obs, memory, [alt, sn], None, "defalt" + site + str(alt))
            if memory.get("def_last") == me.get("node"):
                memory["def_stuck"] = memory.get("def_stuck", 0) + 1
            else:
                memory["def_stuck"] = 0
                memory["def_last"] = me.get("node")
            return _nav(obs, memory, [sn], None, "defuse_" + site, knife=True)
    home_route, look = CT_HOME[mid]
    u = _try_util(obs, memory, CT_UTIL, mid)
    if u:
        return u
    for row in CT_UTIL:
        if row[0] == mid and not memory.get("u_%s_%s" % (row[2], row[3])):
            stop = CT_STOP.get(mid)
            if stop is not None and not _near(me, stop, 22.0):
                act = _nav(obs, memory, home_route, look, "home", knife=True)
                if say:
                    act["say"] = say
                return act
            break
    if memory.get("rot") and site is None:
        rr = (CT_ROT_A if memory["rot"] == "A" else CT_ROT_B).get(mid)
        if rr:
            rroute, rlook = rr
            act = _nav(obs, memory, rroute, rlook, "rot" + memory["rot"] + str(mid), knife=True)
            if say:
                act["say"] = say
            return act
    act = _nav(obs, memory, home_route, look, "home", knife=True)
    if say:
        act["say"] = say
    return act


def decide(obs, memory):
    me = obs["me"]
    mid = me.get("id", 0)
    side = me.get("side", 0)
    phase = obs.get("phase")
    for msg in obs.get("radio", []):
        txt = msg.get("text", "")
        if msg.get("sender") == obs.get("captain_id"):
            pl = _plan_of(txt)
            if pl:
                memory["plan"] = pl
                nm = memory.get("match_memory")
                if not isinstance(nm, dict):
                    nm = {}
                    memory["match_memory"] = nm
                nm["saw_call"] = 1
                cr = (obs.get("match") or {}).get("round")
                nm["call_round"] = cr
                if cr is not None:
                    pl0 = nm.get("plans")
                    if not isinstance(pl0, dict):
                        pl0 = {}
                        nm["plans"] = pl0
                    pl0[str(cr)] = memory["plan"]
    nm = _mm_update(obs, memory, side)
    if obs.get("turn") == 0:
        memory["first"] = 1
        if side == 0:
            # default B; silent captain + 6 straight T losses -> own fallback to A
            rnd0 = (obs.get("match") or {}).get("round")
            called_this = nm is not None and nm.get("call_round") == rnd0
            if nm is not None and not called_this:
                # self-adjust: pick the site with fewer consecutive T losses (cap 6 -> flip)
                loss = nm.get("loss") or {}
                la = int(loss.get("A") or 0); lb = int(loss.get("B") or 0)
                memory["plan"] = "A" if (la < lb and lb >= 6) else "B"
            elif called_this:
                # captain called this round's site (buy-phase ATTACK/PLAN X): keep it
                memory["plan"] = memory.get("plan") or "B"
            else:
                memory["plan"] = "B"
            if nm is not None and rnd0 is not None:
                pl = nm.get("plans")
                if not isinstance(pl, dict):
                    pl = {}
                    nm["plans"] = pl
                pl[str(rnd0)] = memory["plan"]
    if phase == "buy":
        b = _buy(obs, memory, mid, side)
        say = None
        if side == 0 and mid == obs.get("captain_id") and obs.get("turn") == 0:
            match = obs.get("match") or {}
            plan = memory.get("force_plan") or "A"
            if match.get("mode") == "pro" and not memory.get("force_plan"):
                nm = memory.setdefault("match_memory", {})
                prev = match.get("previous")
                if prev and nm.get("round") != prev.get("round"):
                    nm["loses"] = nm.get("loses", 0) + 1 if prev.get("winner") != match.get("team") else 0
                    nm["round"] = prev.get("round")
                if nm.get("loses", 0) >= 1:
                    nm["site"] = "B" if nm.get("site", "A") == "A" else "A"
                    nm["loses"] = 0
                nm.setdefault("site", "B")
                plan = nm["site"]
            memory["plan"] = plan
        out = {}
        if b:
            out["action"] = b
        return out
    # live
    for msg in obs.get("radio", []):
        txt = msg.get("text", "")
        if msg.get("sender") == obs.get("captain_id"):
            pl = _plan_of(txt)
            if pl:
                memory["plan"] = pl
                nm2 = memory.get("match_memory")
                if not isinstance(nm2, dict):
                    nm2 = {}
                    memory["match_memory"] = nm2
                nm2["saw_call"] = 1
                cr2 = (obs.get("match") or {}).get("round")
                nm2["call_round"] = cr2
                if cr2 is not None:
                    pl1 = nm2.get("plans")
                    if not isinstance(pl1, dict):
                        pl1 = {}
                        nm2["plans"] = pl1
                    pl1[str(cr2)] = memory["plan"]
    if side == 0:
        tn = obs.get("turn", 0)
        if tn == 10 and mid == obs.get("captain_id"):
            memory["plan"] = memory.get("plan") or "B"
            a = _decide_t(obs, memory, mid, obs.get("site"))
            a["say"] = "ATTACK " + memory["plan"]
            return a
        if tn == 10 and mid != obs.get("captain_id"):
            return {"action": ["wait"]}
    site = obs.get("site")
    n = len(obs.get("teammates", [])) + (1 if me.get("hp") else 0)
    obs["_alive"] = n
    if side == 0:
        return _decide_t(obs, memory, mid, site)
    return _decide_ct(obs, memory, mid, site)

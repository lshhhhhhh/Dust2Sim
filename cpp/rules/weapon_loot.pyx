"""Round-local weapon objects. Positions are the victim's actual feet, not NAV centres."""
import math
import cover
from bodies import SCALE
from game import TICK_MS
from loadout import WEAPONS, weapon_side
from cs2_map import STEP


# CS2 2000955, scripts/weapons.vdata (decoded UTF-8, LF)
# SHA256 cc04aa26fd8d4a34119df7c4b7f4f29c7ebe0c7862ce78e0a2a753642502ba0a
# m_flDeployDuration, m_flDisallowAttackAfterReloadStartDuration, seconds.
# All eight have m_bReserveAmmoAsClips=true. Keep the exact source precision,
# round UP once to the simulation's first legal integer millisecond.
TIMING_SECONDS = {
    "AK-47":        (1.0,      2.466667),
    "M4A4":         (1.133333, 3.066667),
    "MAC-10":       (1.0,      2.566667),
    "MP9":          (1.2,      2.133333),
    "Glock-18":     (1.0,      2.266667),
    "USP-S":        (1.0,      2.2),
    "Desert Eagle": (1.0,      2.2),
    "AWP":          (1.266667, 3.666667),
}
DEPLOY_MS = {k: math.ceil(v[0]*1000) for k,v in TIMING_SECONDS.items()}
RELOAD_MS = {k: math.ceil(v[1]*1000) for k,v in TIMING_SECONDS.items()}
# Older consumers only know the minimum draw time. New consumers use the
# weapon-specific table or the individual player's ready window.
DRAW_TICKS = min(DEPLOY_MS.values()) // TICK_MS


def lock_weapon(game, u, *, reload=False, pickup=False):
    """Keep the same sub-tick firing clock for direct shots and reactive holds."""
    name = WEAPONS[u["gun"]].names[weapon_side(u)]
    delay = (RELOAD_MS if reload else DEPLOY_MS)[name]
    uid = u["id"]
    start = (game.turn + int(pickup)) * TICK_MS
    until = max(game.next_shot_ms[uid], start + delay)
    game.next_shot_ms[uid] = until
    u["ready"] = max(u["ready"], until // TICK_MS)
    # A shot has an offset inside a tick. Draw, reload, pickup and throw
    # commands start at a boundary and must wait for the next whole tick.
    u["weapon_action_turn"] = (until + TICK_MS - 1) // TICK_MS
    if reload:
        u["reload_at"] = u["ready"]
    elif u["gun"] == u["primary"]:
        u.pop("undrawn_primary", None)


def switch_delay(u):
    """First decision window containing a legal shot, relative to the switch."""
    return DEPLOY_MS[WEAPONS[u["gun"]].names[weapon_side(u)]] // TICK_MS


def leave(game, u, gun, kind):
    variant = weapon_side(u, gun)
    item = dict(id=game.next_weapon_id, gun=gun, gun_side=variant,
                name=WEAPONS[gun].names[variant], node=u["pos"], pos=tuple(game.coordinate(u)),
                ammo=u["ammo"][gun], reserve=u["reserve"][gun])
    game.next_weapon_id += 1
    game.ground_weapons[item["id"]] = item
    game.weapon_events.append(dict(item, kind=kind, seat=u["id"]))


def on_death(game, u):
    # Drop one weapon. The dead avatar's inventory is a read-only death
    # snapshot for shot attribution. wallet() discards it at settlement.
    leave(game, u, u["primary"] or u["secondary"], "drop")


def _near(feet, pos):
    return math.dist(feet, pos) <= STEP and cover.clear(cover.eye(feet), cover.eye(pos))


def seen(game, u):
    if not game.ground_weapons or not u["hp"] or u["blind_until"] > game.turn:
        return []
    from league import in_view
    feet = game.coordinate(u)
    eye = cover.eye(feet)
    items = []
    for item in game.ground_weapons.values():
        pos = item["pos"]
        near = _near(feet, pos)
        if not near:
            if not in_view(feet, u["yaw"], pos):
                continue
            target = (pos[0], pos[1], pos[2]+6/SCALE)
            if not cover.clear(eye, target) or (game.smoke and cover.obscured(eye, target, game.optical_smoke())):
                continue
        items.append(dict(item, in_reach=near))
    return items


def _take(game, u, item, auto, busy):
    gun, side = item["gun"], item["gun_side"]
    slot = WEAPONS[gun].slot
    old = u[slot]
    if old:
        leave(game, u, old, "swap")
        del u["ammo"][old], u["reserve"][old]
    u[slot] = gun
    if side != u["side"] and WEAPONS[gun].names[0] != WEAPONS[gun].names[1]:
        u[slot+"_side"] = side
    else:
        u.pop(slot+"_side", None)
    u["ammo"][gun], u["reserve"][gun] = item["ammo"], item["reserve"]
    # Do not rewrite the weapon of a shot just fired, interrupt an objective,
    # or cancel a reload when running over a rifle with a pistol in hand.
    if slot == "primary":
        u.pop("undrawn_primary", None)
    if not auto or not busy:
        u["gun"] = gun
        if not auto:
            u.pop("knife", None)
    if auto and (busy or u.get("knife")):
        u["undrawn_primary"] = True
    else:
        # Pickup happens after movement at the END of the current tick.
        # Start the full deployment interval at the next decision boundary.
        lock_weapon(game, u, pickup=True)
    game.weapon_events.append(dict(item, kind="pickup", seat=u["id"], auto=auto))
    game.events.append(f'{u["id"]} 号拾取 {item["name"]}')


def collect(game, orders):
    if not game.ground_weapons:
        return
    # Resolve requests against the same pre-swap pile. Explicit orders have
    # priority, then actual distance, then rotating seat priority for ties.
    requests = []
    for u in game.units:
        uid = u["id"]
        if not u["hp"]:
            continue
        action = orders.get(uid, ["wait"])
        auto = action[0] != "pickup"
        if auto and u["primary"]:
            continue
        busy = (u["throwing"] or u["reload_at"] > game.turn
                or u.get("change_after_throw", 0) > game.turn
                or u["hands_after_throw"] > game.turn or u["gun_after_throw"] > game.turn
                or action[0] in ("shoot", "use", "switch", "reload")
                or any(s[0]==uid for s in game.shots))
        if not auto and (u["blind_until"] > game.turn or busy or u["ready"] > game.turn
                         or u.get("weapon_action_turn", 0) > game.turn):
            continue
        feet = game.coordinate(u)
        for number, item in game.ground_weapons.items():
            if auto:
                if WEAPONS[item["gun"]].slot != "primary":
                    continue
            elif number != action[1] or number >= game.first_new_weapon:
                continue
            if _near(feet, item["pos"]):
                requests.append((auto, math.dist(feet,item["pos"]),
                                 (uid-game.turn-game.priority_offset)%10, number, uid, bool(busy)))
    taken = set()
    for auto, _, _, number, uid, busy in sorted(requests):
        if uid in taken or number not in game.ground_weapons:
            continue
        item = game.ground_weapons.pop(number)
        _take(game, game.units[uid], item, auto, busy)
        taken.add(uid)

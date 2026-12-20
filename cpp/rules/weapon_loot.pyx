"""Round-local weapon objects. Positions are the victim's actual feet, not NAV centres."""
import math
import cover
from bodies import SCALE
from game import ticks
from loadout import WEAPONS, weapon_side
from map_dust2 import STEP


DRAW_TICKS = ticks(1)


def switch_delay(u):
    """A holstered pickup has not been drawn yet, even after a long run."""
    if u["gun"] == u["primary"] and u.pop("undrawn_primary", False):
        return DRAW_TICKS
    return 1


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
        u["ready"] = max(u["ready"], game.turn + 1 + DRAW_TICKS)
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
                or u["hands_after_throw"] > game.turn or u["gun_after_throw"] > game.turn
                or action[0] in ("shoot", "use", "switch", "reload")
                or any(s[0]==uid for s in game.shots))
        if not auto and (u["blind_until"] > game.turn or busy or u["ready"] > game.turn):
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

"""Two-second team shop. Seat numbers are absolute within the current side."""
from loadout import GRENADE_LIMITS, PRICES, TOTAL_GRENADES, WEAPONS, equip_sidearm, magazine, price, purchase

BUY_TICKS = 10
PRIMARY = frozenset(k for k, gun in WEAPONS.items() if gun.slot == "primary")
SIDEARMS = frozenset(k for k, gun in WEAPONS.items() if gun.slot == "secondary" and gun.price)
TRANSFERABLE = PRIMARY | SIDEARMS | GRENADE_LIMITS.keys()


def teammate_stock(unit):
    return {key: unit[key] for key in ("cash", "primary", "secondary", "primary_side", "secondary_side", *GRENADE_LIMITS)
            if key in unit}


def transfer(donor, receiver, item, buy):
    if donor is receiver or donor["side"] != receiver["side"] or not donor["hp"] or not receiver["hp"]:
        return "invalid_teammate"
    if item not in TRANSFERABLE:
        return "not_transferable"
    slot = WEAPONS[item].slot if item in WEAPONS else None
    if slot == "primary" and receiver["primary"] is not None:
        return "primary_filled"
    if slot == "secondary" and receiver["secondary"] != "pistol":
        return "secondary_filled"
    if not slot:
        if receiver[item] >= GRENADE_LIMITS[item]:
            return "item_full"
        if sum(receiver[k] for k in GRENADE_LIMITS) >= TOTAL_GRENADES:
            return "grenades_full"
    if buy:
        if donor["cash"] < price(donor["side"], item):
            return "insufficient_cash"
        donor["cash"] -= price(donor["side"], item)
    elif (donor[slot] != item if slot else not donor[item]):
        return "not_owned"
    if slot == "secondary":
        if buy:
            equip_sidearm(receiver, item)
        else:
            equip_sidearm(receiver, item, donor["ammo"][item], donor["reserve"][item])
            equip_sidearm(donor, "pistol")
    elif slot == "primary":
        receiver.pop("primary_side", None)
        if buy:
            rounds = magazine(item, receiver["side"])
            reserve = WEAPONS[item].reserve_clips[receiver["side"]] * rounds
        else:
            rounds = donor["ammo"].pop(item)
            reserve = donor["reserve"].pop(item)
            donor["primary"] = None
            if "primary_side" in donor:
                receiver["primary_side"] = donor.pop("primary_side")
            donor["gun"] = donor["secondary"]
        receiver.update(primary=item, gun=item)
        receiver["ammo"][item] = rounds
        receiver["reserve"][item] = reserve
    else:
        if not buy:
            donor[item] = donor[item] - 1 if item == "flash" else False
        receiver[item] = receiver[item] + 1 if item == "flash" else True
    return "delivered"


def shop_tick(game, orders):
    receipts, trades = [], []
    actors = []
    for unit in game.units:
        uid, side = unit["id"], unit["side"]
        action = orders.get(side, {}).get(uid, ["wait"])
        if not unit["hp"]:
            continue
        if action[0] == "buy":
            items = []
            purchase(unit, action[1:], items, primary_locked=uid in game.shop_primary)
            if any(item in PRIMARY and status == "bought" for item, status in items):
                game.shop_primary.add(uid)
            receipts.append(dict(seat=uid, items=items, cash=unit["cash"]))
        elif action[0] in ("give", "buy_for"):
            actors.append((uid, action))
    # Rotate the first local seat on each tick. A received item can only be
    # handed on by a seat that already owned that item when it placed its order.
    owned = {uid: (game.units[uid][WEAPONS[item].slot] == item if item in WEAPONS
                   else bool(game.units[uid].get(item))) for uid, (_, _, item) in actors}
    first = (game.priority_offset + game.turn) % 5
    for uid, (op, target, item) in sorted(actors, key=lambda row: (row[0] % 5 - first) % 5):
        donor = game.units[uid]
        if not 0 <= target < len(game.units) or target == uid or game.units[target]["side"] != donor["side"]:
            result = "invalid_teammate"
        elif item not in TRANSFERABLE:
            result = "not_transferable"
        elif op == "give" and not owned[uid]:
            result = "not_owned"
        else:
            result = transfer(donor, game.units[target], item, op == "buy_for")
        if result == "delivered" and item in PRIMARY:
            game.shop_primary.add(target)
            if op == "give":
                game.shop_primary.discard(uid)
        trades.append(dict(turn=game.turn, op=op, sender=uid, target=target, item=item, result=result))
    game.buy_receipts = receipts
    game.shop_trades = trades

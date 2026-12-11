"""Dust League shop and primary fire periods from CS2 build 2000950 weapons.vdata."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Weapon:
    names: tuple
    slot: str
    price: int
    magazine: int
    damage: int
    cycle_ms: tuple[int, int]  # Primary mode, T and CT respectively.
    accuracy: tuple
    reward: int
    moving_steadiness: int  # Percent of stationary accuracy at full movement speed.
    max_bodies: int
    retained_damage: float


WEAPONS = {
    "pistol": Weapon(("Glock-18", "USP-S"), "secondary", 0, 12, 30, (150,170), (.93,.82,.58), 300, 75, 2, .4),
    "smg": Weapon(("MAC-10", "MP9"), "primary", 1200, 24, 25, (75,70), (.95,.85,.53), 600, 85, 2, .5),
    "rifle": Weapon(("AK-47", "M4A4"), "primary", 2800, 25, 41, (100,90), (.97,.94,.83), 300, 35, 3, .65),
    "awp": Weapon(("AWP",)*2, "primary", 4750, 5, 135, (1455,1455), (.77,.95,.98), 100, 12, 4, .75),
}
GEAR = {"armor": 650, "flash": 200, "smoke": 300, "he": 300, "fire": 500, "defuse_kit": 400}
PRICES = {key: w.price for key,w in WEAPONS.items() if w.price} | GEAR
MAX_CASH = 16000
GRENADE_LIMITS = {"flash": 2, "smoke": 1, "he": 1, "fire": 1}
TOTAL_GRENADES = 4


def new_half(cash=800):
    # CS2 mp_starting_losses 1, so a half's first loss pays 1,900.
    return {"losses": 1, "players": [
        {"cash": cash, "primary": None, "secondary": "pistol", "armor": 0,
         "flash": 0, "smoke": False, "he": False, "fire": False, "defuse_kit": False} for _ in range(5)]}


def wallet(unit):
    keys = ("cash", "primary", "secondary", "armor", "flash", "smoke", "he", "fire", "defuse_kit")
    result = {key: unit[key] for key in keys}
    if not unit["hp"]:
        result.update(primary=None, secondary="pistol", armor=0, flash=0, smoke=False, he=False, fire=False, defuse_kit=False)
    return result


def issue_ammo(unit):
    # Saved accounts from the previous rules may carry a retired sidearm.
    unit["secondary"] = "pistol"
    guns = [key for key in (unit["primary"], unit["secondary"]) if key]
    unit["gun"] = guns[0]
    unit["ammo"] = {key: WEAPONS[key].magazine for key in guns}
    unit["reserve"] = {key: 3*WEAPONS[key].magazine for key in guns}


def purchase(unit, items, receipt=None, *, primary_locked=False):
    """Process the shopping list in priority order against the remaining cash and slots."""
    bought = False
    primary_bought = False
    for item in items:
        slot = "primary" if item in WEAPONS else item
        reason = "bought"
        if item not in PRICES:
            reason = "unknown_item"
        elif item == "defuse_kit" and unit["side"] != 1:
            reason = "wrong_side"
        elif item in GRENADE_LIMITS and unit[item] >= GRENADE_LIMITS[item]:
            reason = "item_full"
        elif item in GRENADE_LIMITS and sum(unit[k] for k in GRENADE_LIMITS) >= TOTAL_GRENADES:
            reason = "grenades_full"
        elif slot == "primary" and (primary_locked or primary_bought or unit[slot] == item):
            reason = "primary_filled"
        elif (item == "armor" and unit[item] >= 100) or (item == "defuse_kit" and unit[item]):
            reason = "item_full"
        elif unit["cash"] < PRICES[item]:
            reason = "insufficient_cash"
        else:
            if slot == "primary":
                unit[slot] = item
                primary_bought = True
            elif item == "flash":
                unit[item] += 1
            else:
                unit[item] = 100 if item == "armor" else True
            unit["cash"] -= PRICES[item]
            bought = True
        if receipt is not None:
            receipt.append([item, reason])
    if primary_bought:
        issue_ammo(unit)
    return bought or not items

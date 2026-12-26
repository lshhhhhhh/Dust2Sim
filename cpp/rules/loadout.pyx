"""Dust League shop, magazines, damage and primary fire periods from CS2 weapons.vdata."""
cimport mechanics as mech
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
    # CS2 2000952 weapons.vdata, T variant then CT variant. `price` and `magazine`
    # above stay single numbers for older scripts; the referee uses these.
    prices: tuple = (0, 0)
    magazines: tuple = (0, 0)
    reserve_clips: tuple = (0, 0)


WEAPONS = {
    "pistol": Weapon(("Glock-18", "USP-S"), "secondary", 0, 20, 30, (150,170), (.93,.82,.58), 300, 75, 2, .4,
                     (0, 0), (20, 12), (3, 2)),
    "smg": Weapon(("MAC-10", "MP9"), "primary", 1250, 30, 25, (75,70), (.95,.85,.53), 600, 85, 2, .5,
                  (1050, 1250), (30, 30), (3, 2)),
    "rifle": Weapon(("AK-47", "M4A4"), "primary", 2900, 30, 41, (100,90), (.97,.94,.83), 300, 35, 3, .65,
                    (2700, 2900), (30, 30), (3, 4)),
    "awp": Weapon(("AWP",)*2, "primary", 4750, 5, 135, (1455,1455), (.77,.95,.98), 100, 12, 4, .75,
                  (4750, 4750), (5, 5), (2, 2)),
    # Visible opponents use the fitted model. The legacy fallback and
    # through-player limits follow the shared sidearm rules.
    "deagle": Weapon(("Desert Eagle",)*2, "secondary", 700, 7, 53, (225,225), (.93,.82,.58), 300, 75, 2, .4,
                     (700, 700), (7, 7), (3, 3)),
}
# Per-hit damage from CS2 2000952 weapons.vdata, T variant then CT variant:
# (base damage, headshot multiplier, armor ratio, damage kept per 500 units).
# Checked against player_hurt damage in CS2 pro demos.
BALLISTICS = {
    "pistol": ((30, 4., .94, .85), (35, 4., 1.01, .91)),    # Glock-18, USP-S
    "smg": ((29, 4., 1.15, .80), (26, 4., 1.20, .87)),      # MAC-10, MP9
    "rifle": ((36, 4., 1.55, .98), (33, 4., 1.40, .97)),    # AK-47, M4A4
    "awp": ((115, 4., 1.95, .99), (115, 4., 1.95, .99)),
    "deagle": ((53, 3.9, 1.864, .85),)*2,
}
# CS2 hitgroup codes: 1 head, 2 chest, 3 stomach, 4/5 arms, 6/7 legs, 8 neck.
HITGROUP_MULTIPLIER = {2: 1., 3: 1.25, 4: 1., 5: 1., 6: .75, 7: .75}
ARMORED_GROUPS = {2, 3, 4, 5}          # the head is armored only with a helmet
# Share of hits by location for each gun class, from CS2 pro demos (provisional:
# where bullets land is aim, to be refitted with the shooting model).
HIT_LOCATIONS = {
    "pistol": {1: .36, 2: .44, 3: .10, 4: .02, 5: .05, 6: .015, 7: .015},
    "smg": {1: .26, 2: .50, 3: .09, 4: .01, 5: .085, 6: .025, 7: .03},
    "rifle": {1: .215, 2: .47, 3: .16, 4: .025, 5: .07, 6: .03, 7: .03},
    "awp": {1: .13, 2: .48, 3: .22, 4: .04, 5: .09, 6: .02, 7: .02},
    # 56 screened training hits with a half count per region. The
    # continuous item model also adjusts head share by recovery and range.
    "deagle": {g:(n+.5)/59.5 for g,n in enumerate((23,23,6,0,3,0,1),1)},
}


def bullet_damage(gun, side, group, distance, armor, helmet=False):
    """Health and armor loss of one CS2 bullet. Distance is in CS2 units."""
    base, head, ratio, keep = BALLISTICS[gun][side]
    multiplier = head if group in (1, 8) else HITGROUP_MULTIPLIER[group]
    protected_part = group in ARMORED_GROUPS or (helmet and group in (1, 8))
    cdef mech.Damage loss = mech.bullet(base, multiplier, keep, distance, ratio, armor, protected_part)
    return loss.hp, loss.armor


# "armor" is the vest; "helmet" is CS2 vest + helmet (350 when a full vest is already worn).
GEAR = {"armor": 650, "helmet": 1000, "flash": 200, "smoke": 300, "he": 300, "fire": 500, "defuse_kit": 400}
# Fire is the T Molotov (400) or the CT incendiary grenade (500).
SIDE_GEAR = ({"fire": 400}, {"fire": 500})
SIDE_PRICES = tuple({key: w.prices[side] for key,w in WEAPONS.items() if w.price} | GEAR | SIDE_GEAR[side]
                    for side in (0, 1))
# Older scripts read PRICES; it holds the dearer side's price so a plan never overspends.
PRICES = {key: max(SIDE_PRICES[0][key], SIDE_PRICES[1][key]) for key in SIDE_PRICES[0]}


def price(side, item):
    return SIDE_PRICES[side][item]


def magazine(gun, side):
    return WEAPONS[gun].magazines[side]
MAX_CASH = 16000
GRENADE_LIMITS = {"flash": 2, "smoke": 1, "he": 1, "fire": 1}
TOTAL_GRENADES = 4


def new_half(cash=800):
    # CS2 mp_starting_losses 1, so a half's first loss pays 1,900.
    return {"losses": 1, "players": [
        {"cash": cash, "primary": None, "secondary": "pistol", "armor": 0,
         "helmet": False, "flash": 0, "smoke": False, "he": False, "fire": False, "defuse_kit": False} for _ in range(5)]}


def weapon_side(unit, gun=None):
    """The variant belongs to the weapon. The owner's team never changes."""
    gun = gun or unit["gun"]
    return unit.get(WEAPONS[gun].slot+"_side", unit["side"])


def wallet(unit):
    keys = ("cash", "primary", "secondary", "armor", "helmet", "flash", "smoke", "he", "fire", "defuse_kit")
    result = {key: unit.get(key, False) for key in keys}
    if not unit["hp"]:
        result.update(primary=None, secondary="pistol", armor=0, helmet=False, flash=0, smoke=False, he=False, fire=False,
                      defuse_kit=False)
    else:
        for slot in ("primary", "secondary"):
            if result[slot] and slot+"_side" in unit:
                result[slot+"_side"] = unit[slot+"_side"]
    return result


def equip_sidearm(unit, item, rounds=None, reserve=None):
    """Replace one pistol slot without touching a rifle or its remaining rounds."""
    old = unit["secondary"]
    if unit["gun"] == old:
        unit["gun"] = item
    unit["secondary"] = item
    unit.pop("secondary_side", None)
    unit["ammo"].pop(old, None)
    unit["reserve"].pop(old, None)
    side = unit["side"]
    full = magazine(item, side)
    unit["ammo"][item] = full if rounds is None else rounds
    unit["reserve"][item] = full * WEAPONS[item].reserve_clips[side] if reserve is None else reserve


def issue_ammo(unit):
    sidearm = WEAPONS.get(unit.get("secondary"))
    if sidearm is None or sidearm.slot != "secondary":
        unit["secondary"] = "pistol"
    guns = [key for key in (unit["primary"], unit["secondary"]) if key]
    unit["gun"] = guns[0]
    unit["ammo"] = {key: magazine(key, weapon_side(unit,key)) for key in guns}
    unit["reserve"] = {key: WEAPONS[key].reserve_clips[weapon_side(unit,key)]*unit["ammo"][key] for key in guns}


def item_price(unit, item):
    """CS2 vest + helmet costs 350 over a full vest and 650 to refill a worn helmet's vest."""
    if item == "helmet":
        if unit.get("helmet"):
            return price(unit["side"], "armor")
        if unit["armor"] >= 100:
            return price(unit["side"], "helmet") - price(unit["side"], "armor")
    return price(unit["side"], item)


def purchase(unit, items, receipt=None, *, primary_locked=False):
    """Process the shopping list in priority order against the remaining cash and slots."""
    bought = False
    primary_bought = False
    for item in items:
        slot = WEAPONS[item].slot if item in WEAPONS else item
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
        elif slot == "secondary" and unit[slot] != "pistol":
            reason = "secondary_filled"
        elif ((item == "armor" and unit[item] >= 100) or (item == "defuse_kit" and unit[item])
              or (item == "helmet" and unit.get("helmet") and unit["armor"] >= 100)):
            reason = "item_full"
        elif unit["cash"] < item_price(unit, item):
            reason = "insufficient_cash"
        else:
            if item in WEAPONS and "ammo" not in unit:
                issue_ammo(unit)
            if slot == "primary":
                unit[slot] = item
                unit.pop("primary_side", None)
                primary_bought = True
            elif slot == "secondary":
                equip_sidearm(unit, item)
            elif item == "flash":
                unit[item] += 1
            elif item == "helmet":
                unit["cash"] -= item_price(unit, item)
                unit["armor"], unit["helmet"] = 100, True
                bought = True
                if receipt is not None:
                    receipt.append([item, reason])
                continue
            else:
                unit[item] = 100 if item == "armor" else True
            unit["cash"] -= item_price(unit, item)
            bought = True
        if receipt is not None:
            receipt.append([item, reason])
    if primary_bought:
        # A primary purchase must not replenish a previously handed-off pistol.
        unit["gun"] = gun = unit["primary"]
        side = unit["side"]
        full = magazine(gun, side)
        secondary = unit["secondary"]
        unit["ammo"] = {gun: full, secondary: unit["ammo"][secondary]}
        unit["reserve"] = {gun: full*WEAPONS[gun].reserve_clips[side], secondary: unit["reserve"][secondary]}
    return bought or not items

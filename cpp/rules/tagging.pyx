"""Bullet tagging measured on CS2 2000955. See docs/hit-response.md."""
from typing import NamedTuple


# weapons.vdata primary variants have the same flinch pair on both sides.
# m_flFlinchVelocityModifierLarge, m_flFlinchVelocityModifierSmall
FLINCH = {"rifle": (.4, .55), "deagle": (.4, .55), "pistol": (.5, .65),
          "smg": (0., 0.), "awp": (.35, .4)}

# Key is the victim's held-item run speed at impact. Columns are the
# measured scale, modifier floor and minimum running speeds for hits from
# SMG (floor), AWP, rifle/Deagle, pistol. No extrapolation across weapons.
RESPONSES = {
    200: (.57230770, .20000000, 35.0438, 35.0996, 40.3103,  50.8808),
    215: (.66461538, .21823529, 41.2352, 44.0602, 50.6402,  64.0174),
    225: (.72615385, .23588235, 46.7832, 50.5641, 58.1450,  73.5793),
    230: (.75692308, .24470588, 49.6863, 53.9766, 62.0851,  78.6050),
    240: (.81846154, .26235294, 55.7527, 61.1258, 70.3440,  89.1511),
    245: (.84923077, .27117647, 58.9166, 64.8634, 74.6642,  94.6740),
    250: (.88000000, .28000000, 62.1682, 68.7105, 79.1127, 100.3648),
}
SERVER_MS = 1000 / 64
RESPONSE_MS = 2 * SERVER_MS
SETTLE_MS = 7 * SERVER_MS
RECOVERY = .4        # +.00625 per 64 Hz tick
REPEAT_RECOVERY = .35  # fitted from pairs with different inter-hit intervals


class Tag(NamedTuple):
    time: float
    raw: float
    base: float
    minimum: float


def hit(previous, ms, gun, held):
    large, small = FLINCH[gun]
    raw = large
    if previous is not None:
        recovered = previous.raw + REPEAT_RECOVERY*(ms-previous.time)/1000
        raw -= small * max(0., 1.-recovered)
    scale, floor, v0, v1, v2, v3 = RESPONSES[held]
    base = max(floor, raw*scale)
    # Interpolate the short initial dip for partially recovered bursts.
    lo, v = floor, v0
    for high, speed in ((.35*scale,v1), (.4*scale,v2), (.5*scale,v3)):
        if base <= high:
            v += (speed-v)*(base-lo)/(high-lo)
            break
        lo, v = high, speed
    return Tag(ms, max(raw, floor/scale), base, v/held)


def ratio(tag, ms):
    """Ground speed as a fraction of the current weapon limit."""
    elapsed = max(0., ms-tag.time-RESPONSE_MS)
    value = tag.base + RECOVERY*elapsed/1000
    if elapsed < SETTLE_MS:
        value -= (tag.base-tag.minimum)*(1.-elapsed/SETTLE_MS)
    return min(1., value)

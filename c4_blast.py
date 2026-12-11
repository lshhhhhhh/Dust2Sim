"""Dust II standing-player C4 health loss, sampled on the referee's movement grid."""
from collections import defaultdict
from functools import lru_cache
import gzip
import math

import cover
from map_dust2 import ASSETS, XYZ


@lru_cache(maxsize=1)
def _field():
    values = gzip.decompress((ASSETS / "c4-health.bin.gz").read_bytes())
    if len(values) != 2 * len(XYZ):
        raise ValueError("C4 damage table does not match the navigation grid")
    cells = defaultdict(list)
    for i, (x, y, _) in enumerate(XYZ):
        cells[math.floor(x / 24), math.floor(y / 24)].append(i)
    return values, cells


def health_loss(site, point, anchor):
    values, cells = _field()
    column = {"A": 0, "B": 1}[site]
    if math.dist(point, XYZ[anchor]) < 0.001:
        return values[2 * anchor + column]
    # A moving body can leave its route anchor. Interpolate at its actual feet
    # using samples on the same side of walls, taking overlapping floors into account.
    x, y = (math.floor(v / 24) for v in point[:2])
    neighbors = sorted((math.dist(point, XYZ[i]), i)
                       for a in range(x-1, x+2) for b in range(y-1, y+2)
                       for i in cells.get((a, b), ()))
    total = weight = 0.
    visible = 0
    for distance, i in neighbors:
        if distance < 0.001:
            return values[2 * i + column]
        if not cover.clear(cover.eye(point), cover.eye(XYZ[i])):
            continue
        w = 1. / distance**2
        total += w * values[2 * i + column]
        weight += w
        visible += 1
        if visible == 4:
            break
    return math.floor(total / weight + .5) if weight else values[2 * anchor + column]

"""Short-distance movement over reversible standing-hull traces in CS2 units."""
from array import array
from functools import lru_cache
import gzip
import hashlib
import math
import sys
from typing import NamedTuple

from bodies import SCALE
from locomotion import ACCELERATE, FRICTION, STOP_SPEED, STEP_MS, WALK_RATIO, Rail, edge
from map_dust2 import ASSETS, EDGES, XYZ


SPACING = 8
SAMPLES = 24
DIRECTIONS = tuple((math.cos(i * math.pi / 8), math.sin(i * math.pi / 8)) for i in range(16))
raw = gzip.decompress((ASSETS / "lateral-heights.bin.gz").read_bytes())
if raw[:32] != hashlib.sha256((ASSETS / "navigation.json").read_bytes()).digest():
    raise ValueError("Lateral traces belong to a different navigation mesh")
HEIGHTS = array("h")
HEIGHTS.frombytes(raw[32:])
del raw
if sys.byteorder != "little":
    HEIGHTS.byteswap()
if len(HEIGHTS) != len(XYZ) * len(DIRECTIONS) * SAMPLES:
    raise ValueError("Incomplete standing-hull traces")


@lru_cache(maxsize=8192)
def heights(node, direction):
    start = (node * 16 + direction) * SAMPLES
    row = [0.]
    for h in HEIGHTS[start:start + SAMPLES]:
        if h == -32768:
            break
        row.append(h / 16)
    return tuple(row)


def bounds(node, axis):
    return (-(len(heights(node, (axis + 8) % 16)) - 1) * SPACING,
            (len(heights(node, axis)) - 1) * SPACING)


class Offset(NamedTuple):
    node: int
    axis: int
    offset: float
    velocity: float

    @property
    def a(self): return self.node
    @property
    def b(self): return self.node
    @property
    def fraction(self): return 0.

    def point(self):
        x, y, z = XYZ[self.node]
        dx, dy = DIRECTIONS[self.axis]
        row = heights(self.node, self.axis if self.offset >= 0 else (self.axis + 8) % 16)
        sample = abs(self.offset) / SPACING
        left = min(int(sample), len(row) - 1)
        rise = row[left] + (row[min(left + 1, len(row) - 1)] - row[left]) * (sample - left)
        return x + dx * self.offset / SCALE, y + dy * self.offset / SCALE, z + rise / SCALE

    def stopped(self):
        return self._replace(velocity=0.)


class Request(NamedTuple):
    axis: int
    target: float
    focus: int | None
    walking: bool


def valid(args):
    return (len(args) in (2, 3) and args[0] in ("left", "right")
            and type(args[1]) in (int, float) and 0 < args[1] <= sys.float_info.max
            and (len(args) == 2 or type(args[2]) is int and 0 <= args[2] < len(XYZ)))


def anchor_for(state):
    if 0 < state.fraction < 1 and state.a not in EDGES[state.b]:
        return state.b
    return state.node


def request(state, yaw, side, distance, focus, walking):
    # Use the anchor as the reference for an aimed strafe. Repeated orders that
    # keep looking at the same point stay on the same physical strip.
    if focus is not None:
        x, y, _ = XYZ[anchor_for(state)]
        tx, ty, _ = XYZ[focus]
        if (x, y) != (tx, ty):
            yaw = math.degrees(math.atan2(ty - y, tx - x))
    axis = math.floor((yaw + 90) / 22.5 + .5) % 16
    delta = float(distance) if side == "right" else -float(distance)
    origin = 0.
    if isinstance(state, Offset) and (axis - state.axis) % 8 == 0:
        if axis != state.axis:
            delta = -delta
        axis, origin = state.axis, state.offset
    return Request(axis, origin + delta, focus, walking)


def drive(position, velocity, target, speed_limit, maximum, low, high):
    dt = STEP_MS / 1000
    drag = FRICTION * max(STOP_SPEED, abs(velocity)) * dt
    coast = math.copysign(max(0., abs(velocity)-drag), velocity)
    if target is None:
        next_speed = coast
    else:
        change = ACCELERATE * maximum * dt
        remaining = target - position
        braking_speed = math.sqrt(change**2 + 2 * ACCELERATE * maximum * abs(remaining)) - change
        desired = math.copysign(min(speed_limit, braking_speed), remaining)
        next_speed = coast + max(-change, min(change, desired - coast))
    dest = position + (velocity + next_speed) * .5 * dt
    if target is not None and (abs(dest - target) < .05 or (dest - target) * (position - target) < 0):
        return target, 0.
    if dest <= low or dest >= high:
        return max(low, min(high, dest)), 0.
    return dest, next_speed


def advance(state, order, rejoin, maximum, cap):
    """One fixed physics interval. The request is made once at the decision boundary."""
    if not isinstance(state, Offset):
        if order is None:
            return None, False
        anchor = anchor_for(state)
        if 0 < state.fraction < 1:
            length = edge(state.a, state.b)[0]
            end = 0. if anchor == state.a else length
            pos, speed = drive(state.fraction * length, state.velocity, end,
                               maximum * WALK_RATIO, maximum, 0., length)
            if pos != end:
                return Rail(state.a, state.b, pos / length, speed), False
            return Rail(anchor, anchor, 0., 0.), False
        state = Offset(anchor, order.axis, 0., 0.)

    low, high = bounds(state.node, state.axis)
    if rejoin or (order is not None and state.axis != order.axis):
        target = 0.
    elif order is not None:
        target = order.target
    else:
        target = None
    end = max(low, min(high, target)) if target is not None else None
    pos, speed = drive(state.offset, state.velocity, end, cap, maximum, low, high)
    blocked = target != end and pos == end
    if pos == 0. and speed == 0.:
        return Rail(state.node, state.node, 0., 0.), blocked
    return state._replace(offset=pos, velocity=speed), blocked


def status(state, order):
    if not isinstance(state, Offset):
        return None
    low, high = bounds(state.node, state.axis)
    return dict(anchor=state.node, axis_yaw=state.axis * 22.5, offset=round(state.offset, 3),
                bounds=[low, high], target=order.target if order and order.axis == state.axis else None)

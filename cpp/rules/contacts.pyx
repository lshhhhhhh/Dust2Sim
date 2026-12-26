"""Continuous standing-hull contacts during one movement interval, in radar units."""
import math
import _dust2sim_physics as physics

from bodies import HEIGHT, WIDTH

EXTENTS = (WIDTH, WIDTH, HEIGHT)
ZERO = (0., 0., 0.)
EPS = 1e-9


def travel(point, velocity, time):
    return tuple(p + v*time for p,v in zip(point,velocity))


def first_contact(a, va, b, vb, duration):
    """Entry into the relative open box. Return all tied entry faces at a corner."""
    return physics.first_contact(a, va, b, vb, duration, WIDTH, HEIGHT, EPS)


def solve(starts, ends, alive, allow_slide):
    """Preserve index order and pass map-dependent slide checks to the caller."""
    return physics.solve(starts, ends, alive, allow_slide, WIDTH, HEIGHT, EPS, math.dist)


def sample(path, fraction):
    for t,point,v in reversed(path):
        if t <= fraction:
            return travel(point,v,fraction-t), v
    return path[0][1:]

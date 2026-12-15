"""Tracking-error research model. Game coordinates throughout."""
import math

def clip(v,bound):
    return max(-bound,min(bound,v))

def center(params,motion,previous):
    velocity=clip(motion,40.)
    base=params[0]*velocity
    if previous is None:
        return base
    last_error,last_motion=previous
    return base+params[1]*clip(last_error,48.)+params[2]*clip(last_motion,40.)


def index(number,distance):
    return 2*(min(number,3)-1)+int(distance>748)


def distribution(spec,number,distance,motion,previous):
    phase=int(number>1)
    offset=center(spec["coef"][phase],motion,previous)
    bucket=index(number,distance)
    spread=spec["noise"][bucket]
    if previous is not None and spec.get("linked") and bucket>=2:
        spread=spec["linked"][bucket-2]
    return [offset+x for x in spread]

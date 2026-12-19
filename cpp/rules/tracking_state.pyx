"""Private Dust2Sim per-seat random streams, advanced only by completed eligible shots."""
import math
import random
from tracking import distribution


def wrapped(angle):
    return (angle+180.)%360.-180.


def displacement(frames,ms,a,b,distance):
    def bearing(t):
        before=next((p for p in reversed(frames) if p[0]<=t),None)
        after=next((p for p in reversed(frames) if p[0]-25<t<=p[0]),None)
        if before is None or after is None or after[0]-before[0]>25:
            return None
        part=(t-before[0])/max(1,after[0]-before[0])
        def xy(i):
            left=before[1][i]
            right=after[1][i]
            if not (left[2] and right[2]):
                return None
            return tuple(x+part*(y-x) for x,y in zip(left[0][:2],right[0][:2]))
        v=xy(b)
        u=xy(a)
        if not u or not v:
            return None
        return -math.degrees(math.atan2(v[1]-u[1],v[0]-u[0]))
    earlier=bearing(ms-125.)
    latest=bearing(ms-31.25)
    if earlier is None or latest is None:
        return None
    return math.radians(wrapped(latest-earlier))*distance


class Tracker:
    def __init__(self,model,seed):
        self.model=model
        self.seed=seed
        self.last={}
        self.random={}
        self.active=False
        self.pending=None

    def start(self):
        self.pending=None
        self.active=True

    def values(self,frames,ms,a,b,gun,number,distance,default):
        # Keep player-facing estimates identical across experimental arms.
        if not self.active:
            return default
        if self.pending is not None:
            raise AssertionError("two primary probability calls for the same event")
        move=displacement(frames,ms,a,b,distance)
        if move is None:
            return default
        pair=None
        last=self.last.get(a)
        if (last and last[1:3]==(b,gun) and number>1 and 0<ms-last[0]<=250):
            pair=last[3:5]
        table=distribution(self.model,number,distance,move,pair)
        rng=self.random.get(a)
        if rng is None:
            rng=random.Random(f"dust2sim:tracking:{self.seed}:{a}")
            self.random[a]=rng
        # Draw only on the game resolution path. Roll back on cancellation.
        state=rng.getstate()
        z=rng.choice(table)
        self.pending=(a,(ms,b,gun,z,move,pair is not None),state)
        return (abs(z),)

    def finish(self,a,ok):
        self.active=False
        if ok:
            self.last.pop(a,None)
        if self.pending is not None:
            actor,record,prior=self.pending
            assert actor==a
            if ok:
                self.last[a]=record
            else:
                self.random[a].setstate(prior)
        self.pending=None

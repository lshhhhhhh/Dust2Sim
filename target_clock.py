"""One visual focus per Dust2Sim actor. No new player command or RNG draw."""
from dataclasses import dataclass
import math
import cover
import league


@dataclass
class Focus:
    other: int
    start: int
    gap: float
    distance: float
    deadline: int
    last: int
    cause: str
    fired: bool = False


def delay(config,gap,distance):
    """Median first-action time. Stay within the observed one-second window."""
    if config["model"]=="fixed":
        z=config["params"][0]
    else:
        a=math.log1p(min(53.14,abs(gap))/8.)
        d=math.log2(max(1.,min(8.,distance/300.)))/3.
        b,x,y,i=config["params"]
        z=b+a*x+d*(y+i*a)
    return min(config["horizon"],round(250.*math.exp(z)))


def sight(frame,actor,target):
    stamp,units,smoke=frame
    src,yaw,up,_=units[actor]
    dst,_,live,_=units[target]
    if not up or not live or not league.in_view(src,yaw,dst) or not cover.exposed(src,dst,smoke):
        return None
    dx,dy=dst[0]-src[0],dst[1]-src[1]
    gap=abs(league.delta_angle(math.degrees(math.atan2(dy,dx)),yaw)) if dx or dy else 0.
    return stamp,gap,math.hypot(dx,dy)*cover.SCALE


class Clock:
    def __init__(self,config):
        if (config["model"] not in ("fixed","interaction") or config["horizon"]!=1000 or
            len(config["params"])!=(1 if config["model"]=="fixed" else 4) or
            not all(math.isfinite(x) for x in config["params"]) or
            min(config["params"][1:],default=0)<0):
            raise ValueError("Unsupported Dust2Sim acquisition timing")
        self.config=config
        self.focus={}

    def request(self,frames,actor,target,blind_end):
        """Read the contiguous past on demand. Never arm all opponents in parallel."""
        now=frames[-1][0]
        new=sight(frames[-1],actor,target)
        if new is None or now<blind_end:
            return None
        prev=self.focus.get(actor)
        same=prev is not None and prev.other==target
        previous=prev.last if prev is not None else -1
        # A real shot between two movement samples owns attention up to that
        # time. Existing observation, bot latency and mechanical alignment run
        # concurrently. Only one focus survives a switch.
        start=max(blind_end,now-self.config["horizon"],previous)
        anchor=new
        contiguous=True
        for frame in reversed(frames):
            if frame[0]>=now:
                continue
            if frame[0]<=previous or frame[0]<start:
                break
            old=sight(frame,actor,target)
            if old is None:
                contiguous=False
                break
            anchor=old
        if same and contiguous and previous>=blind_end and previous>=now-self.config["horizon"]:
            prev.last=now
            return prev
        stamp,gap,dist=anchor
        ready=stamp+delay(self.config,gap,dist)
        # If an off-centre contact was visible for a long time before it
        # was selected, prior sight cannot pay for a turn that has not begun.
        if stamp<now:
            _,curr,d=new
            ready=max(ready,now+delay(self.config,curr,d)-delay(self.config,0.,d))
        cause="reappear" if same else ("switch" if prev and previous>=now-2000 else "fresh")
        focus=Focus(target,stamp,gap,dist,ready,now,cause)
        self.focus[actor]=focus
        return focus

    def mark(self,actor,target,now,visual):
        prev=self.focus.get(actor)
        if visual and prev and prev.other==target:
            prev.last=now
            prev.fired=True
        else:
            # A heard-location or unsupported shot has no visual lock.
            self.focus[actor]=Focus(-1,now,0.,0.,now,now,"other",True)

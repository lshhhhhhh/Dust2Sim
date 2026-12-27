"""One visual focus per Dust2Sim actor. No new player command or RNG draw."""
cimport mechanics as mech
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
    gun: str = None
    turn_floor: int = 0


def delay(config,gap,distance,gun=None):
    """Median first-action time. Stay within the observed one-second window."""
    if gun=="awp_peek" and "awp_hold" in config:
        return round(config["awp_hold"]["moving_median_ms"])
    if gun=="awp" and "awp_hold" in config:
        clock=config["awp_hold"]
        base,dist,angle=clock["params_ms"]
        value=base+dist*math.log2(max(80.,min(3000.,distance))/748.)+angle*math.log1p(min(5.,gap))
        return round(max(clock["min_ms"],min(clock["max_ms"],value)))
    if config["model"]=="fixed":
        z=config["params"][0]
    else:
        b,x,y,i=config["params"]
        z=mech.acquisition(gap,distance,b,x,y,i)
    scale=config.get("weapon_time_scale",{}).get(gun,1.)
    return min(config["horizon"],round(250.*math.exp(z)*scale))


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
        scales=config.get("weapon_time_scale",{})
        if (config["model"] not in ("fixed","interaction") or config["horizon"]!=1000 or
            len(config["params"])!=(1 if config["model"]=="fixed" else 4) or
            not all(math.isfinite(x) for x in config["params"]) or
            not isinstance(scales,dict) or
            any(not isinstance(k,str) or type(v) not in (int,float) or not math.isfinite(v) or v<=0
                for k,v in scales.items()) or
            min(config["params"][1:],default=0)<0):
            raise ValueError("Unsupported Dust2Sim acquisition timing")
        self.config=config
        self.focus={}

    def request(self,frames,actor,target,blind_end,gun=None):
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
            # Drawing another weapon does not erase time already spent aiming.
            # Once fired, an uninterrupted lock needs no more acquisition.
            if not prev.fired and prev.gun!=gun:
                prev.deadline=max(prev.turn_floor,prev.start+delay(self.config,prev.gap,prev.distance,gun))
                prev.gun=gun
            prev.last=now
            return prev
        stamp,gap,dist=anchor
        ready=stamp+delay(self.config,gap,dist,gun)
        turn_floor=0
        # If an off-centre contact was visible for a long time before it
        # was selected, prior sight cannot pay for a turn that has not begun.
        if stamp<now:
            _,curr,d=new
            # The minimum turn itself is shared. Subtracting two weapon-scaled
            # times after the horizon cap could make a slower weapon turn faster.
            turn_floor=now+delay(self.config,curr,d)-delay(self.config,0.,d)
            ready=max(ready,turn_floor)
        cause="reappear" if same else ("switch" if prev and previous>=now-2000 else "fresh")
        focus=Focus(target,stamp,gap,dist,ready,now,cause,gun=gun,turn_floor=turn_floor)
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

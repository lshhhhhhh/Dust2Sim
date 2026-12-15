"""Small, deterministic Dust2Sim modifiers for visible-opponent rolls."""
import math


def adjust(p,offset):
    if offset==0. or p<=0. or p>=1.:
        return p
    return p/(p+(1.-p)*math.exp(-offset))


def profile(spec,name,number,distance):
    curve=spec["profiles"].get(name)
    if curve is None:
        return 0.,0.
    if number<1:
        raise ValueError("index must be positive")
    hit,head,d_hit,d_head=curve[min(int(number),len(curve))-1]
    d=math.log2(max(80.,min(3000.,distance))/748.)
    return hit+d*d_hit,head+d*d_head


def weights(original,head_delta):
    if head_delta==0:
        return original
    total=sum(original.values())
    new=total*adjust(original[1]/total,head_delta)
    other=(total-new)/(total-original[1])
    return {g:new if g==1 else w*other for g,w in original.items()}


def tracking_gap(spec,name,depth,distance,gap):
    if (not spec["tracking_enabled"] or gap is None or depth<3 or
            distance<=748 or name not in spec["tracking"]):
        return gap
    early,late=spec["tracking"][name]
    offset=early+(late-early)*min(1.,(depth-3)/3.)
    reference=math.degrees(math.atan2(offset,distance))
    blend=min(1.,(distance-748.)/376.)*min(1.,(depth-2)/2.)
    return gap+blend*max(0.,reference-gap)


class Sequence:
    """A burst follows the actor and item. Tracking also requires the same contact."""
    def __init__(self,limit):
        self.limit=limit
        self.last={}

    def read(self,key,now,target):
        old=self.last.get(key)
        if old is None or now-old[0]>self.limit:
            return 1,1
        if now<old[0]:
            raise ValueError("shot clock went backwards")
        return old[1]+1,old[2]+1 if target is not None and old[3]==target else 1

    def commit(self,key,now,target):
        number,tracking=self.read(key,now,target)
        self.last[key]=(now,number,tracking,target)

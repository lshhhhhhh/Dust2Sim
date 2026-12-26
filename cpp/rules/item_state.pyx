"""Continuous state for virtual Dust2Sim items. Times are simulator milliseconds.

State is per seat and loadout slot. Neither state includes an opponent id,
a hit result, a lineup, a score, a counter of kills or a future action.
"""
import math

ZERO=(0.,0.)


def advance(item,after,elapsed):
    """Read the two residuals before the next action, without consuming history."""
    if elapsed<0:
        raise ValueError("game clock went backwards")
    if elapsed==0 or after==ZERO:
        return after
    index,extra=after
    hold=item["hold"]
    decay=item["decay"]
    rates=item["rates"]
    next_index=index*math.exp(-decay*max(0.,elapsed-hold))
    # Integrate the changing penalty rate up to each index band crossing.
    # The observer clock may run between gameplay ticks. Never round elapsed.
    area=rates[0]*elapsed
    for level in range(2,6):
        if index<level:
            break
        if rates[level-1]!=rates[level-2]:
            duration=min(elapsed,hold+math.log(index/level)/decay)
            area+=duration*(rates[level-1]-rates[level-2])
    new_extra=extra*math.exp(-area)
    return (0. if next_index<1e-6 else next_index,0. if new_extra<1e-6 else new_extra)


def consume(before):
    # Excess is normalized by the game's one-action increment, not a chance.
    return before[0]+1.,before[1]+1.


def basis(values,kind):
    idx,extra=values
    x=[1.]
    if kind in ("index","joint","ordinal"):
        n=min(9.,1.+idx)
        x.extend((math.log(n),math.tanh((n-2.5)/1.25),math.exp(-.5*((n-5.)/2.)**2)))
    if kind in ("penalty","joint"):
        x.append(math.log1p(min(extra,5.)))
    return x


def coefficients(model,name,before):
    a=b=c=d=0.
    for factor,(h,g,hd,gd) in zip(basis(before,model["kind"]),model["weights"][name],strict=True):
        a+=factor*h
        b+=factor*g
        c+=factor*hd
        d+=factor*gd
    return a,b,c,d


def modifier(model,name,before,distance):
    if name not in model["weights"]:
        return 0.,0.
    a,b,c,d=coefficients(model,name,before)
    r=math.log2(max(80.,min(3000.,distance))/748.)
    return a+r*c,b+r*d


class Ledger:
    def __init__(self,spec):
        self.items=spec["items"]
        self.records={}

    def read(self,key,name,when):
        old=self.records.get(key)
        if old is None or name not in self.items or old[0]!=name:
            return ZERO
        return advance(self.items[name],old[2],when-old[1])

    def commit(self,key,name,when):
        if name in self.items:
            self.records[key]=(name,when,consume(self.read(key,name,when)))


def check(spec,names):
    if spec["version"]!=1 or set(spec["items"])!=set(names):
        raise ValueError("wrong game item set")
    for item in spec["items"].values():
        if (len(item["rates"])!=5 or not all(math.isfinite(v) and v>0. for v in
                (item["decay"],item["hold"],*item["rates"]))):
            raise ValueError("invalid game recovery coefficients")
    if "model" in spec:
        model=spec["model"]
        if model["kind"] not in ("index","joint","penalty") or set(model["weights"])!=set(names):
            raise ValueError("invalid game calibration")
        for weights in model["weights"].values():
            if len(weights)!=len(basis(ZERO,model["kind"])) or any(len(row)!=4 or
                    not all(map(math.isfinite,row)) for row in weights):
                raise ValueError("invalid calibration dimensions")

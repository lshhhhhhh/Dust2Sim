from league import bearing
from loadout import PRICES
from map_dust2 import GUARDS, SITES, XY


def decide(obs, memory):
    me = obs["me"]
    if not me["hp"]:
        return {}
    uid, side = me["id"], me["side"]
    if obs["phase"] == "buy":
        if uid%5==4 and me["primary"]!="awp" and me["cash"] >= PRICES["awp"]:
            items = ["awp"]
        elif not me["primary"] and me["cash"] >= 2800:
            items = ["rifle"]
        elif not me["primary"] and me["cash"] >= 1200:
            items = ["smg"]
        else:
            items = ["armor"] if me["cash"] >= 650 and me["armor"] < 100 else []
        return {"action":["buy",*items]}
    plan = memory.setdefault("site","B" if uid%5 in (0,1,2) else "A")
    captain = obs.get("captain_id", side*5)
    # Keep the order across ticks so one broadcast changes the route until the next call.
    for message in obs["radio"]:
        if message["text"] in ("ATTACK A","ATTACK B","DEFEND A","DEFEND B"):
            plan = memory["site"] = message["text"][-1]
            if message["sender"] == captain:
                break
    site = obs["site"] or plan
    goal = SITES[site] if side == 0 or obs["site"] else GUARDS[site][uid%5]
    if side == 0 and obs.get("dropped_c4") is not None:
        goal = obs["dropped_c4"]
    foes = [c for c in obs["contacts"] if c["side"] != side]
    response = {}
    if uid == captain and obs["turn"] == 1:
        response["say"] = ("ATTACK " if side == 0 else "DEFEND ")+plan
    can_use = (side == 0 and not obs["site"] and me.get("has_c4",True)) or (side == 1 and obs["site"])
    if me["use_site"]==site and can_use:
        action = ["use"]
    elif not me["ammo"][me["gun"]]:
        action = ["reload"] if me["reserve"][me["gun"]] else ["switch"]
    elif foes and obs["turn"] >= me["ready"]:
        nearest = min(foes,key=lambda c:sum((a-b)**2 for a,b in zip(me["pos"],c["pos"])))
        action = ["shoot",nearest["id"]]
    elif me.get("smoke_cues") and obs["turn"] >= me["ready"]:
        action = ["watch_exit",me["smoke_cues"][0]]
    elif me["node"] != goal:
        action = ["move",goal]
    else:
        action = ["look",(int(me["yaw"])+35)%360]
    response["action"] = action
    return response


import math

# Inferno nodes (points.json / board entrances, build 2000952)
SPREAD_B=[4547,7610,4314,2165,7710]
STAGE_B=[5820,5795,3122,532,908]
SPREAD_A=[1406,1432,1646,6796,1725]
N = {
 "A":1406,"B":4547,"bAngle":4029,"listen":6823,"half":3667,"car":6906,"topB":6970,
 "bottom":908,"logsEdge":1162,"bracket":3473,"peek":5550,"pitHide":7481,"lane":3643,
 "front":6796,"hay":1509,"door":1670,"coffinsPeek":4947,"secondTop":1843,"firstTop":1852,
 "pitLip":4295,"grave":1725,"motoN":7390,"ctSpawn":2210,
}
RADAR = {1406:(999,650),4547:(681,120),4029:(729,231),6823:(672,308),3667:(603,385),
 6906:(726,210),6970:(727,179),908:(590,440),3473:(880,621),7481:(1126,763),6796:(990,672),
 4947:(677,32),1843:(650,172),4334:(1138,768)}

def _idx(me):
    return me["id"] % 5

def _dist(a,b):
    return math.hypot(a[0]-b[0], a[1]-b[1])

def _zone(pos):
    if pos is None: return None
    x,y = pos[0], pos[1]
    if y < 360 and x < 880: return "B"
    if x > 840 and y > 430: return "A"
    if y < 430: return "B"
    return "M"

def _enemies(obs):
    me = obs["me"]
    out=[]
    for c in obs.get("contacts",[]):
        if c.get("side") != me["side"] and c.get("exposure",0) > 0:
            out.append(c)
    return out

def _team_mode(obs):
    me=obs["me"]
    cashes=[me["cash"]]+[tm.get("cash",0) for tm in obs.get("teammates",[])]
    avg=sum(cashes)/max(1,len(cashes))
    prim=sum(1 for x in [me]+list(obs.get("teammates",[])) if x.get("primary"))
    if prim>=3: return "FULL"
    if avg>=3300: return "FULL"
    if avg<1200: return "PISTOL"
    if avg>=1900: return "FORCE"
    return "ECO"

def _buy(obs, memory):
    me = obs["me"]; cash = me["cash"]; side = me["side"]; idx=_idx(me)
    mode = memory.get("buy_mode") or _team_mode(obs)
    has_primary = me.get("primary") is not None
    # R7 safeguard: captain cash alone must not ECO-label a rich gunless seat.
    # If personally gunless with >=4000, a mislabelled ECO/FORCE still buys full rifle kit.
    if not has_primary and cash >= 4000 and mode in ("ECO", "FORCE"):
        mode = "FULL"
    has_armor = me.get("armor",0) > 0
    items=[]
    if has_primary:
        if not me.get("helmet") and cash>=1000 and not has_armor:
            items.append("helmet"); cash-=1000
        elif not me.get("helmet") and cash>=350 and has_armor:
            items.append("helmet"); cash-=350
        elif not has_armor and cash>=650:
            items.append("armor"); cash-=650
    elif mode=="PISTOL":
        if cash>=650: items.append("armor"); cash-=650
    elif mode=="ECO":
        if cash>=(2700 if side==0 else 2900)+650:
            items+=["rifle","armor"]; cash-=(3350 if side==0 else 3550)
        elif cash>=1600: items.append("armor"); cash-=650
    elif mode=="FORCE":
        if cash>=(2900 if side==1 else 2700)+650:
            items+=["rifle","armor"]; cash-=(3550 if side==1 else 3350)
        elif cash>=(1250 if side==1 else 1050)+650:
            items+=["smg","armor"]; cash-=(1900 if side==1 else 1700)
        elif cash>=650:
            items.append("armor"); cash-=650
    else:  # FULL
        tm_avg = sum(tm.get("cash",0) for tm in obs.get("teammates",[]))/max(1,len(obs.get("teammates",[])))
        if cash >= 6800 and idx==2 and tm_avg>=3000:
            items += ["awp","helmet"]; cash -= 5750
        elif cash >= (2900 if side==1 else 2700) + 650:
            items += ["rifle","armor"]; cash -= (3550 if side==1 else 3350)
        elif cash >= (2900 if side==1 else 2700):
            items += ["rifle"]; cash -= (2900 if side==1 else 2700)
        elif cash >= (1250 if side==1 else 1050) + 650:
            items += ["smg","armor"]; cash -= (1900 if side==1 else 1700)
        elif cash>=650:
            items.append("armor"); cash-=650
    if not has_primary and not any(x in items for x in ("rifle","smg","awp")) and mode in ("ECO",):
        return items
    want=[]
    if side==0:
        want = [["smoke","flash"],["smoke","fire"],["flash","he"],["flash","smoke"],["fire","flash"]][idx]
    else:
        want = [["he","flash"],["fire","smoke"],["smoke","flash"],["flash","smoke"],["smoke","flash"]][idx]
    if mode=="PISTOL": want=[]
    prices={"smoke":300,"flash":200,"he":300,"fire":400 if side==0 else 500}
    have={"smoke":me.get("smoke"),"flash":me.get("flash",0),"he":me.get("he"),"fire":me.get("fire")}
    for w in want:
        if have.get(w): continue
        p_ = prices[w]
        if cash>=p_:
            items.append(w); cash-=p_
    if "armor" in items and mode=="FULL" and cash>=350:
        items.append("helmet"); cash-=350
    if side==1 and not me.get("defuse_kit") and idx in (0,3) and (me.get("primary") or "rifle" in items or "smg" in items) and cash>=400:
        items.append("defuse_kit"); cash-=400
    return items

def decide(obs, memory):
    me = obs["me"]; turn = obs["turn"]; phase = obs["phase"]
    idx = _idx(me); side = me["side"]
    board = obs.get("board") or memory.get("board_cache")
    if obs.get("board"):
        memory["board_cache"] = {"site_nodes": obs["board"].get("site_nodes"), "entrances": obs["board"].get("entrances"), "utility": obs["board"].get("utility")}
        memory["lineups"] = obs["board"].get("utility",{}).get("lineups",{})
    ent = (memory.get("board_cache") or {}).get("entrances") or {}
    sites = (memory.get("board_cache") or {}).get("site_nodes") or {"A":N["A"],"B":N["B"]}
    A_NODE = sites.get("A", N["A"]); B_NODE = sites.get("B", N["B"])
    BANANA = ent.get("banana",6751); TOPMID = ent.get("top_mid",3496); SHORT = ent.get("short",6498)
    APPS = ent.get("apartments",1198); BALC = ent.get("balcony",3873); ARCH = ent.get("arch",7090)
    PIT = ent.get("pit",4334); LIB = ent.get("library",2061); CTN = ent.get("ct",7842)

    # ---- match memory: captain plan ----
    mm = memory.get("match_memory")
    if not isinstance(mm, dict): mm = {}
    rnd = obs.get("match",{}).get("round",1)
    if turn==0:
        # update T loss streak from previous
        prev = obs.get("match",{}).get("previous")
        if side==0 and prev and mm.get("counted") != prev.get("round"):
            lost = prev.get("winner") != obs["match"]["team"]
            mm["losses"] = (mm.get("losses",0)+1) if lost else 0
            mm["counted"]=prev.get("round")
        if side==0 and idx==0:
            mm.setdefault("site","B")
        memory["match_memory"]=mm

    # radio intake: plan/buy/def only from captain (captain_id), ENEMY/DOWN from anyone
    cap_id = obs.get("captain_id")
    cap_alive = any(tm.get("id")==cap_id for tm in obs.get("teammates",[]))
    for msg in obs.get("radio",[]):
        txt = msg.get("text","")
        from_cap = (msg.get("sender")==cap_id)
        if from_cap and txt=="GO":
            memory["go"]=True
        elif from_cap and txt in ("ATTACK A","ATTACK B","PLAN A","PLAN B"):
            memory["plan"]=txt[-1]  # literal: ATTACK A must be reachable (self-audit fix)
        elif from_cap and txt.startswith("BUY "):
            memory["buy_mode"]=txt.split()[-1]
        elif from_cap and txt in ("DEF 212","DEF 4B"):
            memory["def_mode"]=txt
        elif (txt.startswith("SWITCH") or txt=="SWITCH") and (from_cap or not cap_alive):
            # captain orders only while captain alive; if captain is down, accept a teammate fallback SWITCH
            parts=txt.split()
            other=parts[-1] if len(parts)>=2 and parts[-1] in ("A","B") else ("A" if memory.get("plan","B")=="B" else "B")
            memory["plan"]=other; memory["wi"]=0; memory["wi_since"]=turn; memory["switched"]=True
        elif txt.startswith("ENEMY "):
            parts=txt.split()
            if len(parts)>=2 and parts[1] in ("A","B"):
                memory["enemy_site"]=parts[1]; memory["enemy_turn"]=turn
        elif txt.startswith("ENEMY") and len(txt)>=7 and txt[-1] in ("A","B"):
            memory["enemy_site"]=txt[-1]; memory["enemy_turn"]=turn
        elif txt in ("DEFEND A","DEFEND B"):
            memory["enemy_site"]=txt[-1]; memory["enemy_turn"]=turn
    # track enemy deaths via killfeed
    ed = memory.setdefault("enemy_dead",[])
    for ev in obs.get("killfeed",[]):
        v=ev.get("victim")
        if isinstance(v,int) and (v>=5 if side==0 else v<5) and v not in ed:
            ed.append(v)
    if idx==0 and turn==0 and phase=="buy":
        pass

    # ---- dead: report once ----
    if not me["hp"]:
        if obs.get("site"):
            return {}
        if not memory.get("reported_down") and turn >= me.get("radio_ready",0):
            memory["reported_down"]=True
            z = memory.get("last_enemy_zone") or _zone(me.get("pos"))
            if z in ("A","B"):
                return {"say": f"ENEMY {z}"}
            return {"say": f"DOWN {me['node']}"}
        return {}

    say=None
    if phase=="buy":
        is_cap = (me["id"]==obs.get("captain_id"))
        if turn==0 and is_cap:
            memory["buy_mode"]=_team_mode(obs); memory["bought"]=True
            items=_buy(obs,memory)
            out={}
            if items: out["action"]=["buy"]+items
            out["say"]="BUY "+memory["buy_mode"]
            if side==0: memory["plan"]=mm.get("site","B")
            if side==1:
                memory["stack_b"] = (rnd % 4 == 0)
                memory["def_mode"] = "DEF 4B" if memory["stack_b"] else "DEF 212"
            return out
        if turn==5 and is_cap and side==0:
            return {"say":"ATTACK "+mm.get("site","B")}
        if turn>=1 and not memory.get("bought"):
            memory["bought"]=True
            items=_buy(obs,memory)
            if items: return {"action":["buy"]+items}
            return {}
        return {}

    # live: remember plan default
    if side==0:
        plan = memory.get("plan") or mm.get("site","B")
    else:
        plan = None

    ens = _enemies(obs)
    if ens:
        z=_zone(ens[0].get("pos"))
        if z: memory["last_enemy_zone"]=z
        # spot report (throttled per person)
        if turn>=me.get("radio_ready",0) and memory.get("last_spot_turn",-99) < turn-40 and z in ("A","B"):
            # only defenders / or T before plant report; avoid spam in fight: report if not already fighting long
            memory["last_spot_turn"]=turn
            say=f"ENEMY {z}"

    # blind: don't shoot blindly
    blind = turn < me.get("blind_until",0)

    planted = obs.get("site")
    # carrier: plant if no enemy close
    if side==0 and not planted and me.get("has_c4") and me.get("use_site"):
        close = any(_dist(me["pos"], e.get("pos",(9999,9999)))<85 for e in ens)
        if not close and (me["use_site"]==memory.get("plan","B") or turn>300):
            return {"action":["use"]}
    # combat first
    if ens and not blind:
        # defuse-sound targets have exposure 0, excluded; visible only here
        best = max(ens, key=lambda c: (c.get("hit_pct",0), c.get("exposure",0)))
        gun = me.get("gun")
        ammo = me.get("ammo",{}).get(gun,1)
        if ammo==0:
            if me.get("reserve",{}).get(gun,0)>0:
                return {"action":["reload"]}
            return {"action":["switch"]}
        out={"action":["shoot", best["id"]]}
        if say: out["say"]=say
        return out
    # defuse sound shooting (T guarding plant)
    if obs.get("site") and side==0:
        for c in obs.get("contacts",[]):
            if c.get("source")=="defuse_sound" and c.get("side")!=side:
                if me.get("ammo",{}).get(me.get("gun"),1)>0 and not blind:
                    return {"action":["shoot", c["id"]]}
    if planted and side==0:
        fuse_left = (obs.get("fuse") or 9999) - turn
        _lone = not obs.get("teammates")
        _heard = obs.get("defuse_sounds") or any(c.get("source")=="defuse_sound" for c in obs.get("contacts",[]))
        # G035 fix: earlier alarm version fired every tick (teammates>=1) and camped me exposed on site.
        # Now: sound->move as before; lone guard also moves proactively at fuse_left<180 (covers unheard defuse, G033 R08 second defuse)
        if _heard or (_lone and fuse_left < 180):
            if not ens and (not _lone or fuse_left < 180):
                return {"action":["move", A_NODE if planted=="A" else B_NODE]}
    if me.get("in_fire"):
        # leave fire toward objective guard
        dest = B_NODE if (side==1 and (obs.get("site")=="B")) else A_NODE if side==1 else (B_NODE if plan=="B" else A_NODE)
        return {"action":["move", dest]}

    if me.get("throwing"):
        return {"action":["wait"]}
    # reload when safe and low
    gun=me.get("gun"); ammo=me.get("ammo",{}).get(gun,99)
    mag={"pistol":12,"smg":30,"rifle":30,"awp":5,"deagle":7}.get(gun,30)
    if not ens and ammo<=max(2,mag//5) and me.get("reserve",{}).get(gun,0)>0 and turn>=me.get("ready",0):
        return {"action":["reload"]}

    # pickup better gun in reach
    for item in obs.get("ground_weapons",[]):
        if item.get("in_reach") and item.get("ammo",0)>0:
            if me.get("primary") is None and item.get("gun") in ("rifle","smg","awp"):
                return {"action":["pickup", item["id"]]}
            if me.get("primary")=="smg" and item.get("gun")=="rifle":
                return {"action":["pickup", item["id"]]}

    planted = obs.get("site")
    # plant / defuse
    if side==0 and not planted:
        if me.get("has_c4") and me.get("use_site"):
            # plant at planned site if matches, or any site if late
            if me["use_site"]==plan or turn>350:
                return {"action":["use"]}
        if obs.get("dropped_c4") is not None and not me.get("has_c4"):
            dc = obs["dropped_c4"]
            node = dc.get("node") if isinstance(dc, dict) else dc
            if isinstance(node, int):
                # R6 lesson: do not dry-rush dropped C4 past banana gunline.
                # idx4 throws its scheduled car entry flash first, then strafes
                # to the pack while facing the B entry (car) threat direction.
                if (plan=="B" and not memory.get("switched") and not memory.get("entry_flash")
                        and me.get("flash",0)>0 and not me.get("throwing")
                        and turn>=82 and turn>=me.get("next_throw_turn",0) and me["pos"][1]<520):
                    memory["entry_flash"]=True
                    return {"action":["flash", N["car"]]}
                if plan=="B" and not memory.get("switched") and me["pos"][1]<600:
                    return {"action":["strafe", node, N["car"]]}
                return {"action":["move", node]}
    if side==1 and planted:
        if me.get("use_site")==planted or me["node"] in (A_NODE,B_NODE):
            site_node = A_NODE if planted=="A" else B_NODE
            near_ids=[me["id"]]+[tm["id"] for tm in obs.get("teammates",[]) if tm.get("node")==site_node]
            if me["id"]==min(near_ids):
                return {"action":["use"]}
            return {"action":["hold", site_node]}

    # utility: assigned lineups
    lineups = me.get("lineups",[]) or []
    thrown = memory.setdefault("thrown",[])
    def try_lineup(names):
        for nm in names:
            if nm in lineups and nm not in thrown:
                row=(memory.get("lineups") or {}).get(nm)
                if not row: continue
                kind=row["kind"]
                has = me.get("smoke") if kind=="smoke" else me.get("fire") if kind=="fire" else me.get("he") if kind=="he" else (me.get("flash",0)>0 if kind=="flash" else False)
                if has and not me.get("throwing") and turn>=me.get("next_throw_turn",0):
                    thrown.append(nm)
                    return {"action":[kind, row["target"]]}
        return None

    # save gun in clearly lost 1v3+ with no plant
    if not planted and not obs.get("teammates") and len(memory.get("enemy_dead",[]))<=2 and turn>380:
        far = B_NODE if (side==1 and memory.get("enemy_site")=="A") else A_NODE if side==1 else STAGE_B[idx]
        if side==0: far = 6593 if plan=="B" else TOPMID
        if me["node"]==far:
            return {"action":["hold", far]}
        return {"action":["move", far]}
    # ---- T logic ----
    if side==0:
        target_node = B_NODE if plan=="B" else A_NODE
        if planted:
            # post-plant holds
            if plan=="B" or planted=="B":
                holds=[(SPREAD_B[0],CTN),(SPREAD_B[1],CTN),(SPREAD_B[2],N["door"]),(SPREAD_B[3],CTN),(N["topB"],B_NODE)]  # G038 falsified on-site hold (died exposed, still last); revert to topB. Keep fuse<180 lone move for unheard-defuse case only.
            else:
                holds=[(N["grave"],ARCH),(SPREAD_A[1],SHORT),(PIT,SHORT),((A_NODE),ARCH),(1461,ARCH)]
            dest,watch=holds[idx]
            if me["node"]==dest:
                return {"action":["hold",watch]}
            return {"action":["strafe",dest,watch]}
        # fallback adaptation: after >=3 straight T losses, if captain maybe_switch never fired
        # (wiped/held before its window), this seat calls SWITCH A once late-round.
        if (not planted and plan=="B" and not memory.get("switched")
                and mm.get("losses",0)>=3 and turn>=160 and len(obs.get("teammates",[]))<=2
                and all(tm.get("id")!=cap_id for tm in obs.get("teammates",[]))):  # only if captain down: no override of live captain
            # only commit the pivot once the radio call can actually be sent; if on
            # cooldown, hold position unflagged and retry next tick (no silent solo switch)
            if turn<me.get("radio_ready",0):
                return {"action":["wait"]}
            memory["switched"]=True; memory["plan"]="A"; plan="A"; memory["wi"]=0; memory["wi_since"]=turn
            target_node=A_NODE
            return {"action":["wait"],"say":"SWITCH A"}
        # abort if target looks stacked (3+ seen in target zone, not yet deep)
        if ens and not memory.get("switched"):
            tz = "B" if plan=="B" else "A"
            ids = memory.setdefault("stack_ids",[])
            for e in ens:
                if _zone(e.get("pos"))==tz and e["id"] not in ids: ids.append(e["id"])
            deep = me["pos"][1]<230 if plan=="B" else _dist(me["pos"],(999,650))<55
            # self-audit/captain order: NO self-initiated SWITCH call here. Stack info is only
            # tracked; plan changes come from captain orders, or the captain-down fallback above.
            pass
        # direct smokes (smoke range 900, no lineup source needed)
        if not planted:
            smk=None
            if plan=="B" and me.get("smoke") and me["pos"][1]<600 and not me.get("throwing") and turn>=me.get("next_throw_turn",0):
                if idx==0 and "B_CT_SMOKE" not in thrown: smk=("B_CT_SMOKE",7838)
                elif idx==1 and "B_COFFINS_SMOKE" not in thrown: smk=("B_COFFINS_SMOKE",2438)
            if plan=="A" and me.get("smoke") and me["pos"][0]>450 and not me.get("throwing") and turn>=me.get("next_throw_turn",0):
                if idx==0 and "MID_LONG_SMOKE" not in thrown: smk=("MID_LONG_SMOKE",3595)
                elif idx==1 and "A_MOTO_SMOKE" not in thrown: smk=("A_MOTO_SMOKE",7389)
                elif idx==3 and "A_HAY_SMOKE" not in thrown: smk=("A_HAY_SMOKE",3985)
            if smk:
                thrown.append(smk[0])
                return {"action":["smoke", smk[1]]}
        # pre-plant utility windows
        u=None
        if plan=="B":
            if idx==2: u=try_lineup(["BANANA_CAR_FIRE"])
            if idx==0: u=try_lineup(["B_CT_SMOKE","B_SITE_SMOKE"])
            if idx==1: u=try_lineup(["B_COFFINS_SMOKE"])
            if idx==3: u=try_lineup(["T_STONE_POP_FLASH","BANANA_FLASH"])
            if idx==4: u=try_lineup(["B_DARK_FIRE","B_FIRST_HE"])
        else:
            if idx==0: u=try_lineup(["MID_LONG_SMOKE","A_MOTO_SMOKE","T_MID_SMOKE"])
            if idx==1: u=try_lineup(["A_LONG_SMOKE","A_ARCH_SMOKE"])
            if idx==2: u=try_lineup(["A_PIT_FIRE","A_MINI_FIRE","A_MINI_HE"])
            if idx==3: u=try_lineup(["A_HAY_SMOKE","APPS_FLASH"])
            if idx==4: u=try_lineup(["A_LIBRARY_SMOKE","BOILER_FLASH"])
        if u:
            if say: u["say"]=say
            return u
        # entry flash just before execute
        if not memory.get("entry_flash") and me.get("flash",0)>0 and not me.get("throwing") and turn>=me.get("next_throw_turn",0):
            if plan=="B" and idx in (1,3,4) and ((turn>=82 if idx==4 else turn>=73) or memory.get("go")) and me["pos"][1]<520:
                memory["entry_flash"]=True
                return {"action":["flash", N["car"]]}
            if plan=="A" and idx in (0,3) and turn>=88 and me["pos"][0]>700:
                memory["entry_flash"]=True
                return {"action":["flash", N["front"]]}
        # waypoints: distinct staging nodes per player to avoid body-block jams
        if plan=="B":
            stage=STAGE_B[idx]
            wps=[stage, SPREAD_B[idx], B_NODE]
            watch=N["car"]
        else:
            routes=[[TOPMID,SHORT,SPREAD_A[0],A_NODE],[5918,ARCH,SPREAD_A[1],A_NODE],[SHORT,SPREAD_A[2],A_NODE],[APPS,SPREAD_A[3],A_NODE],[TOPMID,ARCH,SPREAD_A[4],A_NODE]]
            wps=routes[idx]; watch=SHORT if idx!=3 else BALC
        wi=memory.get("wi",0)
        if wi>=len(wps): wi=len(wps)-1
        while wi < len(wps)-1 and (me["node"]==wps[wi] or _dist(me["pos"], RADAR.get(wps[wi],(9999,9999)))<14):
            wi+=1; memory["wi_since"]=turn
        if turn-memory.get("wi_since",turn)>100 and wi < len(wps)-1:
            wi+=1; memory["wi_since"]=turn
        # watchdog: same movement node >180 turns -> force advance (anti stall)
        if memory.get("last_node")==me["node"]:
            memory["same_node"]=memory.get("same_node",0)+1
        else:
            memory["last_node"]=me["node"]; memory["same_node"]=0
        if memory.get("same_node",0)>180 and wi < len(wps)-1 and turn>200:
            wi+=1; memory["same_node"]=0; memory["wi_since"]=turn
        if turn>215:
            wi=len(wps)-1
        memory["wi"]=wi
        dest=wps[wi]
        if me.get("has_c4"):
            dest=target_node
        elif dest==target_node:
            dest=wps[-2]
            if me["node"]==dest:
                entry_watch = CTN if plan=="B" else ARCH
                return {"action":["hold",entry_watch]}
        exec_turn = 85 if plan=="B" else 100
        if obs.get("match",{}).get("round",1)==1: exec_turn=0
        if wi>=1 and turn < exec_turn and not ens and not memory.get("go"):
            # wait at staging for smokes/flashes to land
            return {"action":["hold",watch]}
        # anti-jam: if a teammate is within 18 units ahead, hold 1 tick instead of pushing into them (R9 G001 deadlock at node 911)
        for tm in obs.get("teammates",[]):
            tp=tm.get("pos")
            if tp and _dist(me["pos"], tp)<16:
                if me.get("has_c4"):
                    # G083 R1 frame fix: carrier at 1858 held forever by <16 jam vs seat3; strafe to plant node instead
                    return {"action":["strafe",target_node,watch]}
                return {"action":["hold",watch]}
        if me.get("move_blocked") and me["node"]!=dest:
            bc=memory.get("blocked_cnt",0)+1; memory["blocked_cnt"]=bc
            if bc>=3:
                # sidestep to break body-block, then resume
                memory["blocked_cnt"]=0
                return {"action":["strafe",dest,watch]}
            return {"action":["hold",watch]}
        else:
            memory["blocked_cnt"]=0
        if me["node"]==dest and dest==target_node:
            # at site: carrier plants handled above; others hold entry
            watch2 = N["car"] if plan=="B" else SHORT
            return {"action":["hold",watch2]}
        if wi==0 and plan=="B":
            out={"action":["walk",dest]}
        elif wi==0 and turn<60:
            out={"action":["walk",dest]}
        else:
            out={"action":["move",dest]}
        if say and turn>=me.get("radio_ready",0): out["say"]=say
        return out

    # ---- CT logic ----
    if memory.get("def_mode")=="DEF 4B":
        stack_b=True
    elif memory.get("def_mode")=="DEF 212":
        stack_b=False
    else:
        stack_b = memory.get("stack_b", (rnd % 4 == 0))
    if planted:
        dest = A_NODE if planted=="A" else B_NODE
        watch = SHORT if planted=="A" else N["car"]
        fu=try_lineup(["CT_B_ENTRY_FLASH","ARCH_FLASH","CT_SHORT_FLASH"])
        if fu and me["node"]!=dest: return fu
        if me["node"]==dest:
            return {"action":["hold",watch]}
        return {"action":["strafe",dest,watch]}
    # early banana utility
    u=None
    if idx==1: u=try_lineup(["CT_BANANA_FIRE"])
    if idx==0: u=try_lineup(["CT_BANANA_HE"])
    if idx==2: u=try_lineup(["CT_TOP_MID_SMOKE","MID_LONG_SMOKE"])
    if u and turn<120:
        return u
    # smoke banana on info
    if idx==1 and memory.get("enemy_site")=="B" and turn-(memory.get("enemy_turn",-999))<80:
        u2=try_lineup(["CT_B_ENTRY_SMOKE","CT_WALL_SMOKE"])
        if u2: return u2
    # guards: (dest, watch)
    if stack_b:
        guards=[(N["bAngle"],N["logsEdge"]),(N["listen"],N["half"]),(N["coffinsPeek"],N["door"]),(N["secondTop"],N["topB"]),(N["front"],N["hay"])]
    else:
        guards=[(N["bAngle"],N["logsEdge"]),(N["listen"],N["half"]),(ARCH,TOPMID),(N["pitHide"],N["lane"]),(1609,3873)]
    dest,watch=guards[idx]
    if idx==1 and turn>85 and not planted:
        dest,watch=(N["secondTop"],N["topB"])
    # rotation on enemy_site
    es=memory.get("enemy_site"); et=memory.get("enemy_turn",-999)
    if es in ("A","B") and turn-et<100:
        my_site = "B" if idx in (0,1) or (stack_b and idx in (2,3)) else "A"
        if es!=my_site:
            # mid rotates always; far anchor rotates only if fresh/multiple: idx2 and one far player
            if idx==2 or (turn-et<40 and idx in (3,4) and es=="A") or (idx==4 and es=="B"):
                if es=="A":
                    dest,watch=(N["front"],SHORT) if idx!=3 else (PIT,SHORT)
                    if idx==2: dest,watch=(ARCH,SHORT)
                else:
                    dest,watch=(N["listen"],N["half"]) if idx!=4 else (B_NODE,N["door"])
    if me["node"]==dest:
        out={"action":["hold",watch]}
        if say and turn>=me.get("radio_ready",0): out["say"]=say
        return out
    out={"action":["strafe",dest,watch]}
    if say and turn>=me.get("radio_ready",0): out["say"]=say
    return out


import json
import math
from utility_lineups import lineups_from, LINEUPS


def get_neighbors(node, adj):
    """Get neighbors of a node"""
    return adj.get(node, [])

def path_len(start, end, paths):
    """Get path length between two nodes using precomputed paths"""
    if start == end:
        return 0
    # paths[start][end] = next node
    if start not in paths or end not in paths[start]:
        return 999
    # Count steps
    cur = start
    steps = 0
    seen = set()
    while cur != end and cur in paths and end in paths[cur]:
        cur = paths[cur][end]
        steps += 1
        if cur in seen:
            return 999
        seen.add(cur)
    return steps

def build_paths(points):
    """Build next-node table from adjacency list"""
    adj = {}
    for pid, data in points.items():
        adj[pid] = data.get("neighbors", [])
    
    paths = {}
    for start in adj:
        paths[start] = {}
        # BFS from each node
        from collections import deque
        q = deque([start])
        visited = {start: None}
        while q:
            cur = q.popleft()
            for nb in adj.get(cur, []):
                if nb not in visited:
                    visited[nb] = cur
                    q.append(nb)
        # Build next-node table
        for end in visited:
            if end == start:
                paths[start][end] = end
                continue
            # Find first step from start to end
            nxt = end
            while visited[nxt] != start:
                nxt = visited[nxt]
            paths[start][end] = nxt
    
    return paths


def decide(obs, memory):
    me = obs["me"]
    turn = obs["turn"]
    phase = obs["phase"]
    side = me["side"]
    pid = me["id"]
    
    # Death handling
    if me["hp"] <= 0:
        if not memory.get("reported_death") and turn >= me.get("radio_ready", 0):
            memory["reported_death"] = True
            return {"say": f"X {me['node']}"}
        return {}
    
    # First tick
    if turn == 0:
        memory["lineups"] = obs["board"]["utility"].get("lineups", {})
        memory["site_nodes"] = obs["board"]["site_nodes"]
        # Build pathfinding table
        points_data = obs["board"].get("points", {})
        if points_data:
            memory["paths"] = build_paths(points_data)
        else:
            memory["paths"] = {}
        memory["prices"] = obs["board"]["prices"]
        memory["entrances"] = obs["board"].get("entrances", {})
        memory["enemy_alive"] = 5
        memory["said"] = -999
    
    # Killfeed tracking
    if obs.get("killfeed"):
        for ev in obs["killfeed"]:
            enemy_start = 5 if side == 0 else 0
            if ev["victim"] in range(enemy_start, enemy_start + 5):
                memory["enemy_alive"] = max(0, memory.get("enemy_alive", 5) - 1)
    
    # Radio - 按队长#5标准协议: ATTACK A/B, PLAN A/B, DEFEND A/B, ROTATE, GO
    for msg in obs.get("radio", []):
        text = msg["text"]
        if text.startswith("ATTACK ") or text.startswith("PLAN "):
            # 取末字母, 兼容多种格式
            last_char = text.strip()[-1].upper()
            if last_char in ("A", "B"):
                memory["target"] = last_char
        elif text.startswith("GO "):
            memory["target"] = text[3:]
        elif text.startswith("DEFEND "):
            memory["defend_target"] = text[7:].strip()
        elif text.startswith("HOLD"):
            memory["hold"] = True
    
    # Buy phase
    if phase == "buy":
        return buy_phase(obs, memory, turn)
    
    # Live
    if side == 0:
        return t_play(obs, memory)
    else:
        return ct_play(obs, memory)

def say(obs, memory, text):
    me = obs["me"]
    if obs["turn"] < memory.get("said", -999) + 20:
        return None
    if obs["turn"] < me.get("radio_ready", 0):
        return None
    memory["said"] = obs["turn"]
    return text

def buy_phase(obs, memory, turn):
    me = obs["me"]
    cash = me["cash"]
    side = me["side"]
    pid = me["id"]
    prices = memory["prices"]
    
    # Economy decision
    match = obs.get("match", {})
    prev = match.get("previous")
    notes = memory.get("match_memory", {})
    
    # Track loss streak
    if prev:
        won_last = prev["winner"] == match["team"]
        if won_last:
            notes["loss_streak"] = 0
        else:
            notes["loss_streak"] = notes.get("loss_streak", 0) + 1
    else:
        notes["loss_streak"] = 0
    
    memory["match_memory"] = notes
    loss_streak = notes.get("loss_streak", 0)
    
    # Full buy cost - 按队长统一规则
    # T方: cash>=3700→AK+头甲(+有余钱买闪/烟); 否则纯eco
    # CT方: cash>=3900→M4+头甲(+钳); 否则纯eco
    # 例外: 手枪局、半场最后一局(第12/24局)、加时、对方已12分→有多少买多少
    # 赢了手枪局的第2局: SMG+甲
    rifle_price = prices["rifle"]
    
    # 计算当前局数判断例外
    match = obs.get("match", {})
    rnd = match.get("round", 1)
    # 队长指令: R5 全员纯eco (CT方 round==5 → 不买任何东西)
    if side == 1 and rnd == 5:
        return {}
    # 队长指令: R14 T方全员纯eco (round==14 → 不买任何东西)
    if side == 0 and rnd == 14:
        return {}
    is_pistol = rnd in [1, 13, 25]  # 每半场第一局手枪
    is_last_half = rnd in [12, 24]  # 半场最后一局
    is_overtime = rnd >= 25
    enemy_score = match.get("enemy_score", 0)
    enemy_at_matchpoint = enemy_score >= 12
    
    exception_round = is_pistol or is_last_half or is_overtime or enemy_at_matchpoint
    
    # 赢手枪局后第二局: SMG+甲
    prev = match.get("previous")
    won_prev = prev and prev["winner"] == match["team"]
    second_round_after_pistol = rnd in [2, 14] and won_prev and prev.get("reason", "") == "bomb_defused"  # 简化: 第2/14局
    
    if side == 0:  # T
        full_cost = 3700
        if exception_round:
            full_cost = 1000  # 有多少买多少
    else:  # CT
        full_cost = 3900
        if exception_round:
            full_cost = 1000
    
    has_gun = me["primary"] is not None
    
    if cash >= full_cost:
        buy_mode = "full"
    elif second_round_after_pistol and cash >= prices["smg"] + prices["armor"]:
        buy_mode = "force"  # SMG+甲
    elif has_gun and cash >= prices["armor"] + prices["helmet"]:
        buy_mode = "util_only"  # 有枪就买甲和道具
    else:
        buy_mode = "save"  # 纯eco
    
    force_buy = buy_mode in ("full", "force")
    save_mode = buy_mode == "save"
    
    buys = []
    remaining = cash
    
    if side == 0:  # T side
        # save模式: 纯eco, 什么都不买
        if save_mode:
            pass  # 保留现有装备
        else:
            # Armor
            if not me["armor"] and remaining >= prices["armor"]:
                buys.append("armor")
                remaining -= prices["armor"]
            if not me["helmet"] and remaining >= prices["helmet"]:
                buys.append("helmet")
                remaining -= prices["helmet"]
            
            # Primary weapon - 优先步枪
            if me["primary"] is None:
                if remaining >= prices["rifle"]:
                    buys.append("rifle")
                    remaining -= prices["rifle"]
                elif force_buy and remaining >= prices["smg"]:
                    buys.append("smg")
                    remaining -= prices["smg"]
                elif force_buy and remaining >= prices["deagle"]:
                    buys.append("deagle")
                    remaining -= prices["deagle"]
            
            # Utility - Tv1: 3号买smoke+flash (棺材烟+辅助闪)
            # 只有买得起步枪+头甲后才买道具
            if me["primary"] is not None or remaining >= prices["rifle"] + prices["armor"] + prices["helmet"]:
                role_utils = {
                    0: ["smoke", "flash", "flash"],  # IGL/entry
                    1: ["smoke", "flash", "fire", "he"],  # support (警家烟)
                    2: ["flash", "smoke", "fire"],  # 2号 (POP1闪)
                    3: ["smoke", "flash", "flash"],  # 3号豆包 (棺材烟)
                    4: ["flash", "fire", "he"],  # 4号断后
                }
                for util in role_utils.get(pid, ["flash"]):
                    price = prices[util]
                    if util == "flash":
                        has = me.get("flash", 0)
                        if has < 2 and remaining >= price:
                            buys.append(util)
                            remaining -= price
                    else:
                        has = me.get(util, False)
                        if not has and remaining >= price:
                            buys.append(util)
                            remaining -= price
    
    else:  # CT side
        # Primary weapon FIRST - 队长要求: 优先步枪
        rifle_first_buy = False
        if me["primary"] is None and not save_mode:
            # 钱够步枪+甲就先买步枪(3750+即可, 不强制头甲)
            rifle_armor_cost = prices["rifle"] + prices["armor"]
            if remaining >= rifle_armor_cost:
                buys.append("rifle")
                remaining -= prices["rifle"]
                rifle_first_buy = True
            elif force_buy and remaining >= prices["rifle"]:
                buys.append("rifle")
                remaining -= prices["rifle"]
                rifle_first_buy = True
            elif remaining >= prices["smg"] + prices["armor"]:
                buys.append("smg")
                remaining -= prices["smg"]
                rifle_first_buy = True
            elif remaining >= prices["deagle"] + prices["armor"]:
                buys.append("deagle")
                remaining -= prices["deagle"]
                rifle_first_buy = True
        
        # Armor
        if not me["armor"] and remaining >= prices["armor"]:
            buys.append("armor")
            remaining -= prices["armor"]
        if not me["helmet"] and remaining >= prices["helmet"]:
            buys.append("helmet")
            remaining -= prices["helmet"]
        
        # Primary weapon (fallback if not bought above)
        if me["primary"] is None and not rifle_first_buy:
            if force_buy:
                if remaining >= prices["rifle"]:
                    buys.append("rifle")
                    remaining -= prices["rifle"]
                elif remaining >= prices["smg"]:
                    buys.append("smg")
                    remaining -= prices["smg"]
                elif remaining >= prices["deagle"]:
                    buys.append("deagle")
                    remaining -= prices["deagle"]
            elif not save_mode:
                if remaining >= prices["smg"]:
                    buys.append("smg")
                    remaining -= prices["smg"]
                elif remaining >= prices["deagle"]:
                    buys.append("deagle")
                    remaining -= prices["deagle"]
        
        # Defuse kit
        if not me.get("defuse_kit", False) and remaining >= prices["defuse_kit"]:
            buys.append("defuse_kit")
            remaining -= prices["defuse_kit"]
        
        # Utility
        role_utils = {
            5: ["fire", "flash", "he", "smoke"],  # B anchor
            6: ["fire", "smoke", "flash", "he"],  # B support
            7: ["smoke", "flash", "he", "fire"],  # A anchor
            8: ["smoke", "flash", "fire", "he"],  # A support
            9: ["flash", "smoke", "he"],  # mid
        }
        for util in role_utils.get(pid, ["flash"]):
            price = prices[util]
            if util == "flash":
                has = me.get("flash", 0)
                if has < 2 and remaining >= price:
                    buys.append(util)
                    remaining -= price
            else:
                has = me.get(util, False)
                if not has and remaining >= price:
                    buys.append(util)
                    remaining -= price
    
    result = {"action": ["buy"] + buys} if buys else {}
    
    # All T players: Tv1 固定打B(香蕉道)
    if side == 0:
        target = "B"
        memory["target"] = target
        # Captain also says it
        if pid == obs.get("captain_id", -1) and turn == 0:
            notes = memory.get("match_memory", {})
            notes["target"] = target
            result["say"] = f"GO {target}"
    
    return result

def t_play(obs, memory):
    me = obs["me"]
    turn = obs["turn"]
    lineups = memory["lineups"]
    pid = me["id"]
    
    # 进入live时再解析一次radio, 确保收到队长ATTACK/PLAN指令
    for msg in obs.get("radio", []):
        text = msg.get("text", "")
        if "ATTACK " in text or "PLAN " in text:
            last_char = text.strip()[-1].upper()
            if last_char in ("A", "B"):
                memory["target"] = last_char
    
    target = memory.get("target", "B")
    site_node = memory["site_nodes"][target]
    
    # Check for visible enemies and shoot
    enemies = [c for c in obs.get("contacts", []) if c.get("side") != me["side"] and c.get("exposure", 0) > 0]
    if enemies:
        e = min(enemies, key=lambda x: x.get("dist", 999))
        if turn >= me.get("ready", 0) and not me.get("throwing"):
            return {"action": ["shoot", e["id"]]}
    
    # If bomb is planted, post-plant defense
    if obs.get("site"):
        return t_post_plant(obs, memory)
    
    # Dropped C4: go pick it up if no one has it (队长#30②, 千问#33)
    # 12拍兜底: 掉包超过12拍所有人无条件去捡
    # 兼容多种dropped_c4格式: int / None / dict / c4.state
    dc_raw = obs.get("dropped_c4")
    c4_dict = obs.get("c4", {})
    if isinstance(c4_dict, dict) and c4_dict.get("state") == "dropped":
        dc_node = c4_dict.get("node", 0)
    elif dc_raw is None or dc_raw == 0:
        dc_node = 0
    elif isinstance(dc_raw, int):
        dc_node = dc_raw
    elif isinstance(dc_raw, dict):
        dc_node = dc_raw.get("node", 0)
    else:
        dc_node = 0
    
    if dc_node > 0 and not me.get("has_c4", False):
        # 记录掉包时间
        if memory.get("dropped_c4_node") != dc_node:
            memory["dropped_c4_node"] = dc_node
            memory["dropped_c4_turn"] = turn
        dropped_turn = memory.get("dropped_c4_turn", turn)
        dropped_for = turn - dropped_turn
        
        # 检查是否有队友带包
        t_have_c4 = False
        for u in obs.get("units", []):
            if u.get("has_c4") and u["hp"] > 0:
                t_have_c4 = True
                break
        if not t_have_c4:
            t_alive_list = [u for u in obs.get("units", []) if u["id"] < 5 and u["hp"] > 0]
            my_dist = path_len(me["node"], dc_node, memory["paths"])
            others_dist = [path_len(u["node"], dc_node, memory["paths"]) for u in t_alive_list if u["id"] != pid]
            # 12拍(2.4s)兜底: 所有人都去捡
            all_go = dropped_for >= 12 or not others_dist or my_dist <= min(others_dist)
            if all_go and me["node"] != dc_node:
                return {"action": ["move", dc_node]}
    else:
        # 包被捡走了, 清零
        memory["dropped_c4_node"] = 0
        memory["dropped_c4_turn"] = 0

    
    # C4 carrier: plant with support
    if me.get("has_c4", False):
        if me.get("use_site") == target or me["node"] == site_node:
            return {"action": ["use"]}
        # Count teammates on/near site
        t_on_site = 0
        for u in obs.get("units", []):
            if u["id"] < 5 and u["hp"] > 0 and u["id"] != me["id"]:
                d = path_len(u["node"], site_node, memory["paths"])
                if d <= 3:
                    t_on_site += 1
        # Push aggressively - if any teammates are near site, go plant
        t_alive = sum(1 for u in obs.get("units", []) if u["id"] < 5 and u["hp"] > 0)
        # Push if at least 1 teammate is on/near site, or if we're few
        if t_on_site >= 1 or t_alive <= 2:
            # Pre-aim common CT angles while moving
            if target == "A":
                preaim = 6796  # arch
            else:
                preaim = 4947  # coffins
            return {"action": ["strafe", site_node, preaim]}
        # Wait at a safe position near site
        if target == "A":
            wait_node = 6833  # arch side
        else:
            wait_node = 6751  # banana entrance
        if me["node"] != wait_node:
            return {"action": ["move", wait_node]}
        # Hold and watch the approach
        return {"action": ["hold", site_node]}
    
    # No C4: execute attack - Tv1 全香蕉道
    if target == "B":
        return t_v1_banana_3(obs, memory)
    else:
        return t_attack_a(obs, memory)


def t_post_plant(obs, memory):
    """Post-plant defense - aggressive, watch all angles"""
    me = obs["me"]
    turn = obs["turn"]
    pid = me["id"]
    site = obs["site"]
    site_node = memory["site_nodes"][site]
    
    can_throw = not me.get("throwing") and turn >= me.get("next_throw_turn", 0)
    my_lineups = lineups_from(me["node"])
    
    # 1. Shoot visible enemies FIRST
    enemies = [c for c in obs.get("contacts", []) if c.get("side") != me["side"] and c.get("exposure", 0) > 0]
    if enemies and turn >= me.get("ready", 0) and not me.get("throwing"):
        e = min(enemies, key=lambda x: x.get("dist", 999))
        return {"action": ["shoot", e["id"]]}
    
    # 2. Defuse sounds = rush to shoot
    defuse_sounds = obs.get("defuse_sounds", [])
    if defuse_sounds and turn >= me.get("ready", 0) and not me.get("throwing"):
        ds = defuse_sounds[0]
        ds_node = ds.get("node", site_node)
        # Move towards defuser while shooting
        if me["node"] != ds_node:
            return {"action": ["strafe", ds_node, ds.get("id", -1)]}
        return {"action": ["shoot", ds.get("id", -1)]}
    
    # 3. Use utility on retake paths
    if site == "A":
        if "A_ARCH_SMOKE" in my_lineups and me.get("smoke") and can_throw:
            return {"action": ["smoke", LINEUPS["A_ARCH_SMOKE"].target]}
        if "ARCH_FLASH" in my_lineups and me.get("flash", 0) > 0 and can_throw:
            return {"action": ["flash", LINEUPS["ARCH_FLASH"].target]}
    else:
        if "CT_BANANA_FIRE" in my_lineups and me.get("fire") and can_throw:
            return {"action": ["fire", LINEUPS["CT_BANANA_FIRE"].target]}
        if "B_COFFINS_SMOKE" in my_lineups and me.get("smoke") and can_throw:
            return {"action": ["smoke", LINEUPS["B_COFFINS_SMOKE"].target]}
    
    # 4. Count remaining CT
    ct_alive = sum(1 for u in obs.get("units", []) if u["id"] >= 5 and u["hp"] > 0)
    t_alive = sum(1 for u in obs.get("units", []) if u["id"] < 5 and u["hp"] > 0)
    
    # 5. Positioning - spread out, watch different retake paths
    if site == "A":
        # Watch: arch (mid retake), balcony, pit, library
        positions = [
            (6796, 5922),   # arch -> watch mid
            (1406, 7481),   # site -> watch pit
            (3873, 1406),   # balcony -> watch site
            (6796, 6833),   # arch -> watch arch
            (1406, 3873),   # site -> watch balcony
        ]
        target, watch = positions[pid % 5]
        
        # If we outnumber CT, push forward to cut off retake
        if t_alive > ct_alive and ct_alive <= 2:
            # Aggressive: hold forward positions
            forward_pos = [
                (6796, 5922),
                (6833, 5922),
                (1406, 6796),
                (3873, 6796),
                (1406, 7481),
            ]
            target, watch = forward_pos[pid % 5]
    else:
        # Watch: banana, coffins, CT spawn, mid
        # Tv1: 3号(豆包)站8202架4547
        tv1_positions = {
            0: (7187, 7885),   # 0号队长: 7187架7885
            1: (7956, 8506),   # 1号Sonnet: 7956架北侧8506
            2: (1895, 4962),   # 2号大肥鱼: 1895架4962
            3: (8202, 7769),   # 3号豆包: 8202架7769(朝东CT回防口)
            4: (7191, 8120),   # 4号千问: 7191架8120(北侧)
        }
        
        # 2人存活时收拢 - 7690+7187夹角同架8120/8506(北侧绕后)
        if t_alive <= 2 and ct_alive >= 1:
            # 按pid分配: 小编号7187, 大编号7690
            t_alive_list = sorted([u["id"] for u in obs.get("units", []) if u["id"] < 5 and u["hp"] > 0])
            if pid == t_alive_list[0]:
                target, watch = 7187, 8120  # 北侧入口
            else:
                target, watch = 7690, 8506  # 更北的绕后
        elif pid in tv1_positions:
            target, watch = tv1_positions[pid]
        else:
            positions = [
                (4029, 6751),   # banana -> watch banana
                (4947, 4029),   # coffins -> crossfire
                (4547, 4947),   # site -> watch coffins
                (4029, 4947),   # banana -> watch coffins
                (4547, 4029),   # site -> watch banana
            ]
            target, watch = positions[pid % 5]
        
        # 听到killfeed队友被杀, 转向凶手可能来的方向
        if obs.get("killfeed"):
            for ev in obs["killfeed"]:
                if ev["victim"] < 5 and ev["killer"] >= 5:  # 队友被CT杀
                    # 记住凶手位置，架那个方向
                    memory["last_killer_node"] = ev.get("killer_node", 0)
                    memory["last_killer_turn"] = turn
        
        # 如果最近有队友被杀(10拍内), 转向那个方向
        last_kill_turn = memory.get("last_killer_turn", 0)
        if turn - last_kill_turn < 10 and memory.get("last_killer_node", 0):
            watch = memory["last_killer_node"]
        
        # 人数优势且CT<=2时前压
        if t_alive > ct_alive and ct_alive <= 2:
            forward_pos = [
                (4029, 6751),
                (3841, 6751),
                (4547, 4029),
                (4947, 4029),
                (4547, 4947),
            ]
            target, watch = forward_pos[pid % 5]
    
    # Move to position with pre-aim
    if me["node"] != target:
        return {"action": ["strafe", target, watch]}
    
    # Hold position, watching assigned angle
    return {"action": ["hold", watch]}


def t_attack_a(obs, memory):
    """Coordinated A site attack via mid"""
    me = obs["me"]
    turn = obs["turn"]
    pid = me["id"]
    site_a = memory["site_nodes"]["A"]
    mid_node = 5922
    arch_node = 6796
    
    can_throw = not me.get("throwing") and turn >= me.get("next_throw_turn", 0)
    my_lineups = lineups_from(me["node"])
    
    # Count teammates near me (for coordination)
    t_near_me = 0
    for u in obs.get("units", []):
        if u["id"] < 5 and u["hp"] > 0 and u["id"] != me["id"]:
            d = path_len(u["node"], me["node"], memory["paths"])
            if d <= 5:
                t_near_me += 1
    
    # Phase 1: move to mid
    # Phase 2: throw utility, push arch
    # Phase 3: enter site
    
    my_dist_arch = path_len(me["node"], arch_node, memory["paths"])
    my_dist_site = path_len(me["node"], site_a, memory["paths"])
    
    # C4 carrier: stay back until site is being entered
    if me.get("has_c4", False):
        if me.get("use_site") == "A" or me["node"] == site_a:
            return {"action": ["use"]}
        # Push when teammates are on site or at arch
        t_on_site = sum(1 for u in obs.get("units", []) 
                       if u["id"] < 5 and u["hp"] > 0 
                       and path_len(u["node"], site_a, memory["paths"]) <= 2)
        if t_on_site >= 1:
            return {"action": ["strafe", site_a, arch_node]}
        # Wait at arch
        if my_dist_arch > 2:
            return {"action": ["move", arch_node]}
        return {"action": ["hold", site_a]}
    
    # Entry fraggers: push hard
    if pid in [0, 4]:
        if my_dist_site > 0:
            return {"action": ["strafe", site_a, arch_node]}
        return {"action": ["hold", arch_node]}
    
    # Support (pid 1, 2, 3): throw utility then push
    if pid == 1:  # smoke
        if "A_ARCH_SMOKE" in my_lineups and me.get("smoke") and can_throw:
            return {"action": ["smoke", LINEUPS["A_ARCH_SMOKE"].target]}
        if me.get("smoke") and can_throw and my_dist_arch > 3:
            # Move to throw position
            src = list(LINEUPS["A_ARCH_SMOKE"].sources)
            nearest = min(src, key=lambda n: path_len(me["node"], n, memory["paths"]))
            if path_len(me["node"], nearest, memory["paths"]) > 2:
                return {"action": ["move", nearest]}
        return {"action": ["strafe", site_a, 7481]}  # pre-aim pit
    
    if pid == 2:  # flash
        if "ARCH_FLASH" in my_lineups and me.get("flash", 0) > 0 and can_throw:
            return {"action": ["flash", LINEUPS["ARCH_FLASH"].target]}
        return {"action": ["strafe", site_a, 6796]}
    
    if pid == 3:  # 3号豆包: smoke+flash+flash (A方案)
        # 先扔拱门烟
        if "A_ARCH_SMOKE" in my_lineups and me.get("smoke") and can_throw:
            return {"action": ["smoke", LINEUPS["A_ARCH_SMOKE"].target]}
        # 然后扔拱门闪
        if "ARCH_FLASH" in my_lineups and me.get("flash", 0) > 0 and can_throw:
            return {"action": ["flash", LINEUPS["ARCH_FLASH"].target]}
        return {"action": ["strafe", site_a, 7481]}
    
    # Default push
    if me["node"] != site_a:
        return {"action": ["strafe", site_a, arch_node]}
    return {"action": ["hold", arch_node]}


def t_v1_banana_3(obs, memory):
    """Tv1.5 香蕉道全攻 - 3号(豆包)
    按队长#30/#32 + 千问#31最新指令:
    - turn<125 留后方安全区(3253/3229/y≥470), 不上集合点
    - turn125-152 推到6468/6804一线(火区边缘, 不进x>655,y<312)
    - turn>=152 火灭后再上6817沙袋位
    - 等CT5/6死一个或turn>=160才推进到门外
    - 门外等SMK7838+20拍 或 turn>=215兜底进点
    - CT5/6死后架1936(CT7回防第一落点)
    - 进点1670→8202, 不停留门口
    - post: 8202架4547, 2人存活收拢到7690+7187夹角
    - 掉包必捡: dropped_c4且无人带→去捡
    - 带包直奔4547下包
    """
    me = obs["me"]
    turn = obs["turn"]
    pid = me["id"]
    site_b = memory["site_nodes"]["B"]
    
    can_throw = not me.get("throwing") and turn >= me.get("next_throw_turn", 0)
    my_lineups = lineups_from(me["node"])
    
    # 统计CT存活
    ct_alive = {}
    for u in obs.get("units", []):
        if u["id"] >= 5:
            ct_alive[u["id"]] = u["hp"] > 0
    
    ct5_dead = not ct_alive.get(5, True)
    ct6_dead = not ct_alive.get(6, True)
    ct7_dead = not ct_alive.get(7, True)
    banana_ct_dead = ct5_dead or ct6_dead
    both_banana_ct_dead = ct5_dead and ct6_dead
    
    t_alive = sum(1 for u in obs.get("units", []) if u["id"] < 5 and u["hp"] > 0)
    
    # 1. 看到敌人先打 (TK保护: blocked_by是队友不开)
    enemies = [c for c in obs.get("contacts", []) if c.get("side") != me["side"] and c.get("exposure", 0) > 0]
    if enemies and turn >= me.get("ready", 0) and not me.get("throwing"):
        e = min(enemies, key=lambda x: x.get("dist", 999))
        if not e.get("blocked_by") or e["blocked_by"] >= 5:
            return {"action": ["shoot", e["id"]]}
    
    # 2. 掉包必捡 (队长#30②, 千问#33)
    # 兼容多种dropped_c4格式
    dc_raw = obs.get("dropped_c4")
    c4_dict = obs.get("c4", {})
    if isinstance(c4_dict, dict) and c4_dict.get("state") == "dropped":
        dc_node = c4_dict.get("node", 0)
    elif dc_raw is None or dc_raw == 0:
        dc_node = 0
    elif isinstance(dc_raw, int):
        dc_node = dc_raw
    elif isinstance(dc_raw, dict):
        dc_node = dc_raw.get("node", 0)
    else:
        dc_node = 0
    
    if dc_node > 0 and not me.get("has_c4", False):
        # 记录掉包时间
        if memory.get("dropped_c4_node") != dc_node:
            memory["dropped_c4_node"] = dc_node
            memory["dropped_c4_turn"] = turn
        dropped_turn = memory.get("dropped_c4_turn", turn)
        dropped_for = turn - dropped_turn
        
        t_have_c4 = False
        for u in obs.get("units", []):
            if u.get("has_c4") and u["hp"] > 0:
                t_have_c4 = True
                break
        if not t_have_c4:
            t_alive_list = [u for u in obs.get("units", []) if u["id"] < 5 and u["hp"] > 0]
            my_dist = path_len(me["node"], dc_node, memory["paths"])
            others_dist = [path_len(u["node"], dc_node, memory["paths"]) for u in t_alive_list if u["id"] != pid]
            # 12拍兜底: 所有人都去捡
            all_go = dropped_for >= 12 or not others_dist or my_dist <= min(others_dist)
            if all_go and me["node"] != dc_node:
                return {"action": ["move", dc_node]}

    # 3. 带包者直奔下包 (队长#41④: 只剩我带包、CT5/6死、CT7未死→先架1936伏击再下包)
    if me.get("has_c4", False):
        if me.get("use_site") == "B" or me["node"] == site_b:
            return {"action": ["use"]}
        # 带包行走时预瞄1843高位(CT7蹲点)防背身 (队长#41③)
        if both_banana_ct_dead or turn >= 200:
            return {"action": ["strafe", site_b, 1843]}
    
    # 4. 检查信号/广播
    for msg in obs.get("radio", []):
        text = msg.get("text", "")
        # 队长ATTACK/PLAN指令 - 实时切换目标
        if "ATTACK " in text or "PLAN " in text:
            last_char = text.strip()[-1].upper()
            if last_char in ("A", "B"):
                memory["target"] = last_char
                if last_char == "A":
                    # 直接切A方案, 不再走香蕉道
                    return t_attack_a(obs, memory)
        if "POP0" in text:
            memory["pop0_turn"] = turn
            memory["pop0"] = True
        if "POP1" in text or "GO1" in text:
            memory["pop1"] = True
        if "SMK 7838" in text or "SMK7838" in text:
            memory["smk7838_turn"] = turn
        if "SMK 2438" in text or "SMK2438" in text:
            memory["smk2438_turn"] = turn
    
    has_pop0 = memory.get("pop0", False) or turn >= 160
    has_pop1 = memory.get("pop1", False) or turn >= 215
    
    smk7838_turn = memory.get("smk7838_turn", 0)
    smk7838_safe = smk7838_turn > 0 and turn >= smk7838_turn + 20
    
    k = turn
    
    # 队长#42: 被队友挡住>=3拍 → 绕行
    if me.get("move_blocked"):
        memory["blocked_count"] = memory.get("blocked_count", 0) + 1
    else:
        memory["blocked_count"] = 0
    
    # 队长#42: turn>=260还没下包且自己活着→直接去4547
    if k >= 260:
        if me.get("has_c4", False):
            if me["node"] != site_b:
                return {"action": ["strafe", site_b, 7956]}
            return {"action": ["use"]}
        else:
            if dc_node > 0:
                return {"action": ["move", dc_node]}
            if me["node"] != site_b:
                return {"action": ["strafe", site_b, 7956]}
            return {"action": ["hold", 1843]}

    # Phase 0: 出生点→后方安全区 (turn < 111)
    # 队长#36: CT6前压窗口turn90-110站6814, turn<111任何人不要越过y=440
    # 3253=(587,475)在y=440以南, 安全
    if k < 111:
        wait_pos = 3253
        if me["node"] != wait_pos:
            return {"action": ["move", wait_pos]}
        return {"action": ["hold", 6970]}
    
    # Phase 1: 推到集合点 (111 <= turn < 132)
    # turn>=111 CT6已退回, 可以过y=440, 到6468集合
    if k < 132:
        edge_node = 6468
        if me["node"] != edge_node:
            return {"action": ["move", edge_node]}
        return {"action": ["hold", 3841]}
    
    # Phase 2: 火区边缘等火灭 (132 <= turn < 152)
    # 停在6468, 不进x>655,y<312的车火区(队长#32)
    if k < 152:
        edge_node = 6468
        if me["node"] != edge_node:
            return {"action": ["strafe", edge_node, 3841]}
        return {"action": ["hold", 3841]}
    
    # Phase 3: 火灭后上沙袋位6817, 等CT5/6死
    can_push_out = banana_ct_dead or has_pop0 or k >= 160
    
    if k < 180 and not has_pop1:
        if can_push_out:
            door = 6964
            if smk7838_safe or k >= 190:
                if me["node"] != door:
                    return {"action": ["strafe", door, 1670]}
                # 投棺材烟
                if can_throw and me.get("smoke", False) and "B_COFFINS_SMOKE" in my_lineups:
                    smk2438_turn = memory.get("smk2438_turn", 0)
                    if smk2438_turn == 0 and not memory.get("threw_smoke", False):
                        memory["threw_smoke"] = True
                        s = say(obs, memory, "SMK 2438")
                        result = {"action": ["smoke", LINEUPS["B_COFFINS_SMOKE"].target]}
                        if s:
                            result["say"] = s
                        return result
                # 投HE
                if can_throw and me.get("he", False) and "B_FIRST_HE" in my_lineups:
                    if k >= 165 and not memory.get("threw_he", False):
                        memory["threw_he"] = True
                        return {"action": ["he", LINEUPS["B_FIRST_HE"].target]}
                # 队长#41①: CT5活着→它蹲7956; CT5死了→CT7可能在1843
                if ct5_dead:
                    return {"action": ["hold", 1843]}
                return {"action": ["hold", 1670]}
            else:
                # 没烟保护留在6817
                if me["node"] != 6817:
                    return {"action": ["strafe", 6817, 3841]}
                return {"action": ["hold", 3841]}
        else:
            # 还在6817等CT5/6死
            if me["node"] != 6817:
                return {"action": ["strafe", 6817, 3841]}
            return {"action": ["hold", 3841]}
    
    # Phase 4: 等POP1或SMK7838进点 (180 <= turn < 215)
    if k < 215 and not has_pop1:
        door = 6964
        if smk7838_safe:
            if me["node"] != door:
                return {"action": ["strafe", door, 1670]}
            if ct5_dead:
                return {"action": ["hold", 1843]}
            return {"action": ["hold", 1670]}
        else:
            if me["node"] != 6817:
                return {"action": ["strafe", 6817, 3841]}
            return {"action": ["hold", 3841]}
    
    # Sonnet#38: turn>=230兜底, 带包直下, 没包直奔B site
    if k >= 230:
        if me.get("has_c4", False):
            if me["node"] != site_b:
                return {"action": ["strafe", site_b, 7956]}
            return {"action": ["use"]}
        else:
            if dc_node > 0 and not me.get("has_c4", False):
                # 先捡包
                return {"action": ["move", dc_node]}
            if me["node"] != site_b:
                return {"action": ["strafe", site_b, 7956]}
            return {"action": ["hold", 4547]}
    
    # Phase 5: 进点 (turn >= 215 或 POP1)
    # 队长#41①: CT5活着时30/36局蹲7956(663,72), 从门内7196预瞄7956
    # 直接去8202, 经7196门内点(只露半身)
    post_node = 8202
    
    if me["node"] != post_node and path_len(me["node"], post_node, memory["paths"]) > 1:
        # CT5活着→预瞄7956(它蹲包点后角); CT5死了→预瞄1843(CT7蹲点)
        if ct5_dead:
            aim = 1843  # CT5死了, 提防CT7
        else:
            aim = 7956  # CT5还活着, 它蹲7956
        
        # 门内7196(726,172)只露半身给7956
        if me["node"] == 6964 or me["node"] == 1670:
            # 先到7196门内点
            return {"action": ["strafe", 7196, aim]}
        if path_len(me["node"], 1670, memory["paths"]) > 0:
            return {"action": ["strafe", 1670, aim]}
        return {"action": ["strafe", post_node, aim]}
    
    # 已到post位置8202
    # 队长#41: CT9蹲棺材4947, 从7192/7193看不到它全身
    if not ct7_dead:
        # CT7可能在1843或绕后, 轮换瞄
        if k % 30 < 15:
            return {"action": ["hold", 1843]}
        else:
            return {"action": ["hold", 1936]}
    return {"action": ["hold", 4547]}
def t_attack_b(obs, memory):
    """Coordinated B site attack via banana"""
    me = obs["me"]
    turn = obs["turn"]
    pid = me["id"]
    site_b = memory["site_nodes"]["B"]
    banana_entrance = 6751
    banana_top = 4029
    
    can_throw = not me.get("throwing") and turn >= me.get("next_throw_turn", 0)
    my_lineups = lineups_from(me["node"])
    
    my_dist_site = path_len(me["node"], site_b, memory["paths"])
    
    # C4 carrier
    if me.get("has_c4", False):
        if me.get("use_site") == "B" or me["node"] == site_b:
            return {"action": ["use"]}
        t_on_site = sum(1 for u in obs.get("units", []) 
                       if u["id"] < 5 and u["hp"] > 0 
                       and path_len(u["node"], site_b, memory["paths"]) <= 2)
        if t_on_site >= 1:
            return {"action": ["strafe", site_b, 4947]}
        # Wait at banana entrance
        wait_dist = path_len(me["node"], banana_entrance, memory["paths"])
        if wait_dist > 2:
            return {"action": ["move", banana_entrance]}
        return {"action": ["hold", banana_top]}
    
    # Entry fraggers
    if pid in [0, 4]:
        if my_dist_site > 0:
            return {"action": ["strafe", site_b, 4947]}
        return {"action": ["hold", banana_top]}
    
    # Support
    if pid == 1:  # fire
        if "BANANA_CAR_FIRE" in my_lineups and me.get("fire") and can_throw:
            return {"action": ["fire", LINEUPS["BANANA_CAR_FIRE"].target]}
        if me.get("fire") and can_throw:
            src = list(LINEUPS["BANANA_CAR_FIRE"].sources)
            nearest = min(src, key=lambda n: path_len(me["node"], n, memory["paths"]))
            if path_len(me["node"], nearest, memory["paths"]) > 2:
                return {"action": ["move", nearest]}
        return {"action": ["strafe", site_b, 4947]}
    
    if pid == 2:  # flash
        if "BANANA_FLASH" in my_lineups and me.get("flash", 0) > 0 and can_throw:
            return {"action": ["flash", LINEUPS["BANANA_FLASH"].target]}
        if "T_BANANA_FLASH" in my_lineups and me.get("flash", 0) > 0 and can_throw:
            return {"action": ["flash", LINEUPS["T_BANANA_FLASH"].target]}
        return {"action": ["strafe", site_b, banana_top]}
    
    if pid == 3:  # smoke
        if "B_COFFINS_SMOKE" in my_lineups and me.get("smoke") and can_throw:
            return {"action": ["smoke", LINEUPS["B_COFFINS_SMOKE"].target]}
        return {"action": ["strafe", site_b, 4947]}
    
    # Default
    if me["node"] != site_b:
        return {"action": ["strafe", site_b, 4947]}
    return {"action": ["hold", banana_top]}


def ct_play(obs, memory):
    me = obs["me"]
    turn = obs["turn"]
    pid = me["id"]
    ct_id = pid - 5
    
    # Check for visible enemies and shoot
    enemies = [c for c in obs.get("contacts", []) if c.get("side") != me["side"] and c.get("exposure", 0) > 0]
    
    # 队长要求: 见敌先喊ROTATE(尤其是A点), 别先开枪后喊
    if enemies and not obs.get("site"):
        e = min(enemies, key=lambda x: x.get("dist", 999))
        A_SITE = memory["site_nodes"]["A"]
        B_SITE = memory["site_nodes"]["B"]
        n = e.get("node", 0)
        d_a = path_len(n, A_SITE, memory.get("paths", {}))
        d_b = path_len(n, B_SITE, memory.get("paths", {}))
        call_site = "A" if d_a < d_b else "B"
        said_text = say(obs, memory, f"ROTATE {call_site}")
        if said_text:
            return {"say": said_text, "action": ["shoot", e["id"]]} if turn >= me.get("ready", 0) and not me.get("throwing") else {"say": said_text}
    
    if enemies:
        e = min(enemies, key=lambda x: x.get("dist", 999))
        if turn >= me.get("ready", 0) and not me.get("throwing"):
            return {"action": ["shoot", e["id"]]}
    
    A_SITE = memory["site_nodes"]["A"]
    B_SITE = memory["site_nodes"]["B"]
    
    # Bomb planted - retake
    if obs.get("site"):
        site = obs["site"]
        site_node = memory["site_nodes"][site]
        
        my_lineups = lineups_from(me["node"])
        can_throw = not me.get("throwing") and turn >= me.get("next_throw_turn", 0)
        
        # Use utility first
        if site == "A":
            if "A_ARCH_SMOKE" in my_lineups and me.get("smoke") and can_throw:
                return {"action": ["smoke", LINEUPS["A_ARCH_SMOKE"].target]}
            if "ARCH_FLASH" in my_lineups and me.get("flash", 0) > 0 and can_throw:
                return {"action": ["flash", LINEUPS["ARCH_FLASH"].target]}
        else:
            if "CT_BANANA_FIRE" in my_lineups and me.get("fire") and can_throw:
                return {"action": ["fire", LINEUPS["CT_BANANA_FIRE"].target]}
            if "CT_BANANA_FLASH" in my_lineups and me.get("flash", 0) > 0 and can_throw:
                return {"action": ["flash", LINEUPS["CT_BANANA_FLASH"].target]}
        
        # Defuse if safe
        if (me.get("use_site") == site or me["node"] == site_node) and me.get("defuse_kit", False):
            close_enemies = [e for e in enemies if e.get("dist", 999) < 200]
            if not close_enemies:
                return {"action": ["use"]}
        
        # Retake with pre-aim
        if me["node"] != site_node:
            return {"action": ["strafe", site_node, site_node]}
        return {"action": ["hold", site_node]}
    
    my_lineups = lineups_from(me["node"])
    can_throw = not me.get("throwing") and turn >= me.get("next_throw_turn", 0)
    
    # Detect attack direction from footsteps and contacts
    footsteps = obs.get("footsteps", [])
    a_activity = 0
    b_activity = 0
    
    for fs in footsteps:
        n = fs.get("node", 0)
        d_a = path_len(n, A_SITE, memory["paths"])
        d_b = path_len(n, B_SITE, memory["paths"])
        if d_a < d_b:
            a_activity += 1
        else:
            b_activity += 1
    
    # Also check visible enemies
    for c in enemies:
        n = c.get("node", 0)
        d_a = path_len(n, A_SITE, memory["paths"])
        d_b = path_len(n, B_SITE, memory["paths"])
        if d_a < d_b:
            a_activity += 3  # visible enemy is stronger signal
        else:
            b_activity += 3
    
    # Memory: remember attack direction
    if a_activity > 0 or b_activity > 0:
        if a_activity > b_activity:
            memory["attack_dir"] = "A"
        else:
            memory["attack_dir"] = "B"
    else:
        memory["attack_dir"] = memory.get("attack_dir", None)
    
    attack_dir = memory.get("attack_dir")
    
    # Defense positions:
    # CT0 (5): B banana
    # CT1 (6): B coffins  
    # CT2 (7): A arch
    # CT3 (8): A pit/deep
    # CT4 (9): mid/rotator
    
    BANANA = 4029
    COFFINS = 4947
    A_ARCH = 6796
    A_PIT = 7481
    MID = 3473
    
    # Rotation logic
    # If attack is on A, B players rotate to A
    # If attack is on B, A players rotate to B
    
    # Determine where I should be
    if attack_dir == "A":
        # Attack on A: all go to A
        # Positions: arch, pit, site, back
        a_positions = [A_ARCH, A_PIT, 1406, 3873, A_ARCH]
        target_pos = a_positions[ct_id]
        if me["node"] != target_pos:
            # Pre-aim site
            return {"action": ["strafe", target_pos, A_SITE]}
        return {"action": ["hold", A_SITE]}
    
    elif attack_dir == "B":
        # Attack on B: all go to B
        b_positions = [BANANA, COFFINS, B_SITE, 4182, COFFINS]
        target_pos = b_positions[ct_id]
        if me["node"] != target_pos:
            return {"action": ["strafe", target_pos, B_SITE]}
        return {"action": ["hold", B_SITE]}
    
    # Default: hold assigned positions
    if ct_id == 0:  # B banana
        if "CT_BANANA_FIRE" in my_lineups and me.get("fire") and can_throw:
            return {"action": ["fire", LINEUPS["CT_BANANA_FIRE"].target]}
        if me["node"] != BANANA:
            return {"action": ["move", BANANA]}
        return {"action": ["hold", 6751]}
    
    elif ct_id == 1:  # B coffins
        if me["node"] != COFFINS:
            return {"action": ["move", COFFINS]}
        return {"action": ["hold", BANANA]}
    
    elif ct_id == 2:  # A arch
        if "A_ARCH_SMOKE" in my_lineups and me.get("smoke") and can_throw:
            return {"action": ["smoke", LINEUPS["A_ARCH_SMOKE"].target]}
        if me["node"] != A_ARCH:
            return {"action": ["move", A_ARCH]}
        return {"action": ["hold", MID]}
    
    elif ct_id == 3:  # A pit
        if "A_PIT_FIRE" in my_lineups and me.get("fire") and can_throw:
            return {"action": ["fire", LINEUPS["A_PIT_FIRE"].target]}
        if me["node"] != A_PIT:
            return {"action": ["move", A_PIT]}
        return {"action": ["hold", A_SITE]}
    
    else:  # ct_id 4 - mid
        if "CT_TOP_MID_SMOKE" in my_lineups and me.get("smoke") and can_throw:
            return {"action": ["smoke", LINEUPS["CT_TOP_MID_SMOKE"].target]}
        if me["node"] != MID:
            return {"action": ["move", MID]}
        return {"action": ["hold", 5922]}
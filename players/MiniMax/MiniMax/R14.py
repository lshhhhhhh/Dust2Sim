# -*- coding: utf-8 -*-
# Inferno 个人赛脚本：T 打 B / A 两套执行，CT 默认 2-1-2 加香蕉道雷火与回防。
import math

# 命名节点（来自公开 points.json 与教材回放）
N = {
 'A':1406,'Aback':1646,'Aside':1432,'B':4547,'Bside':7956,'CT':2210,'CTarch':7369,'CTwide':2361,
 'Police':8177,'T':6593,'a_back_top':1609,'a_center_top':1461,'a_low_top':1484,'a_nw_top':1376,
 'a_stack_top':1588,'a_sw_top':1362,'alt':5309,'apps':6731,'arch':7090,'bAngle':4029,'balcony':3872,
 'bench':3621,'bend':3667,'boiler':5691,'boilerExit':6242,'boilerTop':6210,'bottom':908,'bracket':3473,
 'car':6906,'church':2584,'coffins':4962,'coffins_peek':4947,'coffins_top':2382,'deep':7949,'door':1670,
 'first':7610,'first_top':1852,'fountain':2165,'front':6796,'grave':1725,'hall':6330,'hay':1509,'lane':3643,
 'library':7521,'listen':6823,'logs':3479,'logsEdge':1162,'long':3595,'low':5559,'mid':5918,'midwall':8595,
 'mini':4020,'moto':7390,'new':7710,'oranges':4314,'peek':5550,'pit':4334,'pitHide':7481,'pitLip':4295,
 'quad':6374,'sand':3841,'second_top':1843,'short':6370,'spawn':7930,'stairs':6172,'top':6970,'tramp':3119,
 'vip':657,'vipRoom':775,'vipStart':5973,
 'g0':6462,'g1':6467,'g2':6469,'g3':1033,'g4':6195,'ctwide':7885,'b_cover':7187,'b_watch':7191,'b_deep':8202,
 'b_coffin_post':1895,'b_stack':7207,'a_plant':6813,'smid':8597,'sshort':6673,'sboiler':3047,'slong':186,
 'sspawn':3159,'a_mid':3277,'b_fire':3566,'b_flash':6816,'b_fire2':6666,
}
# 区域判定用的雷达坐标
P = {
 1406:(999.1,650.6),1646:(1050.0,592.8),1432:(1007.6,696.9),4547:(680.7,119.9),7956:(662.7,72.5),
 2210:(818.5,114.4),7369:(962.7,345.2),2361:(883.6,102.5),8177:(1126.4,217.9),6593:(217.3,636.1),
 1609:(1033.8,579.8),1461:(1019.3,646.8),1484:(1020.3,679.7),1376:(983.5,611.3),1588:(1046.2,676.0),
 1362:(989.0,682.6),5309:(635.5,781.6),6731:(953.6,808.9),7090:(971.8,436.1),4029:(728.5,237.3),
 3872:(1017.5,768.7),3621:(639.2,347.7),3667:(632.0,321.8),5691:(744.5,690.7),6242:(844.5,663.4),
 6210:(844.5,718.0),908:(616.2,453.3),3473:(879.7,616.4),6906:(671.8,281.6),2584:(843.8,34.1),
 4962:(671.2,13.9),4947:(677.3,32.5),2382:(682.1,43.8),7949:(580.9,36.1),1670:(731.5,183.8),
 7610:(662.7,154.3),1852:(685.1,166.8),2165:(684.5,88.5),6796:(990.0,672.5),1725:(1107.0,682.7),
 6330:(871.8,808.9),1509:(1043.9,732.3),3643:(960.4,719.4),7521:(1108.2,463.4),6823:(671.8,308.9),
 3479:(592.1,395.3),1162:(602.5,371.0),3595:(886.8,505.8),5559:(617.3,599.8),5918:(726.4,608.9),
 8595:(790.0,618.0),4020:(1045.7,794.0),7390:(1080.9,527.0),7710:(580.9,118.0),4314:(625.1,154.9),
 5550:(590.0,572.5),4334:(1131.8,785.6),7481:(1126.4,763.4),4295:(1128.2,752.4),6374:(890.0,727.0),
 3841:(700.9,308.1),1843:(650.3,171.9),6370:(890.0,690.7),7930:(999.1,217.9),6172:(780.9,881.6),
 6970:(726.4,254.3),3119:(552.0,543.3),657:(774.0,753.6),775:(811.4,742.7),5973:(771.8,699.8),
 6462:(599.1,390.7),6467:(617.3,390.7),6469:(626.4,381.6),1033:(603.2,411.7),6195:(590.0,436.1),
 7885:(771.8,108.9),7187:(753.6,181.6),7191:(726.4,217.9),8202:(635.5,27.1),1895:(668.2,157.7),
 7207:(744.5,163.4),6813:(999.7,655.3),8597:(799.1,618.0),6673:(944.5,727.0),3047:(750.7,682.2),
 186:(647.3,783.1),3159:(414.4,592.2),3277:(821.4,618.5),3566:(613.5,378.5),6816:(653.6,308.9),
 6666:(635.5,345.2),
 6053:(599.1,481.6),6052:(599.1,491.8),6051:(599.1,500.2),3238:(598.0,488.0),6094:(580.9,472.5),6191:(580.9,463.4),
}
# 标准投掷：名字 -> (类型, 落点, 飞行拍数)。首拍会用 board.utility.lineups 覆盖。
LU = {
 'B_CT_SMOKE':('smoke',7838,21),'B_SITE_SMOKE':('smoke',7690,26),'B_COFFINS_SMOKE':('smoke',2438,23),
 'B_CT_CAR_SMOKE':('smoke',7838,25),'A_LONG_SMOKE':('smoke',3595,32),'A_MOTO_SMOKE':('smoke',7389,48),
 'A_ARCH_SMOKE':('smoke',1666,43),'A_BOILER_SMOKE':('smoke',6347,20),'A_HAY_SMOKE':('smoke',3985,19),
 'A_PIT_SMOKE':('smoke',7484,34),'T_MID_SMOKE':('smoke',8597,31),'MID_LONG_SMOKE':('smoke',3595,21),
 'CT_B_ENTRY_SMOKE':('smoke',7200,21),'CT_SPAWN_WALL_SMOKE':('smoke',6755,32),'CT_TOP_MID_SMOKE':('smoke',8597,36),
 'A_PIT_FIRE':('fire',7484,10),'A_MINI_FIRE':('fire',4020,9),'A_ARCH_PIT_FIRE':('fire',7567,10),
 'A_QUAD_FIRE':('fire',6402,10),'CT_BANANA_FIRE':('fire',910,8),'BANANA_CAR_FIRE':('fire',3825,9),
 'B_FIRST_FIRE':('fire',4364,8),'B_SECOND_FIRE':('fire',7434,10),'B_NEW_FIRE':('fire',7607,9),
 'B_COFFINS_FIRE':('fire',4965,10),'B_DARK_FIRE':('fire',2428,10),'CT_NEW_FIRE':('fire',7607,10),
 'T_BANANA_FLASH':('flash',6090,8),'T_STONE_POP_FLASH':('flash',3733,8),'BANANA_FLASH':('flash',3667,8),
 'CT_BANANA_FLASH':('flash',6917,8),'APPS_FLASH':('flash',6876,8),'BOILER_FLASH':('flash',6354,8),
 'ARCH_FLASH':('flash',7235,8),'CT_SHORT_FLASH':('flash',1083,8),'CT_B_ENTRY_FLASH':('flash',7768,8),
 'A_MINI_HE':('he',1549,9),'CT_RAMP_HE':('he',473,9),'CT_BANANA_HE':('he',6190,9),'B_FIRST_HE':('he',4371,9),
 'B_DARK_CAR_HE':('he',3919,9),'CT_NEW_HE':('he',7607,9),'CT_SITE_HE':('he',7882,9),
}

PX = {
0:(557.4,760.4),
1:(577.2,744.5),
2:(576.6,745.5),
3:(574.8,768.5),
4:(578.8,761.4),
5:(576.8,751.4),
6:(538.5,758.8),
8:(583.9,758.4),
9:(583.0,759.3),
10:(605.2,756.3),
12:(519.8,766.1),
19:(589.1,769.5),
20:(600.2,767.5),
21:(607.0,767.4),
23:(590.1,772.6),
24:(588.6,775.3),
25:(600.5,769.3),
26:(568.6,728.4),
30:(583.5,723.0),
31:(567.3,729.8),
32:(562.2,736.4),
34:(600.2,774.8),
35:(532.7,777.3),
36:(543.6,728.9),
40:(543.4,727.5),
43:(591.6,776.7),
45:(525.2,778.2),
48:(601.6,777.6),
50:(542.7,716.8),
60:(570.5,703.3),
70:(620.3,756.2),
75:(516.5,777.0),
80:(606.2,744.4),
85:(604.7,743.0),
90:(554.5,692.3),
110:(613.0,780.0),
175:(640.0,789.3),
180:(476.4,793.2),
290:(451.1,710.8),
420:(651.4,889.1),
470:(680.9,589.3),
473:(558.8,548.6),
800:(818.3,781.0),
900:(277.8,696.9),
910:(602.4,441.8),
1083:(898.1,704.8),
1549:(1042.2,787.4),
1666:(979.0,428.6),
2150:(706.9,105.1),
2250:(1145.2,405.6),
2428:(571.9,18.5),
2438:(679.4,21.4),
3350:(291.1,655.5),
3700:(892.6,500.2),
3733:(646.3,315.8),
3771:(666.1,318.7),
3825:(663.4,282.8),
3900:(1006.4,649.0),
3919:(639.9,277.5),
3985:(1041.8,742.0),
4000:(654.5,268.9),
4300:(962.5,330.1),
4364:(656.6,158.1),
4371:(668.3,164.2),
4700:(1164.4,466.1),
4900:(1050.0,214.5),
4965:(676.6,3.4),
5600:(399.1,763.4),
6090:(580.9,508.9),
6190:(590.0,427.1),
6300:(835.5,836.1),
6347:(880.9,663.4),
6354:(871.8,663.4),
6402:(890.0,736.1),
6755:(635.5,327.1),
6876:(1017.3,772.5),
6917:(680.9,263.4),
7200:(735.5,190.7),
7235:(1044.5,481.6),
7389:(1080.9,536.1),
7434:(617.3,163.4),
7484:(1135.5,763.4),
7567:(1153.6,790.7),
7607:(571.8,136.1),
7690:(690.0,127.0),
7768:(735.5,118.0),
7838:(780.9,118.0),
7882:(690.0,81.6),
}
P.update(PX)
REACH = {'smoke': 900.0, 'fire': 200.0, 'he': 200.0, 'flash': 250.0}


def d2(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])

def reached(me, node):
    if me.get('node') == node:
        return True
    p = P.get(node)
    return bool(p) and d2(me['pos'], p) < 16.0

def gone(me, node, r=30.0):
    p = P.get(node)
    return bool(p) and d2(me['pos'], p) < r

def enemies(obs):
    side = obs['me']['side']
    out = []
    for c in obs.get('contacts') or ():
        if c.get('side') != side and c.get('exposure', 0) > 0:
            out.append(c)
    return out

def best_enemy(obs):
    es = enemies(obs)
    if not es:
        return None
    return max(es, key=lambda c: (c.get('hit_pct', 0), c.get('exposure', 0)))

def can_throw(obs):
    me = obs['me']
    return (not me.get('throwing')) and obs['turn'] >= me.get('next_throw_turn', 0) \
        and obs['turn'] >= me.get('gun_after_throw', 0)

def throw_at(obs, memory, name, item):
    """只在标准投掷的起手区内出手。"""
    me = obs['me']
    if not me.get(item) or not can_throw(obs):
        return None
    kind, target, _ticks = (memory.get('lu') or LU)[name]
    if name in (me.get('lineups') or ()):
        return [kind, target]
    return None

def plain_throw(obs, memory, kind, item, target):
    """普通投掷（射程内）。"""
    me = obs['me']
    if not me.get(item) or not can_throw(obs):
        return None
    p = P.get(target)
    if p and d2(me['pos'], p) <= REACH.get(kind, 200.0):
        return [kind, target]
    return None

def step(obs, memory, key, wps):
    """沿 (节点, 预瞄) 列表前进；到位后架枪。"""
    me = obs['me']
    i = min(memory.get(key, 0), len(wps) - 1)
    while i < len(wps) - 1 and reached(me, wps[i][0]):
        i += 1
    memory[key] = i
    node, pre = wps[i]
    if i == len(wps) - 1:
        p = P.get(node)
        if reached(me, node) or (p and d2(me['pos'], p) < 30.0):
            return ['hold', pre]
    return ['strafe', node, pre]

def blocked_tick(obs, memory):
    """只有上一拍确实在尝试移动时被挡才算堵；原地架枪被队友挤到不算（否则会误触发横移脱困）。"""
    if obs['me'].get('move_blocked') and memory.get('tried'):
        memory['blk'] = memory.get('blk', 0) + 1
    else:
        memory['blk'] = 0

def say(obs, text):
    me = obs['me']
    if obs['turn'] >= me.get('radio_ready', 0):
        return text
    return None

def region(node):
    p = P.get(node)
    if not p:
        return 'm'
    x, y = p
    if x < 800 and y < 470:
        return 'b'
    if x > 900 and y > 420:
        return 'a'
    return 'm'

def track(obs, memory):
    """记录敌方存活、警报区域、队友受伤。"""
    side = obs['me']['side']
    base = 0 if side == 0 else 5
    alive = memory.setdefault('alive', list(range(5 - base, 10 - base)))
    for ev in obs.get('killfeed') or ():
        v = ev.get('victim')
        if v in alive:
            alive.remove(v)
        k = ev.get('killer')
        if k is not None and k != v:
            memory['last_kill'] = [k, ev.get('weapon')]
    if side == 0:
        if obs['me'].get('has_c4'):
            memory['c4pos'] = list(obs['me']['pos'][:2])
        for tm in obs.get('teammates') or ():
            if tm.get('has_c4') and tm.get('pos'):
                memory['c4pos'] = list(tm['pos'][:2])
    if side == 1:
        al = memory.setdefault('alert', {'a': 0, 'b': 0})
        prev = memory.setdefault('hp', {})
        for tm in obs.get('teammates') or ():
            h = tm.get('hp')
            if h is None:
                continue
            old = prev.get(tm['id'])
            if old is not None and h < old:
                r = region(tm.get('node'))
                if r in al:
                    al[r] = obs['turn']
            prev[tm['id']] = h
        for f in obs.get('footsteps') or ():
            r = region(f.get('node'))
            if r in al:
                al[r] = obs['turn']
        for c in enemies(obs):
            r = region(c.get('node'))
            if r in al:
                al[r] = obs['turn']
    return alive

FIRE_R = 28.0  # board.utility.fire_radius

def fire_zones(obs):
    """已接触或可见的火区：[(中心坐标, 到期拍)]。"""
    out = []
    for z in obs['me'].get('zones') or ():
        if z.get('kind') != 'fire' or z.get('until', 0) <= obs['turn']:
            continue
        p = P.get(z.get('node'))
        if p:
            out.append((p, z['until']))
    return out

def fire_covers(obs, node, margin=6.0):
    """已知火区是否还盖住该节点。"""
    p = P.get(node)
    if not p:
        return False
    for c, until in fire_zones(obs):
        if d2(p, c) <= FIRE_R + margin and until > obs['turn']:
            return True
    return False

def fire_safe(obs, margin=6.0, limit=130.0):
    """离所有已知火区都够远、且从当前位置走过去的每一步都不该多踩火的最近几个节点。
    - 人在火里：终点必须比现在离火心更远，路上最多再靠近火心 3 个单位（否则会选到折返点，
      G096R10 在 6196 反复折返被烧死）；
    - 人在火外：起点到目标的直线不许擦过火区。"""
    me = obs['me']
    zones = fire_zones(obs)
    if not zones:
        return []
    mx, my = me['pos'][0], me['pos'][1]
    cand = []
    for n, p in P.items():
        d = d2(me['pos'], p)
        if d > limit or d < 1.0:
            continue
        ok = True
        for c, _u in zones:
            dc = d2(p, c)
            if dc <= FIRE_R + margin:
                ok = False
                break
            ax, ay = mx - c[0], my - c[1]
            cur = math.hypot(ax, ay)
            dx, dy = p[0] - mx, p[1] - my
            dd = dx * dx + dy * dy
            t = 0.0 if dd <= 0.0 else max(0.0, min(1.0, -(ax * dx + ay * dy) / dd))
            near = math.hypot(ax + t * dx, ay + t * dy)
            if cur <= FIRE_R + margin:
                if near < cur - 3.0 or dc <= cur:
                    ok = False
                    break
            elif near <= FIRE_R + margin:
                ok = False
                break
        if ok:
            cand.append((d, n))
    cand.sort()
    return [n for _, n in cand[:6]]

def is_cap(obs):
    return obs['me']['id'] == obs.get('captain_id')

FORCE_PLAN = {7: 'A'}  # R7：对手硬锁 4B 堆防（5/6/7/9 守 B，仅 8 号单守 A）且对方上半场 0 暂停，改打 A 打 5v1

def buy_mode(obs):
    """全队购买档位（队长第 0 拍广播用）。按全队平均现金判定，避免队长个人穷就广播 ECO
    （R6 教训：队长 1450 发 ECO，全队均额 6830 却自废两人）。"""
    me = obs['me']
    cashes = [me['cash']]
    for tm in obs.get('teammates') or ():
        c = tm.get('cash')
        if isinstance(c, (int, float)) and not isinstance(c, bool):
            cashes.append(c)
    cash = max(me['cash'], sum(cashes) / float(len(cashes)))
    full = 3700 if me['side'] == 0 else 3900
    force = 2150 if me['side'] == 0 else 2250
    if cash >= full:
        return 'FULL'
    if cash >= force:
        return 'FORCE'
    if cash < 1000:
        return 'PISTOL'
    return 'ECO'

def pick_def(obs, memory):
    """CT 阵型：默认 212；连续两局 B 点下包且输掉，下一局 4B 一次。"""
    match = obs.get('match') or {}
    notes = memory.setdefault('match_memory', {})
    rnd = match.get('round')
    if notes.get('dround') != rnd:
        last = match.get('previous')
        lost_b = False
        if last and notes.get('dplayed') == last.get('round'):
            lost_b = notes.get('dsite') == 'B' and last.get('winner') != match.get('team')
        if notes.get('dfour'):
            notes['b_loss'] = 0
        else:
            notes['b_loss'] = notes.get('b_loss', 0) + (1 if lost_b else 0)
        notes['dfour'] = notes.get('b_loss', 0) >= 2
        notes['dround'] = rnd
        notes['dplayed'] = rnd
        notes['dsite'] = None
    return '4B' if notes.get('dfour') else '212'

def hear(obs, memory):
    """只听队长的口令：ATTACK A/B、DEF 212/4B、GO。"""
    cid = obs.get('captain_id')
    for m in obs.get('radio') or ():
        if m.get('sender') != cid:
            continue
        t = str(m.get('text') or '')
        if t.startswith('ATTACK ') and t[-1] in 'AB':
            if memory.get('order') != t[-1]:
                memory['order'] = t[-1]
                memory['go_at'] = obs['turn'] + (150 if t[-1] == 'B' else 145)
        elif t.startswith('DEF '):
            memory['def'] = t[4:]
        elif t == 'GO':
            memory['go_now'] = obs['turn']
    return memory

def buy(obs, memory):
    me = obs['me']
    side = me['side']
    cash = me['cash']
    idx = me['id'] - (0 if side == 0 else 5)
    ls = obs.get('loss_streak', 0)
    items = []
    if side == 0:
        if cash >= 4900:
            items = ['rifle', 'helmet', 'flash', 'smoke', 'fire', 'he']
        elif cash >= 4000:
            items = ['rifle', 'helmet', 'smoke']
        elif cash >= 3700:
            items = ['rifle', 'helmet']
        elif cash >= 3350:
            items = ['rifle', 'armor']
        elif cash >= 2150:
            # 强起（队长 R2 定案 BUY FORCE）：SMG+头盔甲+闪，余钱够再补烟/火，绝不买长枪花超。
            items = ['smg', 'helmet', 'flash']
            if cash >= 2550:
                items.append('smoke')
            if cash >= 2950:
                items.append('fire')
        elif cash >= 800 and not me['primary']:
            items = ['armor']
            if cash >= 1300:
                items.append('smoke')
    else:
        if idx == 4 and cash >= 6300 and not me['primary']:
            items = ['awp', 'helmet', 'smoke', 'flash', 'fire']
        elif cash >= 5600:
            items = ['rifle', 'helmet', 'defuse_kit', 'smoke', 'flash', 'fire', 'he']
        elif cash >= 4700:
            items = ['rifle', 'helmet', 'defuse_kit', 'smoke']
        elif cash >= 4300:
            items = ['rifle', 'helmet', 'defuse_kit']
        elif cash >= 3900:
            items = ['rifle', 'helmet']
        elif cash >= 3550 and not me['primary']:
            # R14：3650 档不再买 SMG/裸甲。长枪优先；已有满甲补头盔 350，空身买甲 650。
            items = ['rifle'] + (['helmet'] if me.get('armor', 0) >= 100 else ['armor'])
        elif cash >= 2250 and ls >= 2:
            items = ['smg', 'helmet']
        elif cash >= 800 and not me['primary']:
            items = ['armor']
    r = {'action': ['buy'] + items} if items and obs['turn'] < 9 else {}
    if is_cap(obs):
        if obs['turn'] == 0:
            memory['order'] = pick_plan(obs, memory) if me['side'] == 0 else 'B'
            r['say'] = 'BUY ' + buy_mode(obs)
        elif obs['turn'] == 5:
            if me['side'] == 0:
                r['say'] = 'ATTACK ' + memory.get('order', 'B')
            else:
                r['say'] = 'DEF ' + pick_def(obs, memory)
    return r


def travel(obs, memory, node, pre):
    """长距离移动：安静时切刀跑，接近或接敌后切回枪。"""
    me = obs['me']
    p = P.get(node)
    dist = d2(me['pos'], p) if p else 0.0
    seen = memory.get('seen')
    quiet = seen is None or obs['turn'] - seen[1] > 50
    if quiet and dist > 170.0:
        if not me.get('knife'):
            return ['knife']
        return ['move', node]
    if me.get('knife'):
        return ['switch']
    return ['strafe', node, pre]

# ---------------- T 方 ----------------
# 集合点全部选在中路前压（5550/5561/334/437）看不到的节点：6467/6469/908/3621/3667
B_STAGE = {0: (6467, 6906), 1: (908, 3119), 2: (6469, 6906), 3: (3621, 6906), 4: (3667, 6906)}
B_UTIL = {1: ((-8, 'T_STONE_POP_FLASH', 'flash'),), 2: ((-30, 'B_CT_SMOKE', 'smoke'), (-8, 'B_DARK_FIRE', 'fire')),
          3: ((-24, 'B_COFFINS_SMOKE', 'smoke'),)}
# 香蕉道：先到半墙，再到顶部集合，够三人再一起进点
B_PRE = {0: [(3771, 6906), (6970, 1670)], 1: [(3771, 6970), (6970, 1670)],
         2: [(3771, 6970), (6970, 2210)], 3: [(3621, 6970), (6970, 1670)],
         4: [(3479, 6906), (3771, 6970), (6970, 1670)]}
# 进点后各自散到包点后的架枪位（下包后再由 B_POST 接管）
B_IN = {
 0: [(1670, 4962), (7610, 7949), (1895, 4962)],
 1: [(1670, 2210), (2165, 4962), (7187, 7885)],
 2: [(1670, 4547), (4547, 4547)],
 3: [(6970, 7949), (7710, 7949), (4547, 2210), (7191, 6970)],
 4: [(6970, 4962), (7949, 2210), (8202, 4547)],
}
B_POST = {0: (1895, 4962), 1: (7187, 7885), 2: (7956, 7885), 3: (7191, 6970), 4: (8202, 4547)}
A_STAGE = {0: (5225, 5550), 1: (5309, 5550), 2: (5225, 5550), 3: (6330, 3872), 4: (5225, 5550)}
A_UTIL = {1: ((-90, 'A_LONG_SMOKE', 'smoke'),), 3: ((-45, 'A_HAY_SMOKE', 'smoke'),)}
# A 点：五人全走公寓，避免两人过中路被大狙（bracket 架 peek）逐个点名
A_EXEC = {
 0: [(5309, 5550), (5225, 5550), (6172, 3872), (6330, 3872), (6731, 4295), (3872, 4295), (3643, 6796), (1432, 6796), (6796, 1509)],
 1: [(5309, 5550), (5225, 5550), (6172, 3872), (6330, 3872), (6731, 4295), (3872, 4295), (3643, 6796), (1432, 6796), (1646, 7390)],
 2: [(5225, 5550), (6172, 3872), (6330, 3872), (6731, 4295), (3872, 4295), (3643, 6796), (1406, 1406)],
 3: [(6330, 3872), (6731, 4295), (3872, 4295), (1509, 4295), (4295, 3643)],
 4: [(5225, 5550), (6172, 3872), (6330, 3872), (6731, 4295), (3872, 4295), (1509, 4295), (1725, 3872)],
}
A_POST = {0: (6796, 1509), 1: (1646, 7390), 2: (1646, 7390), 3: (4295, 3643), 4: (1725, 3872)}

def t_roles(obs):
    me = obs['me']
    carrier = None
    for tm in obs.get('teammates') or ():
        if tm.get('has_c4'):
            carrier = tm['id']
    if me.get('has_c4'):
        carrier = me['id']
    order = [0, 1, 2, 3, 4]
    if carrier is not None and carrier != 2:
        k = order.index(carrier)
        order[k], order[2] = order[2], order[k]
    return order.index(me['id'])

B_FAIL_LIMIT = 3  # B 开局连输这么多局就主动改打 A 一次

def pick_plan(obs, memory):
    """开局计划。默认全队打 B；B 开局连续输 B_FAIL_LIMIT 局就主动改打 A（再回 B 交替试探），
    A 打赢则继续打 A；FORCE_PLAN 指定局强制打 A（R7 对手硬锁 4B 堆防）。"""
    match = obs.get('match') or {}
    notes = memory.setdefault('match_memory', {})
    rnd = match.get('round')
    if notes.get('round') != rnd:
        last = match.get('previous')
        last_plan = notes.get('plan', 'B')
        last_won = False
        if last and notes.get('played') == last.get('round'):
            s = notes.get('plan', 'B')
            won = last.get('winner') == match.get('team')
            t_round = notes.get('pside') == 0  # 上一局确实是 T 方在用这个开局计划
            notes[s + '_n'] = notes.get(s + '_n', 0) + 1
            notes[s + '_w'] = notes.get(s + '_w', 0) + (1 if won else 0)
            # 只有上一局确实是 B 开局且输了才累加；A 局或 B 胜都清零（不连环换点）
            notes['b_fail'] = notes.get('b_fail', 0) + 1 if (t_round and s == 'B' and not won) else 0
            last_plan, last_won = s, won
        an = notes.get('A_n', 0)
        aw = notes.get('A_w', 0)
        plan = 'A' if (notes.get('b_fail', 0) >= B_FAIL_LIMIT or (an >= 2 and aw * 2 > an)) else 'B'
        if last_plan == 'A' and last_won:
            plan = 'A'  # A 打赢就继续打 A
        try:
            forced = FORCE_PLAN.get(int(rnd))
        except (TypeError, ValueError):
            forced = None
        if forced:
            plan = forced
        notes['plan'] = plan
        notes['round'] = rnd
        notes['played'] = rnd
        notes['pside'] = obs['me']['side']
    return notes.get('plan', 'B')

def near_count(obs, node, radius):
    p = P[node]
    n = 1 if d2(obs['me']['pos'], p) <= radius else 0
    for tm in obs.get('teammates') or ():
        if d2(tm.get('pos', p), p) <= radius:
            n += 1
    return n

def go_step(obs, memory, key, wps):
    a = step(obs, memory, key, wps)
    if a[0] == 'strafe':
        node = wps[min(memory.get(key, 0), len(wps) - 1)][0]
        if memory.get('blk', 0) >= 6:
            # 被队友挡住：直接朝目标走，不再预瞄
            return ['move', node]
        a = travel(obs, memory, node, a[2])
    return a

def maybe_switch(obs, memory):
    """队长临场转点：B 局 22 秒后还没下包、我方只剩 2-3 人（前点被重防打掉）→ 喊 SWITCH A 改打 A。
    依据：G105 11 个 T 输局里 10 局、G096 7 个输局全部在 turn112-160 出现"未下包且只剩 3 人"，
    而所有赢局都没有出现（G096 赢局首次阵亡在 turn162 之后），所以这个条件不会在能赢的局触发。
    全队 5 席都认 SWITCH；自己同步改 plan，9 秒后按定时 GO 进 A。阵亡的队长也能广播。"""
    me = obs['me']
    turn = obs['turn']
    if not is_cap(obs) or me['side'] != 0 or memory.get('order', 'B') != 'B':
        return None
    if memory.get('sw_done') or turn < 112 or turn > 160 or obs.get('site'):
        return None
    total = len(obs.get('teammates') or ()) + (1 if me.get('hp') else 0)
    if total > 3 or total < 2:
        return None
    s = say(obs, 'SWITCH A')
    if not s:
        return None
    memory['sw_done'] = True
    memory['order'] = 'A'
    memory['go'] = turn + 45
    for k in ('appr', 'exec', 'pre', 'in', 'post', 'flow', 'ftry', 'go_said'):
        memory.pop(k, None)
    for k in list(memory):
        if k.startswith('threw_'):
            memory.pop(k, None)
    return s

def t_side(obs, memory):
    me = obs['me']
    turn = obs['turn']
    role = t_roles(obs)
    plan = memory.get('order') if memory.get('order') in ('A', 'B') else 'B'
    B = plan == 'B'
    sn = 4547 if B else 1406
    go = memory.setdefault('go', 100)  # A/B 开局都是 turn100 发 GO
    if is_cap(obs) and turn >= go and not memory.get('go_said'):
        # 定时 GO：B 约 22 秒。全队已约定 turn<100 不过半墙，GO 后一起进。
        s = say(obs, 'GO')
        if s:
            memory['go_said'] = turn
            return {'say': s}
    blocked_tick(obs, memory)
    if obs.get('site'):
        if obs.get('fuse') and obs['fuse'] - turn < 35:
            far = 3479 if B else 5309
            return {'action': travel(obs, memory, far, far)}
        node, pre = (B_POST if B else A_POST)[role]
        return {'action': go_step(obs, memory, 'post', [(node, pre)])}
    drop = obs.get('dropped_c4')
    if drop and not me.get('has_c4'):
        dp = P.get(drop) or memory.get('c4pos')
        if dp:
            mine = d2(me['pos'], dp)
            if all(mine <= d2(tm.get('pos', dp), dp) + 0.01 for tm in (obs.get('teammates') or ())):
                return {'action': travel(obs, memory, drop if drop in P else sn, sn)}
    if turn < go and turn < 10 + 290:
        node, pre = (B_STAGE if B else A_STAGE)[role]
        if B:
            # 全队约定：turn<GO 之前谁也不过半墙。我 0 号（带包时 t_roles 把我换成 role 2）守 bottom(908)：
            # 908 是唯一对 6814/6844/3841/6970/3473/5550 全部不可见的点；带包者去 6469 会在 16-18s
            # 被前压到 6844/3841 的 6 号打死（G066R03、G067R05/R06、G070R07/R10、G072R15/R19/R22/R37/R46）。
            # 必须站到节点本身：停在 30 单位外的 831/6196 会被 6814 看到（G089R07 在 3253 被 17.0s 打死）。
            # 已知火区盖住 908 时改在 6053 等火灭：908 距 CT 香蕉道火落点(910)只有 18，火区半径 28，
            # 站在 908 必被烧；6053 距火心 40 且对 6814/6844/3841/6970 不可见。火灭后回 908。
            stage = 6053 if fire_covers(obs, 908) else 908
            if me.get('node') == stage:
                return {'action': ['hold', 6906]}
            if memory.get('blk', 0) >= 10:
                memory['jam'] = turn
                return {'action': ['hold', 6906]}
            return {'action': travel(obs, memory, stage, 6906)}
        for off, name, item in (B_UTIL if B else A_UTIL).get(role, ()):
            key = 'threw_' + name
            if turn >= go + off and not memory.get(key):
                a = throw_at(obs, memory, name, item)
                if a:
                    memory[key] = True
                    return {'action': a}
                if not me.get(item) or turn > go + off + 20:
                    memory[key] = True
        a = step(obs, memory, 'appr', [(node, pre)])
        if a[0] == 'hold':
            return {'action': ['hold', pre]}
        if memory.get('blk', 0) >= 10:
            # 被队友堵死：标记为 jam，交给 unstick 横移脱困（G006 R3 两人同节点互顶整局）
            memory['jam'] = turn
            return {'action': ['hold', pre]}
        return {'action': travel(obs, memory, node, pre)}
    memory['flow'] = True
    if me.get('has_c4'):
        if me.get('use_site'):
            return {'action': ['use']}
        if d2(me['pos'], P[sn]) < 45.0:
            return {'action': ['move', sn]}
    if B:
        pre_wps = B_PRE[role]
        i = min(memory.get('pre', 0), len(pre_wps) - 1)
        while i < len(pre_wps) - 1 and reached(me, pre_wps[i][0]):
            i += 1
        memory['pre'] = i
        if i == len(pre_wps) - 1 and (reached(me, 6970) or d2(me['pos'], P[6970]) < 30.0):
            # 顶部集合：够三人（或只剩三人以下）再进点
            need = min(3, 1 + len(obs.get('teammates') or ()))
            if near_count(obs, 6970, 110) < need and turn < go + 25:
                return {'action': ['hold', 1670]}
            memory['in'] = True
        if not memory.get('in'):
            return {'action': go_step(obs, memory, 'pre', pre_wps)}
        return {'action': go_step(obs, memory, 'exec', B_IN[role])}
    return {'action': go_step(obs, memory, 'exec', A_EXEC[role])}

# ---------------- CT 方 ----------------
CT_STAGE = {0: 4029, 1: 3841, 2: 1609, 3: 7481, 4: 3473}
CT_AIM = {0: 1162, 1: 1162, 2: 3872, 3: 3643, 4: 5550}
# 香蕉道雷火闪反清：(相对触发拍的延迟, 投掷名, 道具)。0 号先火，1 号烟+火+雷+闪。
CT_CLEAR = {0: ((0, 'CT_BANANA_FIRE', 'fire'), (12, 'CT_BANANA_HE', 'he')),
            1: ((0, 'CT_B_ENTRY_SMOKE', 'smoke'), (10, 'CT_BANANA_FIRE', 'fire'), (20, 'CT_BANANA_HE', 'he'),
                (30, 'CT_BANANA_FLASH', 'flash'))}
CT_PUSH = {0: [(4029, 1162), (1162, 3479)], 1: [(3841, 1162), (1162, 3479)]}
B_RETAKE = {0: [(6970, 3667), (6970, 1670), (4547, 2210)], 1: [(6970, 3667), (6970, 1670), (4547, 2210)],
            2: [(2210, 7885), (4547, 4547)], 3: [(2210, 7885), (4547, 4547)], 4: [(3473, 5918), (2210, 7885), (4547, 4547)]}
A_RETAKE = {0: [(2210, 7369), (7090, 3595), (1406, 3872)], 1: [(2210, 7369), (7090, 3595), (1406, 3872)],
            2: [(1646, 3872), (1406, 1406)], 3: [(4295, 6370), (1406, 1406)], 4: [(8595, 3473), (6370, 6374), (1406, 6796)]}

def ct_retake(obs, memory, site):
    me = obs['me']
    role = me['id'] - 5
    wps = (B_RETAKE if site == 'B' else A_RETAKE)[role]
    sn = 4547 if site == 'B' else 1406
    sp = P[sn]
    mates = [(tm['id'], tm.get('pos')) for tm in (obs.get('teammates') or ())]
    mates.append((me['id'], me['pos']))
    order = sorted((d2(p, sp), i) for i, p in mates)
    dme = d2(me['pos'], sp)
    # 回防先在第一站集合，避免一个一个送
    t0 = memory.setdefault('rt0', obs['turn'])
    stage = wps[0][0]
    if dme > 40.0 and obs['turn'] - t0 < 55:
        need = min(3, len(mates))
        if near_count(obs, stage, 70) < need:
            return {'action': go_step(obs, memory, 'gather', [wps[0]])}
    if dme < 26.0 or (me['id'] == order[0][1] and dme < 70.0):
        if me.get('use_site') or dme < 12.0:
            return {'action': ['use']}
        return {'action': travel(obs, memory, sn, 2210)}
    return {'action': go_step(obs, memory, 'retake', wps)}

def ct_side(obs, memory):
    me = obs['me']
    turn = obs['turn']
    role = me['id'] - 5
    blocked_tick(obs, memory)
    if obs.get('site'):
        mm = memory.setdefault('match_memory', {})
        if mm.get('dsite') != obs['site']:
            mm['dsite'] = obs['site']
        return ct_retake(obs, memory, obs['site'])
    al = memory.setdefault('alert', {'a': 0, 'b': 0})
    tb = al.get('b', 0)
    if role in CT_CLEAR and tb and turn - tb < 70:
        for off, name, item in CT_CLEAR[role]:
            key = 'threw_' + name
            if memory.get(key) or turn < tb + off:
                continue
            a = throw_at(obs, memory, name, item)
            if a:
                memory[key] = True
                return {'action': a}
            if not me.get(item) or turn > tb + off + 20:
                memory[key] = True
        if memory.get('threw_CT_BANANA_FLASH') and turn >= tb + 45 and role == 0:
            return {'action': go_step(obs, memory, 'push', CT_PUSH[0])}
    node = CT_STAGE[role]
    pre = CT_AIM[role]
    ta = al.get('a', 0)
    if role in (0, 1) and ta and turn - ta < 80 and tb < ta - 20:
        node, pre = 2210, 7369
    if role == 2 and tb and turn - tb < 60 and ta < tb - 30:
        node, pre = 2210, 7885
    if role == 3 and tb and turn - tb < 50 and ta < tb - 40 and memory.get('threw_CT_BANANA_FLASH'):
        node, pre = 2210, 7885
    if role == 4 and tb and turn - tb < 60 and ta < tb - 30 and memory.get('threw_CT_BANANA_FLASH'):
        node, pre = 2210, 7885
    if memory.get('blk', 0) >= 10:
        memory['jam'] = turn
        return {'action': ['hold', pre]}
    return {'action': go_step(obs, memory, 'base', [(node, pre)])}

# ---------------- 公共战斗层 ----------------
def combat(obs, memory):
    me = obs['me']
    if not me['hp']:
        if me['side'] == 0 and is_cap(obs) and obs['turn'] >= memory.get('go', 9999) \
                and not memory.get('go_said'):
            s = say(obs, 'GO')
            if s:
                memory['go_said'] = obs['turn']
                return {'say': s}
        if not memory.get('down'):
            memory['down'] = True
            r = region(me.get('node'))
            t = 'DOWN ' + ('AB'[r == 'b'] if r in ('a', 'b') else 'M')
            last = memory.get('seen')
            if last is not None:
                t += ' ENEMY ' + str(last[0])
            s = say(obs, t)
            if s:
                return {'say': s}
        if is_cap(obs) and obs.get('site') and memory.get('cap_site') != obs['site']:
            memory['cap_site'] = obs['site']
            s = say(obs, 'ENEMY ' + obs['site'])
            if s:
                return {'say': s}
        return {}
    gun = me.get('gun')
    ammo = me.get('ammo', {}).get(gun, 0) if gun else 0
    es = enemies(obs)
    if not me.get('in_fire'):
        memory.pop('ftry', None)
    if me.get('in_fire'):
        e = best_enemy(obs)
        if e and e.get('hit_pct', 0) > 30 and ammo > 0 and not me.get('knife'):
            return {'action': ['shoot', e['id']]}
        if me['side'] == 0:
            # T：朝最近的火区外节点撤。旧版固定退 3119（tramp），路上被队友站位挡住时
            # 会在火里原地烧死（G096R10 t=72-95 满血烧到 0；G095R01/G105R01 同）。
            cand = fire_safe(obs)
            if cand:
                i = min(memory.get('ftry', 0), len(cand) - 1)
                if me.get('move_blocked') and memory.get('tried'):
                    i = min(i + 1, len(cand) - 1)
                    memory['ftry'] = i
                return {'action': ['move', cand[i]]}
            # 正踩在火心（到火心距离 0）时没有"背离"方向：直接朝最近的火外节点走
            near = []
            for c, _u in fire_zones(obs):
                for n, p in P.items():
                    dc = d2(p, c)
                    if dc > FIRE_R + 6.0:
                        near.append((d2(me['pos'], p) + dc, n))
            if near:
                near.sort()
                return {'action': ['move', near[0][1]]}
        back = 2210 if me['side'] == 1 else 3119
        return {'action': ['move', back]}
    if obs['turn'] < me.get('blind_until', 0) and not es:
        return {'action': ['wait']}
    if es:
        e = best_enemy(obs)
        memory['seen'] = [e.get('node'), obs['turn']]
        if me.get('knife'):
            return {'action': ['switch']}
        if e.get('exposure', 0) >= 50:
            if ammo <= 0:
                if me.get('reserve', {}).get(gun, 0) > 0:
                    return {'action': ['reload']}
                return {'action': ['switch']}
            if obs['turn'] >= me.get('ready', 0):
                return {'action': ['shoot', e['id']]}
            return {'action': ['hold', e.get('node')]}
        # 只露一点：进攻推进时边走边瞄，防守时站定架枪
        if memory.get('flow'):
            return {'_pre': e.get('node')}
        return {'action': ['hold', e.get('node')]}
    for d in obs.get('defuse_sounds') or ():
        if d.get('source') == 'defuse_sound':
            if ammo > 0 and not me.get('knife'):
                return {'action': ['shoot', d['id']]}
            return {'action': ['hold', d.get('node')]}
    dmg = me.get('damage_taken') or {}
    if (dmg.get('bullet') or dmg.get('he')) and not es:
        memory['hurt'] = obs['turn']
    if obs['turn'] - memory.get('hurt', -999) < 16 and not es and not me.get('knife'):
        n = threat_node(obs)
        if memory.get('flow'):
            return {'_pre': n}
        return {'action': ['hold', n]}
    if not me.get('knife') and gun in ('rifle', 'smg', 'awp', 'pistol', 'deagle') and ammo <= 5 \
            and me.get('reserve', {}).get(gun, 0) > 0 and obs['turn'] >= me.get('reload_at', 0):
        return {'action': ['reload']}
    return None

def threat_node(obs):
    """背后中弹又看不到人：朝身后的最近节点转身。"""
    me = obs['me']
    yaw = math.radians(me.get('yaw', 0))
    x = me['pos'][0] - 110.0 * math.cos(yaw)
    y = me['pos'][1] - 110.0 * math.sin(yaw)
    best = None
    bd = 1e18
    for n, p in P.items():
        d = (p[0] - x) ** 2 + (p[1] - y) ** 2
        if d < bd:
            bd = d
            best = n
    return best

def unstick(obs, memory, r):
    """连续 12 拍在移动却没挪动：横移几步换位，再继续走。"""
    a = r.get('action')
    me = obs['me']
    jam = obs['turn'] - memory.get('jam', -99) <= 1
    trying = bool(a) and len(a) >= 2 and isinstance(a[1], int) and (
        a[0] in ('strafe', 'move', 'walk') or (a[0] == 'hold' and jam))
    if trying:
        memory['mv'] = memory.get('mv', 0) + 1
        if memory['mv'] >= 12:
            p = me['pos']
            q = memory.get('wpos')
            if q and d2(p, q) < 2.5 and not memory.get('side'):
                n = memory.get('stuck', 0) + 1
                memory['stuck'] = n
                memory['side'] = ['left' if memory.get('sdir') == 'right' else 'right', 8 + 6 * min(n, 2),
                                  a[2] if len(a) > 2 else None]
            elif q:
                memory['stuck'] = 0
            memory['wpos'] = [p[0], p[1]]
            memory['mv'] = 0
    else:
        memory['mv'] = 0
    s = memory.get('side')
    if s:
        if s[1] <= 0:
            memory.pop('side')
            memory['sdir'] = s[0]
        else:
            s[1] -= 1
            return {'action': ['move', s[0], 12.5] + ([s[2]] if s[2] is not None else [])}
    return r

def decide(obs, memory):
    turn = obs.get('turn', 0)
    if turn == 0:
        b = obs.get('board') or {}
        lu = dict(LU)
        for name, row in ((b.get('utility') or {}).get('lineups') or {}).items():
            lu[name] = (row['kind'], row['target'], row.get('travel_ticks', 8))
        memory['lu'] = lu
    hear(obs, memory)
    if obs.get('phase') == 'buy':
        return buy(obs, memory)
    if turn == 10:
        for k in ('alive', 'alert', 'hp', 'seen', 'down', 'go', 'blk', 'flow', 'in', 'pre', 'mv', 'wpos', 'side', 'go_said', 'cap_site',
                  'rt0', 'c4pos', 'hurt', 'jam', 'stuck', 'ftry', 'sw_done'):
            memory.pop(k, None)
        for k in list(memory):
            if k.startswith('threw_') or k in ('appr', 'exec', 'post', 'base', 'retake', 'push', 'gather'):
                memory.pop(k, None)
        memory['go'] = 100  # A/B 开局统一 turn100 发 GO（与队友 A 侧 exec_turn=100 对齐）
    track(obs, memory)
    if obs.get('post_round'):
        return {}
    # 队长到点必发 GO：不受自己是否正在交火/被闪/踩火影响，队友才能按时进点。
    go_say = None
    if obs['me']['side'] == 0 and is_cap(obs) and obs['turn'] >= memory.get('go', 100) \
            and not memory.get('go_said'):
        go_say = say(obs, 'GO')
        if go_say:
            memory['go_said'] = obs['turn']

    def fin(x):
        if go_say and isinstance(x, dict) and 'say' not in x:
            x = dict(x)
            x['say'] = go_say
        return x

    if obs['me']['side'] == 0:
        sw = maybe_switch(obs, memory)
        if sw:
            return fin({'say': sw})
    c = combat(obs, memory)
    if c is not None and '_pre' not in c:
        a = c.get('action')
        memory['tried'] = bool(a) and a[0] in ('strafe', 'move', 'walk')
        return fin(c)
    if obs['me']['side'] == 0:
        r = t_side(obs, memory)
    else:
        r = ct_side(obs, memory)
    if c is not None and '_pre' in c:
        a = r.get('action')
        if a and a[0] in ('strafe', 'move') and len(a) >= 2:
            r = {'action': ['strafe', a[1], c['_pre']]}
        elif a and a[0] == 'hold':
            r = {'action': ['hold', c['_pre']]}
    a = r.get('action')
    memory['tried'] = bool(a) and a[0] in ('strafe', 'move', 'walk')
    return fin(unstick(obs, memory, r))

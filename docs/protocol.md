# CS2Sim 2.1.3 · 脚本接口与回放速查

首拍 `board.map` 给出地图名，`board.build` 给出地图数据版本。`board.rules_revision` 标记裁判版本。节点编号只在对应的地图和数据版本内有意义。旧脚本可继续导入 `map_dust2`，新脚本可导入 `cs2_map`。[地图接口](map-packs.md)

## 每拍怎样收发

示例选手为 [Easy Bot](../easy_bot.py)。脚本入口为 `decide(obs, memory)`。返回一个可序列化为 JSON 的字典，可以包含一个 `action` 和一句单行文本 `say`。省略动作表示等待。Standard 每小局重新置空 `memory`。Pro 可以[保留单图个人记忆](#pro-单图个人记忆)。严格模式为每席启动独立进程，首拍应在 3 秒内响应，后续每拍应在 0.2 秒内响应。

| 观察字段 | 含义 |
| --- | --- |
| `turn`、`phase`、`board` | 第 0–9 拍为 `buy`，第 10 拍开始 `live`，此时才开始计算 115 秒。`board` 在第 0 拍发送，含 `site_nodes`、`prices`、`timing`、`utility`、`movement`、`radio_calls` 等，后续需要的值可存进 `memory`。 |
| `me`、`captain_id`、`match` | `me.id` 是当前席号，T 为 0–4，CT 为 5–9。`me.side` 为 0 或 1，`me.role` 为 `captain` 或 `member`。`captain_id` 是当前阵营下队长的席号。在完整对局中，`match.round` 从 1 起，`match.score[match.team]` 是己方开局前的得分。 |
| `me.node`、`me.pos`、`me.yaw` | 临近的导航节点、实际连续雷达坐标和朝向。角度 0° 向雷达右方，90° 向下。地形含高度，同一片雷达区域可能有上下层。 |
| `teammates` | 其余存活队友的 `id`、`node`、`pos`、`yaw` 和 `hp`。隔墙、致盲或自己阵亡时照常更新。朝向从 2.0.4 起提供，与 `me.yaw` 同一坐标系。 |
| `contacts` | 可见队友、可见敌人及可射击的拆包声位置。用 `side` 筛选敌人，用 `source` 识别声源。队友看到的敌人不会自动共享。 |
| `killfeed` | 从 2.0.4 起，每拍给双方十席发送上一拍结算的全部击杀，包括自己阵亡的那一拍。无击杀时为 `[]`。 |
| `footsteps`、`defuse_sounds`、`radio` | 分别是本席听见的敌方脚步、拆包声和上一拍队友发来的广播。只听到脚步时，`hit_pct` 为 0。 |
| `site`、`fuse`、`dropped_c4` | 已安放时，`site` 为 `"A"` 或 `"B"`。剩余引爆秒数为 `(obs["fuse"] - obs["turn"]) * 0.2`。`dropped_c4` 给本席已知的地面 C4 节点。 |
| `ground_weapons`、`post_round` | 本席看到或够得着的枪，以及胜负锁定后剩余的行动时间。见[掉枪、捡枪和局后行动](#掉枪捡枪和局后行动)。 |

从 2.1.1 起，首拍的 `board.teammate_hp` 为 `True`。购买和实战期间，每拍都能从 `obs["teammates"]` 读取队友当前的整数血量 `hp`（1–100）。队友阵亡后会从列表中移除。检查附近是否有队友时可以直接遍历列表，兼容没有血量字段的旧版。敌人血量不公开。

击杀提示和队友雷达不消耗广播次数，也不引起分神。首拍的 `board.killfeed` 和 `board.teammate_yaw` 分别表示支持击杀提示和队友朝向。每条击杀给出击杀者席号 `killer`、阵亡者席号 `victim`、武器类别 `weapon`、实际名称 `name`、是否爆头 `headshot` 和是否误杀队友 `teamkill`。捡枪后按枪的实际型号显示。道具类别为 `he`、`fire` 或 `c4`。C4 爆炸的击杀者为 `None`，自伤出局时两个席号相同。提示不含坐标、朝向和伤害数值。每帧回放也记录当拍的 `killfeed`。

例如，想记住敌方还剩谁，可以在每次决策时更新本局的 `memory`。旧版裁判没有击杀提示时，敌方人数未知。

```python
if "killfeed" in obs:
    start = 5 if obs["me"]["side"] == 0 else 0
    alive = memory.setdefault("enemy_ids", list(range(start, start + 5)))
    for event in obs["killfeed"]:
        if event["victim"] in alive:
            alive.remove(event["victim"])
```

比如队长可以在购买拍返回 `{"action":["buy","armor"],"say":"ATTACK A"}`。在 800 元开局且未持甲时，这会花 650 元买甲。其余四名队友在第 1 拍从 `obs["radio"]` 收到 `sender`、`sent` 和 `text`。队友可以用 `sender == obs["captain_id"]` 核验身份，把约定的目标记入自己的 `memory`，然后返回本席的行动。

### 阵亡后如何报点

当首拍的 `board.radio_after_death` 为真，阵亡后每拍继续调用 `decide`，直到这一局结束。阵亡选手可以收听、报点或指挥，仍能查看存活队友的位置和公开的下包信息。裁判只处理她的 `say`，忽略角色动作。每次发言后冷却 5 拍，阵亡也不会重置冷却。活着的队友听到消息时仍按原规则分神。队内通信不发给对手，发送人也收不到自己的回声。

阵亡后 `contacts`、`footsteps`、`defuse_sounds`、`me.cues`、`me.smoke_cues`、`me.zones` 都为空。要补报敌人位置，脚本需要在生前把所见记进 `memory`。下面这个例子只报一次阵亡地点。即使没看清谁开的枪，选手也知道自己倒在哪个节点。

```python
me = obs["me"]
if not me["hp"]:
    if not memory.get("reported_down") and obs["turn"] >= me["radio_ready"]:
        memory["reported_down"] = True
        return {"say": f"我倒在节点 {me['node']}"}
    return {}
```

裁判不会代选手喊人回防。旧脚本若在 `hp == 0` 时直接返回空字典，仍会保持沉默。

## Pro 单图个人记忆

用 `python cs2sim.py scrim --pro --strict --overtime 4 --replay out/pro.json` 跑一张图。默认的 Standard 每局清空整个 `memory`，加 `--pro` 启用个人记忆。`--strict` 让十席分别在独立进程内运行。加时可单独开启，默认 12 平结束，`--overtime 4` 可以继续打最多四轮 MR3，每半场三局，半场初始资金 10000。

- 用 `obs.get("match", {}).get("mode") == "pro"` 判断。第一局 `memory` 仍是空字典。只有脚本写入的 `memory["match_memory"]` 会在小局最后一次决策后保存。其他键、进程全局变量均不作为单图记忆。用 `memory.pop("match_memory", None)` 删除笔记。注意 `memory.clear()` 也会清掉它。
- 即使十席都用同一份脚本，笔记也按原队伍和队内编号分开。换边时席号会变，笔记跟人走。阵亡、换边、加时都保留。每张新图从空白开始，包括 BO3 的第二、三张图。裁判不会把笔记写入广播、比赛结果或回放。队友之间用 `say` 交流。
- 每人最多 65536 字节，按紧凑 JSON 的 UTF-8 大小计算。顶层须为字典，键为字符串，值可用字符串、有限数值、布尔值、`None`、列表和嵌套字典。禁止不可无损还原的数据，如整数键、元组、集合或 `NaN`。本地校验失败时整局报错，不会截断笔记。
- Pro 的 `obs["match"]["previous"]` 首局为 `None`，随后只含上局编号 `round`、获胜队伍 `winner`、结局 `reason` 和下包完成拍 `plant_turn`（含购买阶段，未下包为 `None`）。判断胜负用 `previous["winner"] == obs["match"]["team"]`，换边后仍然有效。对方的隐蔽位置、路线和购买记录不会随之提供。

下面的例子让 T 方队长连续两局失利后换点。队长自己记输赢，队员靠无线电接收下一局的进攻目标。可放在源码目录作为 `player.py` 运行。切换条件来自示例脚本，裁判不会替选手调整战术。

```python
from easy_bot import decide as easy

def decide(obs, memory):
    match = obs.get("match", {})
    if match.get("mode") != "pro" or obs["me"]["side"] != 0:
        return easy(obs, memory)

    order = easy(obs, memory)
    if obs["turn"] == 0 and obs["me"]["id"] == obs["captain_id"]:
        notes = memory.setdefault("match_memory", {"site": "B", "losses": 0})
        last = match["previous"]
        if last and notes.get("attack_round") == last["round"]:
            lost = last["winner"] != match["team"]
            notes["losses"] = notes["losses"] + 1 if lost else 0
        else:
            notes["losses"] = 0
        if notes["losses"] >= 2:
            notes["site"] = "A" if notes["site"] == "B" else "B"
            notes["losses"] = 0
        notes["attack_round"] = match["round"]
        memory["site"] = notes["site"]
        order["say"] = "ATTACK " + notes["site"]
    for msg in obs["radio"]:
        if msg["sender"] == obs["captain_id"] and msg["text"] in ("ATTACK A", "ATTACK B"):
            memory["site"] = msg["text"][-1]
    return order
```

宿主使用 `runner.regulation(files, seed, pro=True, overtime=4)` 时，每次调用都会创建独立的单图记忆。自行调度各局的宿主在每张图开始时新建一个 `runner.MapMemory()`，同一张图的每局都把它作为 `map_memory=` 参数交给 `runner.match`。局号从 1 连续递增到最后一局加时。双方各自的队内顺序须保持不变。

## 1.1.5 的模拟时间

脚本仍然每 200 毫秒决策一次。对六类常规装备，裁判在两拍之间按毫秒计算目视目标的定位和装备恢复。脚本接口沿用原有动作。

- 每席同时只跟踪一名对手。首次定位和换人时，裁判根据连续可见历史、朝向差和距离计算所需时间。目标消失、重新出现时会复核这段历史。
- 继续跟踪同一名对手时，前后的模拟误差有关联。每席的装备状态按实际动作时间更新，定位期间也在恢复。切换目标不会清空这份状态。
- 查询 `hit_pct` 不会改变上述状态。观察时的估计值不能保证本拍内完成动作。比分和连杀数不参与这些计算。AWP 沿用先前的独立模型。

## 地图、移动与枪线

公共模块 `map_dust2.py` 提供节点编号。`SITES["A"]`、`SITES["B"]` 指向包点，`ENTRANCES["long"]`、`ENTRANCES["short"]`、`ENTRANCES["tunnels"]` 对应 A 大、A 小、B 洞入口，`MID_DOORS` 是中门。`XY`、`XYZ` 可按节点查询坐标。下表示例中的“节点”“距离”“席号”在脚本里应换成数值。

| 想做什么 | `action` 与结算 |
| --- | --- |
| 移动、静步 | `["move", 节点]`、`["walk", 节点]`。地面运动按 25 毫秒计算加速、减速和碰撞。用 `me.speed_ups` 查速度，`me.move_blocked` 查上一拍是否被人挡住。静步速度上限为所持武器跑速的 52%。 |
| 移动同时看另一处 | `["strafe", 目的节点, 预瞄节点]`，静步用 `["walk", 目的节点, 预瞄节点]`。移动时朝预瞄点转向。 |
| 探出半个身位 | `["move","right",12.5]` 向右横移 12.5 个 CS2 单位。左右可选，也可在末尾给预瞄节点。用 `wait` 会继续到先前指定的横移目标，重复发送横移动作会从新位置重新量距离。`me.lateral` 给出实际偏移和可达边界。 |
| 转头、架枪、开火 | `["look", 角度]` 指定整数朝向（0–359）。`["hold", 节点]` 朝节点架枪，站稳对准后可向进入这条枪线的可见敌人开火。`["shoot", 敌人席号]` 指定射击对象，下一拍继续射击需再次提交。 |
| 切刀跑 | 实战阶段用 `["knife"]` 切刀，移速上限为每秒 250 个 CS2 单位。用 `["switch"]` 切回原枪。通常切出和切回各用一拍，需要枪械就绪。首次拔出[刚捡到的主武器](#掉枪捡枪和局后行动)需要 5 拍。持刀时不能射击、换弹或近战攻击。用 `obs["me"].get("knife", False)` 查状态。枪械和弹药保留，回放帧的 `knives` 列出持刀的存活席位，无人持刀时省略。 |
| 换弹、切枪 | `["reload"]` 换弹，`["switch"]` 在主副武器间切换。用 `me.ammo[me.gun]`、`me.reserve[me.gun]` 查弹匣和备弹。 |

**步枪命中率。** 1.5.1 使用科隆 Major 2026 七张地图的录像重新拟合 AK-47 和 M4A4。每张地图选三场训练、一场验证、两场复验。裁判仍根据距离、双方移速、目标露出的面积和开枪前的水平瞄准偏差计算每发子弹的基础命中率，捡来的步枪按实际枪型计算。定位时间和伤害沿用 1.5.0。

**视野。** `board.horizontal_fov_deg` 约为 106.26°，目视接触以本席连续坐标和朝向为准，左右各约 53.13°。听觉范围独立，画外声源仍能听见。刚结束预瞄时，若下一拍只移动或静步到相邻节点，这一拍保持朝向。继续普通移动会自动转向。明确指定的朝向和预瞄点始终优先。

**AWP 直接用普通的 `hold`、`shoot` 和移动指令。** 无需发送开镜指令，也无需为开镜等待一拍。持枪移速照常生效，开镜动画只在导出 DEM 时生成。

**提前架枪。** AWP 以职业录像拟合的命中率为基础。开枪前一整拍（200 毫秒），射手已经持枪就绪、站稳，且持续瞄着敌人此刻所在的方向，才有机会提高命中率。敌人可以在这期间跑进枪线。开枪时四个身体采样点必须全部可见，开枪前约 31 毫秒准星还要落在敌人当时水平轮廓的中间一半。偏差越小，命中率越高。完全对准时按 99% 计算，再扣除稳定度、报点和闪光带来的影响。99% 是理想条件下的设计值，命中部位和伤害仍按原规则计算。跑动、临时转枪、只露一侧肩膀或隔烟听声都没有这项加成。

每拍总转向额度为 60°。实际露出的头、双肩和下身按四处采样，敌方目视接触的 `exposure` 可为 25、50、75、100。`hit_pct` 是观察时的预计命中百分数。看得见目标时，每发命中率用职业 Dust II 录像拟合的模型（[`pro_aim`](../cpp/rules/pro_aim.pyx)，八把枪各一套）：距离、双方移速、目标露出几个部位、开火前约 31 毫秒的准星偏角、是否连射后续发，部分枪还看约 0.2 秒前的偏角和是否提前架点。稳定度、广播分神和闪光恢复照常扣减。仅凭拆包声隔烟开火时使用下文的距离规则。若枪线上有人挡在目标前，`blocked_by` 会给出第一人的席号。一发子弹最多命中手枪 2 人、冲锋枪 2 人、步枪 3 人、AWP 4 人，穿人后伤害衰减。每发命中的伤害按 CS2 规则计算：基础伤害、爆头倍率、护甲比、距离衰减取自游戏文件，T、CT 分开（Glock 30 / USP-S 35，MAC-10 29 / MP9 26，AK-47 36 / M4A4 33，AWP 115）；部位倍率为头 ×4、胸和手臂 ×1、腹 ×1.25、腿 ×0.75；打在有甲部位时掉血为伤害 × 护甲比 × 0.5，腿不受保护，头只有戴头盔才受保护。目视射击按下方规则确定命中部位。友军也占穿人名额，误杀队友扣 300 元。

### 掩体与命中部位

Standard 和 Pro 共用同一套规则。裁判仍用四个采样点判断能否发现敌人，并向选手报告 `exposure`。目视开枪时，裁判另外检查头、胸、腹、左右臂、左右腿七处的地形和烟雾遮挡。

- 只露头时，掩体会挡住瞄向身体的子弹。`hit_pct` 按原目视命中率乘以当前枪械的头部瞄准权重估算。
- 头和部分身体可见时，裁判保留原来的头部瞄准权重，在露出的身体部位之间按枪械权重分配身体命中。头被挡住时，目视射击只能选露出的身体部位。
- 从低处向上射击时，瞄准眼睛的子弹有时会先打中胸口。在这种角度下，如果原有头部瞄点可见，裁判会在离脚底 60、64、68 个游戏单位的高度中选取瞄点。两个新增瞄点位于头部靠近射手的一侧。只有通过地形和烟雾检查的瞄点才会平分原有头部权重。每发只抽取一次，实际爆头率取决于弹道先碰到的部位。新增瞄点不参与发现敌人。
- 目视射击沿一条三维弹道检查敌我选手和掩体。队友在掩体前横穿枪线也可能中弹。`blocked_by` 是根据中心枪线作出的预估。回放用 `shot_points` 记录弹道方向参考点，用 `shot_hitgroups` 记录首个受击部位。穿人时，每名选手的受击部位另存于 `penetrations[].hits[].hitgroup`。
- 仅凭拆包声隔烟射击时，沿用原来的距离规则。旧回放保留原判，同一种子重赛可能产生不同比分。

### 警家经箱子上 A 小

从 Dust II 警家出发，持续发出 `["move", ENTRANCES["short"]]` 就能沿箱子连续跳上 A 小，随后继续前往小道口。只想到达上面的平台时，目标可以用沙二节点 `1587`。静步移动也可以走这条路线。跳跃和落地占用时间，队友挡住落点时需要等候。

从 2.0.3 起，寻路对这种单列通道预留一次完整攀爬的排队时间（这组箱子为 2.65 秒）。这是选路时的固定估计，对所有选手生效，不会让角色额外等待。从五个警家出生位直接去 `SITES["A"]` 默认走 A 坡。要从 A 小回防，先上平台，再前往包点。

### 中门经 Xbox 上 A 小

从中门回防时，持续发出 `["move", ENTRANCES["short"]]`，裁判会从中路斜坡侧踩箱沿、跳上 Xbox，再翻过矮墙进入 A 小。两边都可以用这条路。反向从 A 小回中门时，选手会跳上矮墙，落到箱顶，再跳下中路。落脚处有人挡住时，选手不能直接穿过对方起跳。

要停在箱顶架枪，可以把目标改成 `map_dust2.XBOX`，也可从第 0 拍的 `obs["board"]["entrances"]["xbox"]` 读取同一节点（7113）。要指定经 A 小回 A，先前往 `short`，到达后再前往 `SITES["A"]`。直接指定 A 包点时，寻路仍可能选择警家。

自行寻路时，按 `sampled_edges` 中各方向的 `duration_ms` 计算通行耗时。连续跳跃时，这个时间包含落地停稳的时间。`flight_ms` 标记其中的腾空时间，省略时与总时长相同。`duck` 为真表示该跳需要蹲跳。脚本无需额外发跳跃指令。如果队友挡住了落点，裁判会在碰撞边界停住，落点空出后再继续。两人从不同方向跳向同一个 Xbox 落点时，先起跳的人优先。若在同一物理步起跳，裁判用本局种子决定优先顺序。

### B 窗

从 1.1.1 开始，`map_dust2.B_WINDOW` 和第 0 拍的 `obs["board"]["entrances"]["window"]` 都指向窗台中央的 9984 号节点。从中路一侧可以经外坡 9905 上窗，继续走到包点内侧 5033。反向可以从 2044 经两级箱子上窗，再下到外坡。目的地只有包点时，寻路仍可能选择 B 门。

```python
from map_dust2 import B_WINDOW

def decide(obs, memory):
    if obs["phase"] == "buy":
        return {}
    route = (9905, B_WINDOW, 5033)
    i = memory.get("leg", 0)
    if obs["me"]["node"] == route[i] and i + 1 < len(route):
        i += 1
        memory["leg"] = i
    return {"action": ["move", route[i]]}
```

这段示例从中路侧接近窗口时使用。普通移动会自动完成跳跃。起跳后，裁判每 25 毫秒沿已检测的轨迹推进，直到落地。自行寻路时请读取 `obs["board"]["navigation"]` 指向的文件，或使用 `map_dust2.EDGES` 和 `routing()`。图中的 `sampled_edges` 给出有方向的起终点、动作类型和时长。

## 投掷物

返回 `["smoke", 节点]`、`["flash", 节点]`、`["he", 节点]` 或 `["fire", 节点]`。落点可以是队友报告的位置。下令后 6 拍离手，实际出手时从当前位置复核路径。超出有效范围会取消并保留道具。离手后第 1 拍可开始准备下一颗，第 6 拍起可用枪。若需确认本席什么时候能做下一件事，看 `me.throwing`、`me.next_throw_turn`、`me.ready`。

### 1.1.6 标准投掷

第 0 拍的 `board.utility.lineups` 按战术名列出标准投掷。每拍的 `me.lineups` 列出当前站位对应的名字，双方共用。列表只反映位置，不检查你是否存活、持有道具或已经准备好。旧裁判没有这两个字段。

下面的脚本在买好燃烧弹、抵达可投区域后使用车位火。移动、购买和战术时机由选手决定。

```python
def decide(obs, memory):
    if obs["turn"] == 0:
        memory["throws"] = obs["board"]["utility"].get("lineups", {})
    me = obs["me"]
    name = "A_CAR_FIRE"
    if (obs["phase"] == "live" and me["hp"] and name in me.get("lineups", ())
            and me["fire"] and not me["throwing"] and obs["turn"] >= me["next_throw_turn"]):
        row = memory["throws"][name]
        return {"action": [row["kind"], row["target"]]}
    return {"action": ["wait"]}
```

每行的 `sources` 是可以起手的导航节点列表，可在规划路线时反查。`target` 是推荐落点，也可指定同一行 `targets` 中的其他节点。裁判只认道具类型和节点，不接受路线名作为动作。准备和离手都查当前位置，离手时的路线决定 `travel_ticks`，不含 6 拍准备或烟幕展开。若没有匹配的标准投掷，仍检查下方普通投掷规则。两者都不合法时，起手请求会被忽略，已准备的道具会取消并保留。

| 起手区域 | 可查询的路线名 | 离手到落点 |
| --- | --- | --- |
| A 门内、进攻准备区、大坑和 A 大沿线 | `A_CAR_FIRE` 车位火、`A_CROSS_SMOKE` 过点烟 | 10、25 拍 |
| A 门外 | `A_CAR_SMOKE` 车位烟、`A_LONG_FLASH` 抢大闪 | 30、8 拍 |
| B 洞上层 | `B_BACK_FIRE` 后平台火、`B_SITE_FLASH` 包点闪 | 10、8 拍 |
| B 洞外 | `B_DOORS_SMOKE` B 门烟、`B_WINDOW_SMOKE` B 窗烟 | 均为 42 拍 |
| 中路 Xbox 周围 | `CT_SMOKE` 警家烟、`MID_DOORS_SMOKE` 中门烟、`MID_DOORS_FLASH` 中门闪 | 28、10、8 拍 |

[`utility_lineups`](../cpp/rules/utility_lineups.pyx) 提供同一份 `LINEUPS`、`lineups_from(node)` 和 `find_lineup(kind, source, target)`。区域及飞行时间参考 [CSNADES 沙二指南](https://csnades.gg/guides/dust2)。例如 [A 门车位火](https://csnades.gg/dust2/molotovs/car-from-long-doors) 和 [过点烟](https://csnades.gg/dust2/smokes/a-cross-from-long-doors) 分别取 2 秒和 5 秒。裁判把多种站位合为区域，按 200 毫秒取整。Xbox 的近点中门烟沿用普通烟时间。轨迹为示意，落地后的遮挡、伤害、灭火与普通道具相同。

### 普通投掷

| 道具 | 最大投距（雷达单位） | 离手后生效 | 场上效果 |
| --- | ---: | ---: | --- |
| 烟雾弹 | 900 | 10 拍 | 烟雾实体持续 110 拍。落地后第 3 拍开始遮挡，第 5 拍完全展开，第 100 拍开始收缩，第 105 拍解除遮挡。可用 `["smoke"]` 放脚下烟。A 小公开封路烟点为首拍 `board.utility.smoke_spots.A_SHORT`。 |
| 闪光弹 | 250 | 8 拍 | 可致盲敌我双方。烟雾会遮住飞行中的来闪提示，但不会阻挡爆闪。墙体等实体掩体仍能挡闪。按 CS2 实测：正对时效果长 5.36 − 0.00178 × 距离（游戏单位）秒，视线偏离 ≤53° 全额、≤72° 七成、≤101° 四成、再往外两成。其中前段全白（不能开枪），长度为效果减 3.25 秒，之后命中率线性恢复。例：正对 100 全白 1.9 秒，正对 1,000 全白 0.3 秒，1,400 外或偏离 72° 以上只剩恢复段。`me.cues` 可读到本席看见的来闪。 |
| 手雷 | 200 | 8 拍 | 起爆时一次扣血，作用半径 350 游戏单位（约 79.5 雷达单位），需视线无遮挡。按 CS2 专服实测：离爆点（量到身体中心）16 掉 96，120 掉 57，200 掉 19，300 掉 3。有护甲时四成伤害扣在甲上。 |
| 燃烧弹 | 200 | 6 拍 | 进入火区持续掉血。T 火持续 35 拍，CT 火持续 28 拍。已生效的烟可灭火，向有效烟区投入的火也会熄灭。 |

烟按三维直线距离检查射程。其他道具还会受可用投掷路径约束。烟口出现可见的枪管提示时，`me.smoke_cues` 给出出口节点，可用 `["watch_exit", 节点]` 架这个出口。是否开火仍由实际露身和枪线决定。

**如何看烟边。** 裁判从眼位分别检查头、两肩和腹部。已采样的烟雾按落点和烟龄查三维密度，累加视线穿过的烟量。未采样落点沿用椭球，中心高出落点 8 个雷达单位，最大水平半径 34，垂直半径 21。首拍 `board.utility.smoke_profile` 和可见烟区的 `eye_radius` 仍可用来估计范围，烟在墙边的真实形状会有差异。相同落点补烟时保留展开更充分的一颗，灭火按落地时间单独结算。详见[烟雾体积与录像校准](smoke-volumes.md)。

在 `me.zones` 的可见烟区里，`eye_radius` 是与落点等高时的眼位半径，`until` 是实体到期拍。回放每帧的 `smoke_eye_radii` 与 `smoke` 按顺序对应。高低差和墙边形状会影响画面，这个近似无法逐像素复现客户端体积烟。

### 接触火区和受伤反馈

首拍的 `board.fire_contact` 和 `board.damage_taken` 表示裁判支持这两项反馈。每名选手只收到本人的信息。

- `me.in_fire` 表示选手存活且当前站在火里。判定沿用结算火伤时的位置、火区半径和掩体检查。朝向、烟遮视线或致盲不影响接触感知。
- `me.zones` 中的 `fire` 仍使用 `kind`、`node`、`until`。选手踩到火后就知道该火区的中心和到期拍，离开后仍能查到，直到这团火熄灭或选手阵亡。多团火重叠时可以感知所有接触到的火区，火伤仍只结算一次。同一位置重新起火需要重新看见或接触。未接触的火和飞行中的燃烧弹仍受视野限制。
- `me.damage_taken` 记录上一拍实际扣除的生命值，按枪击 `bullet`、手雷 `he`、火焰 `fire`、爆炸物 `c4` 分类汇总。无伤害时为空字典。致命伤只计剩余血量，下一拍清空。反馈不包含伤害来源的选手编号、方位或武器型号。

脚本可以用 `me.get("in_fire", False)` 判断当前是否需要离开，用 `me.get("damage_taken", {}).get("fire", 0)` 读取火伤。选择撤离、封烟或继续对枪由脚本决定。

## 掉枪、捡枪和局后行动

阵亡者在自己的实际位置掉出一把枪。有主武器就掉主武器，否则掉副武器。掉枪保留弹匣和备弹，独立于雷包和拆弹器。存活选手能在 `obs["ground_weapons"]` 里看到可见和够得着的物品。全白或阵亡时列表为空。远处的枪受朝向、墙体和烟雾遮挡。

- 每件物品有当局唯一的 `id`、枪种 `gun`、具体型号 `name`、型号所属的 `gun_side`、`ammo`、`reserve`、导航节点 `node`、三维坐标 `pos` 和 `in_reach`。捡取要求距离在 `board.pickup.reach` 内且中间没有墙。不能从楼下隔着楼板捡枪。
- 主武器槽空着时，走近会自动捡起主武器。有枪时用 `["pickup", id]` 主动换同一槽的枪，旧枪落地获得新编号。换副武器也用该指令。换枪时要等手里的动作结束。同拍争抢时，主动操作优先，再比距离，平局按拍号和种子轮换。
- **拔枪需要 1 秒。** 普通拾取和主动换枪从拿到手起等 `board.pickup.draw_ticks` 拍，当前为 5 拍。期间仍可移动，射击、架枪触发和切枪均不能提前出弹。持刀跑过或正用副武器开火、换弹、操作 C4 时，自动拾取先把主武器收好，`me.undrawn_primary` 为真。等实际切出主武器再开始计时。用 `obs["turn"] >= me["ready"]` 检查当前武器的就绪时间，另需确认没有持刀、枪里有子弹。
- 选手阵营由 `me.side` 给出。查主武器型号用 `me.get("primary_side", me["side"])`，副武器同理用 `secondary_side`。例如 CT 捡到 AK 后，主武器仍是 `rifle`，但 `primary_side` 是 0，弹药、伤害、射速、移速和瞄准都按 AK 计算。

以下片段只演示如何读字段和发出换枪动作。

```python
me = obs["me"]
if me["hp"] and obs["turn"] >= me["ready"]:
    for item in obs.get("ground_weapons", []):
        if item["in_reach"] and item["name"] == "AK-47" and item["ammo"]:
            if me["primary"] != "rifle" or me.get("primary_side", me["side"]) != 0:
                return {"action": ["pickup", item["id"]]}
```

判胜前 `post_round` 为 `None`。判胜后 `phase` 继续为 `live`，`post_round` 给出获胜阵营 `winner`、判胜原因 `reason`、判胜拍 `won_at` 和剩余拍数 `ticks_left`。裁判继续接收 25 拍指令，即 `board.timing.post_round_ticks`。期间选手可以移动、射击、捡枪和广播，不能再安拆。双方随后即使全部阵亡也不会改判。

最后一拍过后 `game.done` 才变为真。此时结算胜负奖金、拆包奖励、连败计数和下一局库存。击杀奖励仍随击杀入账。超时判负时存活的 T 即便随后被击杀也拿不到败方补助。活到结算才能带枪，下一局弹药按实际型号补满，买枪期间交给队友也保留型号。换边和新半场重置库存。

全局回放的 `ground_weapons` 包含地上全部枪械。`weapon_events` 记录本拍的 `drop`、`swap` 和 `pickup`。`gun_sides` 按席位给出当前枪械的型号阵营，旧回放缺省时仍按席位所属阵营解读。查看获胜时刻用 `post_round.won_at`，查看下一局的保枪情况用最后一帧与 `result.accounts`。

## 安拆、拾包与经济

**同时只能有一位 CT 拆包。** 连续操作的人优先。无人占用时，多人同拍开始由席号小者取得进度，是否有钳子不影响顺序。松手、离开范围或阵亡都会中断。队友可在同拍开始自己的进度，从零计时。脚本用 `me.progress` 查看本人进度。

- **安拆。** T 用 `me.has_c4` 确认谁带包，用 `me.use_site` 判断脚下是否可操作。连续提交 `["use"]` 达到所需拍数才算成功。CT 拆除已安放的包也用相同动作，`me.defuse_kit` 表示是否有钳子。
- **听声守包。** CT 开始拆包时，800 个 CS 单位内的 T 会记住起拆节点 4 秒（20 拍）。`source="defuse_sound"`、`exposure=0` 表示只有声音。记录保留到 `until`，持续拆包不会刷新，松手走开也不会更新位置。再次起拆会产生新声源。朝向、闪光、地形和武器就绪状态允许时，可每拍继续提交 `["shoot", 席号]`。裁判不会自动开枪。
- **隔烟扫射。** 烟雾挡住枪线、仅能听见拆包声时，裁判朝记住的位置射击。射线先检查墙体和实际人物碰撞箱。枪线上无人时消耗子弹并打空。枪线上有人时，单发命中率为 `max(5, 25 - d / 40)%`，其中 `d` 是开火时射手到记忆位置的三维距离，单位为 CS 游戏单位。200、400、600、800 单位分别为 20%、15%、10%、5%。所有枪同一条曲线，无额外命中判定。射速、弹量、命中部位、伤害和穿人衰减仍按枪械计算。能看见对手时按目视规则射击，没有声源或目视接触时无法凭席号开枪。
- **读数。** 声源的 `hit_pct` 按对手仍在起拆点估算，不能用来判断对手是否还在拆。`board.hearing` 提供 `defuse_sound_ticks`、`smoke_hit_cap_pct`（25）、`smoke_hit_floor_pct`（5）和 `smoke_hit_range_cs`（800）。这条曲线是比赛设定。
- **掉包。** 持包者阵亡或主动 `["drop_c4"]` 会把包留在地面。存活 T 进入拾取范围且与包之间视线通畅时自动拾取。掉包期间，全体 T 每拍都可读到准确节点。
- **购买。** `["buy","rifle","armor","flash","flash"]` 按列出的次序尝试成交。武器代码为 `pistol`、`deagle`、`smg`、`rifle`、`awp`，默认手枪自带。T、CT 的枪和火按 CS2 分开定价：`rifle` 为 AK-47 2,700 / M4A4 2,900，`smg` 为 MAC-10 1,050 / MP9 1,250，`awp` 4,750，`deagle` 两边均为 700，`fire` 为燃烧瓶 400 / 燃烧弹 500。弹匣与备弹：步枪 30 / 90（T）、30 / 120（CT），冲锋枪 30 / 90、30 / 60，手枪 Glock 20 / 60、USP-S 12 / 24，沙鹰 7 / 21，AWP 5 / 10。准确数值见首拍 `board` 与回放头的 `side_prices`、`magazines`、`reserve_ammo`；`loadout.PRICES` 为兼容旧脚本保留，取两边较贵的价，`WEAPONS[枪].magazine` 取 T 方弹匣数。`armor` 是 650 元的单甲；`helmet` 是甲加头盔，空身 1,000，已有满甲补 350，已有头盔但甲不满补 650。`me.helmet` 表示是否戴头盔。资金上限 16,000。`me.cash` 是当前余额，`loss_streak` 是己方的连败计数，与 CS2 一致：每个半场从 1 开始，输一局加 1，赢一局先封顶 5 再减 2（最低 0）。本局输掉可得的失败奖金为 min(3,400, 1,400 + 500 × `loss_streak`)。购买回执在购买结算帧的 `buy_receipts` 中。
- **沙鹰。** `["buy","deagle"]` 把默认手枪换成 Desert Eagle。`["buy","rifle","deagle"]` 可以同时购买两把枪，先拿步枪，再用 `["switch"]` 切换。`me.secondary` 为 `pistol` 或 `deagle`，武器分槽见 `board.shop.slots`。已有沙鹰时再买或接收会返回 `secondary_filled`，不扣款。存活者下局保留沙鹰，弹药补满。阵亡、换边和新半场都恢复默认手枪。
- **沙鹰射击。** 最快相隔 225 毫秒开火。裁判用职业 Dust II 录像单独拟合了命中、命中后的部位分布和精度恢复。连续开火会积累误差，停火后按实际毫秒恢复。转火需要重新定位，上一枪留下的误差继续计算。有效训练样本为 164 发，其中命中 56 发。极端距离和连续射击样本较少。
- **队内交接。** 购买期间，`teammates` 还给出队友的余额、主副武器和各道具数量。`["buy_for", 队友id, "rifle"]` 由本席付钱直接给队友装备。`["give", 队友id, "flash"]` 从本席库存转交一件，枪械连同现有弹匣和备弹一起交接。两种指令都支持 `deagle/smg/rifle/awp/flash/smoke/he/fire`。接主武器需要空出主武器槽。接沙鹰需要持有默认手枪，不影响主枪。转交沙鹰后，交出者换回本方默认手枪。道具按接收者的持有上限计算。队友用当局绝对席号，CT 用 5–9。
- **回合奖金（CS2 竞技规则）。** 全灭或时间耗尽取胜 3,250，炸包或拆包取胜 3,500。下包的人在下包时另得 300，拆包的人另得 300。下包后被拆，T 每人另得 600。时间耗尽时仍存活的 T 拿不到失败奖金。
- 每拍每席一个动作，可同时广播。先结算自购，再结算交接。同拍争同一空位时，起始席按种子和拍号轮换。每次失败双方均保留原有钱物。购买期间已经买到或收到的主枪会锁住该槽，交给队友后可再买。上一拍与本席有关的交易结果见 `obs.shop_trades`，全场回放对应字段同名。进入 `live` 后停止购买和交接。
- **队内广播。** 预制文本有 `ATTACK A`、`ATTACK B`、`DEFEND A`、`DEFEND B`、`FLASH <id>`、`SMOKE <id>`、`READY`、`DONE`、`CANCEL`。自定义文本也按原文发送，含义由全队约定。每席的发送冷却为 5 拍，冷却中的发言被忽略，该拍动作照常执行。同拍收发多条消息，命中率惩罚只乘一次。

# CS2Sim 2.4.3 · 脚本接口与回放速查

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
| `gunshots` | 本席在上一拍听到的敌方枪声。每名实际开火的敌人每拍最多一条，含枪名 `weapon`、大致方向 `yaw` 和距离档 `range`。[听声规则](#枪声与脚步) |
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

### 枪声与脚步

例子来自 Inferno 大坑往阳台开火的场景。阳台选手即便背对大坑、第一枪没中，也能收到类似下面的记录。

```json
{"gunshots": [{"weapon": "M4A4", "yaw": 45, "range": "near"}]}
```

- `yaw` 和 `me.yaw` 一样使用雷达绝对方向。裁判用现有的 16 个水平方向表示方位，取最近的方向再将角度取整。正上方或正下方没有水平方位时为 `null`。脚本可以选择 `["look", yaw]`，正常的转头、视野和动作限制仍然生效。
- 以枪响瞬间双方的三维位置判断，按实际枪型区分声音，捡来的枪也一样。每拍保留同一名枪手第一次能听见的枪声，下一拍更新。持续扫射时每拍都能听见。同方向的两名枪手可以产生两条相同的记录。开火后再移动、换枪或阵亡不会改变已发出的声音。
- 只报告敌方枪声。队友听到的声音不会自动共享。枪声不提供席号、坐标、命中率、中弹对象或命中结果，也不会生成 `contacts`、授权盲射或自动转头。画外、隔墙或隔烟都能听到范围内的枪声。旧脚本可直接忽略该字段，兼容旧裁判时用 `obs.get("gunshots", [])`。

**距离取值依据。** 本地 CS2 客户端 2000955 的 `scripts/weapons.vdata` 指向 `soundevents/game_sounds_weapons.vsndevts` 内的开火事件。下表以游戏单位表示。脚步使用 `game_sounds_footsteps.vsndevts` 里普通水泥地的曲线。

| 声音 | 配置依据 | 裁判处理 |
| --- | --- | --- |
| 普通脚步 | CT、T 的 Concrete.StepLeft 曲线在 1100 归零 | 小于 1100，静步不产生脚步 |
| 拆包起手 | c4.disarmstart 曲线在 2000 归零 | 小于 2000，起拆位置仍只记录 4 秒 |
| USP-S | SilencedShot 的曲线在 1400 归零，无远声层 | 小于 1400 |
| 其余七种枪 | SingleDistant 从 800 开始，末点音量仍大于零。主事件的 broadcast_distance_override 为 9000 | 广播上限 9000，在目前两张图上全图可听 |

距离档是脚本接口的简化。`near` 到 800 为止，`mid` 从 800 以外延续到主声曲线末点之前，`far` 从末点起算。AWP 的主声曲线末点为 2800，其他非消音枪为 2500。USP-S 在 1400 已经无声，没有 `far` 档。9000 是广播上限，游戏没有给出在该距离能精确定位的保证。裁判没有模拟客户端的遮挡衰减、混响和多声源掩蔽。

首拍的 `board.hearing` 给出 `sound_build`、`gunshot_sectors`、`gunshot_near`、按枪名索引的 `gunshot_main_end` 和 `gunshot_radius`，以及独立的 `defuse_radius`。脚步半径仍在 `board.movement.step_radius`。这些距离均用雷达单位。旧的 `smoke_hit_range_cs` 只服务于兼容命中率提示。

### 阵亡后如何报点

当首拍的 `board.radio_after_death` 为真，阵亡后每拍继续调用 `decide`，直到这一局结束。阵亡选手可以收听、报点或指挥，仍能查看存活队友的位置和公开的下包信息。裁判只处理她的 `say`，忽略角色动作。每次发言后冷却 5 拍，阵亡也不会重置冷却。收发消息不会直接扣减命中率。队内通信不发给对手，发送人也收不到自己的回声。

阵亡后 `contacts`、`footsteps`、`gunshots`、`defuse_sounds`、`me.cues`、`me.smoke_cues`、`me.zones` 都为空。要补报敌人位置，脚本需要在生前把所见记进 `memory`。下面这个例子只报一次阵亡地点。即使没看清谁开的枪，选手也知道自己倒在哪个节点。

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
- 查询 `hit_pct` 不会改变上述状态。观察时的估计值不能保证本拍内完成动作。比分和连杀数不参与这些计算。AWP 使用独立的定位和散布参数。

## 地图、移动与枪线

公共模块 `map_dust2.py` 提供节点编号。`SITES["A"]`、`SITES["B"]` 指向包点，`ENTRANCES["long"]`、`ENTRANCES["short"]`、`ENTRANCES["tunnels"]` 对应 A 大、A 小、B 洞入口，`MID_DOORS` 是中门。`XY`、`XYZ` 可按节点查询坐标。下表示例中的“节点”“距离”“席号”在脚本里应换成数值。

| 想做什么 | `action` 与结算 |
| --- | --- |
| 移动、静步 | `["move", 节点]`、`["walk", 节点]`。地面运动按 25 毫秒计算加速、减速和碰撞。用 `me.speed_ups` 查速度，`me.move_blocked` 查上一拍是否被人挡住。静步速度上限为所持武器跑速的 52%。 |
| 移动同时看另一处 | `["strafe", 目的节点, 预瞄节点]`，静步用 `["walk", 目的节点, 预瞄节点]`。移动时朝预瞄点转向。 |
| 探出半个身位 | `["move","right",12.5]` 向右横移 12.5 个 CS2 单位。左右可选，也可在末尾给预瞄节点。用 `wait` 会继续到先前指定的横移目标，重复发送横移动作会从新位置重新量距离。`me.lateral` 给出实际偏移和可达边界。 |
| 转头、架枪、开火 | `["look", 角度]` 指定整数朝向（0–359）。`["hold", 节点]` 朝节点架枪，站稳对准后可向进入这条枪线的可见敌人开火。`["shoot", 敌人席号]` 指定射击对象，下一拍继续射击需再次提交。 |
| 切刀跑 | 实战阶段用 `["knife"]` 切刀，移速上限为每秒 250 个 CS2 单位。用 `["switch"]` 切回原枪。枪械就绪时可切刀。切回原枪和拔出[刚捡到的主武器](#掉枪捡枪和局后行动)均按实际枪型计时。持刀时不能射击、换弹或近战攻击。用 `obs["me"].get("knife", False)` 查状态。枪械和弹药保留，回放帧的 `knives` 列出持刀的存活席位，无人持刀时省略。 |
| 换弹、切枪 | `["reload"]` 换弹，`["switch"]` 在主副武器间切换。用 `me.ammo[me.gun]`、`me.reserve[me.gun]` 查弹匣和备弹。换弹丢弃旧弹匣内的余弹，消耗一匣备弹。备弹字段仍按发数记录。 |

**步枪瞄准。** AK-47 和 M4A4 按实际持有的枪型计算。模型假设射手能压住可预测的后座，连续开火时会修正上一发瞄准误差。2.5.1 起，普通目视射击按职业录像的中位绝对偏差校准二维高斯误差，步枪在同一目标上连续跟枪时平滑限制极端上抬。裁判不会按距离替脚本改成点射。选手可以自行决定何时停火。

**视野。** `board.horizontal_fov_deg` 约为 106.26°，目视接触以本席连续坐标和朝向为准，左右各约 53.13°。听觉范围独立，画外声源仍能听见。刚结束预瞄时，若下一拍只移动或静步到相邻节点，这一拍保持朝向。继续普通移动会自动转向。明确指定的朝向和预瞄点始终优先。

**AWP 直接用普通的 `hold`、`shoot` 和移动指令。** 无需发送开镜指令，也无需为开镜等待一拍。持枪移速照常生效，开镜动画只在导出 DEM 时生成。

**提前架枪。** AWP 以躯干为瞄准参考。架枪和移动出枪仍走不同的定位时间。瞄准时间、初始角度误差、目标相对移动、射手移动和武器散布都会影响最终射线。

每拍总转向额度为 60°。`exposure` 用头、双肩和下身四个采样点表示可见性，取 25、50、75 或 100。`hit_pct` 是当前观察时的预计命中百分数。普通目视射击用 64 组固定积分点（AWP 从 2.5.1 起使用 256 组）估计瞄准误差与武器散布，用目标姿态和地图碰撞网格检验是否打中。尚未锁定目标时，估计会读取连续可见历史。查询不会锁定目标、消耗开火随机数或预知下一发。其他人物是否挡枪另按中心枪线估计，实际开枪时按弹道检查。若枪线上有人挡在目标前，`blocked_by` 会给出第一人的席号。一发子弹最多命中手枪 2 人、冲锋枪 2 人、步枪 3 人、AWP 4 人，穿人后伤害衰减。每发命中的伤害按 CS2 规则计算：基础伤害、爆头倍率、护甲比、距离衰减取自游戏文件，T、CT 分开（Glock 30 / USP-S 35，MAC-10 29 / MP9 26，AK-47 36 / M4A4 33，AWP 115）；头部倍率取决于武器，胸、颈和手臂 ×1、腹 ×1.25、腿 ×0.75；打在有甲部位时掉血为伤害 × 护甲比 × 0.5，腿不受保护，头只有戴头盔才受保护。目视射击按下方规则确定命中部位。友军也占穿人名额，误杀队友扣 300 元。

### 掩体与命中部位

Standard 和 Pro 共用同一套规则。2.5.0 起，普通目视开火由[方向模型](../cpp/rules/aim_ray.pyx)生成一次瞄准误差和一次武器散布。裁判沿最终方向检查人体和地形，按交点确定受击部位。只有一个采样点可见时，子弹仍能打到露出掩体的其他部位。不会再把职业命中率乘以可见部位的权重。

- 子弹实际造成伤害后，存活选手的地面移动会短暂减速，随后逐渐恢复。减速幅度取决于开枪的武器和中弹时手里的装备，连续中弹还会加重减速。静步、横移也受影响。切换装备不会清除减速，已经起跳的轨迹保持不变。脚本仍通过 `me.speed_ups` 查看实际速度。首拍 `board.movement.bullet_tagging` 表示支持此规则。[专服测量和拟合方法](hit-response.md)
- 每种持枪姿态有 19 个胶囊体。颈部单独命中记录为组 8，按胸部计算伤害和护甲。射线先穿颈再穿头且头部可达时，按头部结算。只有组 1 的击杀计为爆头。
- 普通目视模型的训练集不含闪光恢复阶段。闪光残影和额外稳定度惩罚下的开枪单独计算，仍使用[受干扰目视射击的掩体修正](high-cover.md)。只听到拆包声时沿用听声扫射规则。
- 目视射击沿一条三维弹道检查敌我选手和掩体。队友在掩体前横穿枪线也可能中弹。`blocked_by` 是根据中心枪线作出的预估。回放用 `shot_points` 记录弹道方向参考点，用 `shot_hitgroups` 记录首个受击部位。穿人时，每名选手的受击部位另存于 `penetrations[].hits[].hitgroup`。
- 旧回放保留原判，同一种子重赛可能产生不同比分。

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

返回 `["smoke", 节点]`、`["flash", 节点]`、`["he", 节点]` 或 `["fire", 节点]`。落点可以是队友报告的位置。下令后 6 拍离手，实际出手时从当前位置复核路径。超出有效范围会取消并保留道具。准备投掷时持道具速度上限为 245 单位/秒。离手后第 1 拍可准备下一颗。直接切回枪时，从离手起计算该枪的部署时长。`board.utility.gun_after_release_ticks` 为按最长部署时长向上取整的兼容值。若需确认本席什么时候能做下一件事，看 `me.throwing`、`me.next_throw_turn`、`me.ready`。

<a id="116-标准投掷"></a>

### 标准投掷

第 0 拍的 `board.utility.lineups` 按名字列出推荐路线。每拍的 `me.lineups` 列出当前站位对应的推荐名字，双方共用。列表只反映位置，不检查你是否存活、持有道具或已经准备好。旧裁判没有这两个字段。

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

每局第 0 拍给出沙二 512 条或 Inferno 457 条推荐路线。按类型和位置检索，避免整表写入跨局记忆。先从首拍表里选路线，按 `sources` 找附近的起手点。到位后等名字出现在 `me.lineups`，再发 `[kind, target]`。为了稳定复现，建议站住等到离手。

如果这个站位还有其他投法，`me.get("lineup_variants", {})` 会按备选名列出 `[kind, target, travel_ticks]`。发送动作时只取前两项。备选名不在首拍推荐表内。备赛时也可用 `utility_lineups.lineup_options(name)` 查找[同一战术的不同投法](utility.md#同一战术的不同投法)。2.4.4 的旧路线在 2.4.5 中保留原名与参数。

备赛时可以先查需要的目标。下面只打印 Inferno 棺材烟的推荐投法和对应站位。名称是近似报点，试投时还要核对实际封住的枪线。

```python
from utility_lineups import RECOMMENDED

for name, row in RECOMMENDED.items():
    if row.kind == "smoke" and "棺材" in row.label.split("→")[-1]:
        print(name, row.label, sorted(row.sources), row.target, row.travel_ticks)
```

每条路线只允许一个目标，兼容字段 `targets` 为 `[target]`。动作仍接收节点，不能把路线名作为目标。起手和 6 拍后的离手分别检查当前脚下位置、楼层、出手通道与目标。离手实际匹配的路线决定 `travel_ticks`，不含准备或烟幕展开。离开起手点后，如果新位置也能直接投到同一目标，会按新路径重新计时。两种方式都不合法时，裁判忽略起手请求，已在准备的道具会取消并保留。

| 名称 | 位置 | 代表起点 | 目标 | 离手至生效（拍） |
|---|---|---:|---:|---:|
| `FIRE_3440_1182` | 猫道 → A 小箱顶火 | 7026 | 1182 | 10 |
| `A_CAR_FIRE` | A 大 → 车位火 | 7321 | 9691 | 7 |
| `A_CROSS_SMOKE` | A 大 → 过点烟 | 2954 | 9031 | 28 |
| `A_CAR_SMOKE` | A 平台 → 车位烟 | 9663 | 9791 | 21 |
| `A_LONG_FLASH` | A 门外 → 抢大闪 | 5907 | 6474 | 8 |
| `B_BACK_FIRE` | B 洞 → 后平台火 | 8839 | 2205 | 9 |
| `B_SITE_FLASH` | B 洞 → 包点闪 | 8971 | 5436 | 8 |
| `B_DOORS_SMOKE` | B 洞 → B 门烟 | 1218 | 1697 | 29 |
| `B_WINDOW_SMOKE` | B 洞 → B 窗烟 | 8465 | 9985 | 46 |
| `CT_SMOKE` | Xbox → 警家烟 | 3032 | 1236 | 26 |
| `MID_DOORS_SMOKE` | Xbox → 中门烟 | 6948 | 7816 | 6 |
| `MID_DOORS_FLASH` | Xbox → 中门闪 | 3032 | 889 | 8 |
| `XBOX_SMOKE` | 匪家 → Xbox 烟 | 6738 | 7113 | 26 |
| `B_ENTRY_HE` | B 洞 → 洞口雷 | 1145 | 9681 | 8 |

[`utility_lineups`](../cpp/rules/utility_lineups.pyx) 提供 `LINEUPS`、`lineups_from(node)` 和 `find_lineup(kind, source, target)`。规划时可查这些函数，移动中以 `me.lineups` 为准。轨迹采自职业比赛录像，飞行时间按 200 毫秒取整。闪光和手雷使用实测空爆位置，目标节点只用来指定路线。烟火允许使用经验证的箱顶落点。不可步行的落点只对匹配的预制投掷开放。普通直投仍需满足原先的落点规则。详见[投掷数据与限制](utility.md)。

### 普通投掷

| 道具 | 最大投距（雷达单位） | 离手后生效 | 场上效果 |
| --- | ---: | ---: | --- |
| 烟雾弹 | 125 | 10 拍 | 烟雾实体持续 110 拍。落地后第 3 拍开始遮挡，第 5 拍完全展开，第 100 拍开始收缩，第 105 拍解除遮挡。可用 `["smoke"]` 放脚下烟。A 小公开封路烟点为首拍 `board.utility.smoke_spots.A_SHORT`。 |
| 闪光弹 | 125 | 8 拍 | 可致盲敌我双方。烟雾会遮住飞行中的来闪提示，但不会阻挡爆闪。墙体等实体掩体仍能挡闪。按 CS2 实测：正对时效果长 5.36 − 0.00178 × 距离（游戏单位）秒，视线偏离 ≤53° 全额、≤72° 七成、≤101° 四成、再往外两成。其中前段全白（不能开枪），长度为效果减 3.25 秒，之后命中率线性恢复。例：正对 100 全白 1.9 秒，正对 1,000 全白 0.3 秒，1,400 外或偏离 72° 以上只剩恢复段。`me.cues` 可读到本席看见的来闪。 |
| 手雷 | 125 | 8 拍 | 起爆时一次扣血，作用半径 350 游戏单位（约 79.5 雷达单位），需视线无遮挡。按 CS2 专服实测：离爆点（量到身体中心）16 掉 96，120 掉 57，200 掉 19，300 掉 3。有护甲时四成伤害扣在甲上。 |
| 燃烧弹 | 125 | 6 拍 | T 火持续 35 拍，CT 火持续 28 拍。起火约 0.4 秒后开始扣血，约 2 秒达到每拍 8 点。按起火时间计，晚进火区或重新进入不会重新起算。火伤不扣甲，不减速。已生效的烟可灭火，向有效烟区投入的火也会熄灭。 |

普通投掷只支持近距离直投。四种道具的直投上限均为 125 雷达单位（550 游戏单位）。还要检查三维视线、出手到目标的通道和整条抛物线，近处有墙或低矮屋顶也可能失败。越墙、绕角、反弹和远投请选预制路线。`["smoke", 节点, "exact"]` 只关闭落地替换，仍需通过以上检查。`["smoke"]` 在离手时取脚下节点。

烟口出现可见的枪管提示时，`me.smoke_cues` 给出出口节点，可用 `["watch_exit", 节点]` 架这个出口。是否开火仍由实际露身和枪线决定。

**如何看烟边。** 裁判从眼位分别检查头、两肩和腹部。已采样的烟雾按落点和烟龄查三维密度，累加视线穿过的烟量。未采样落点沿用椭球，中心高出落点 8 个雷达单位，最大水平半径 34，垂直半径 21。首拍 `board.utility.smoke_profile` 和可见烟区的 `eye_radius` 仍可用来估计范围，烟在墙边的真实形状会有差异。相同落点补烟时保留展开更充分的一颗，灭火按落地时间单独结算。详见[烟雾体积与录像校准](smoke-volumes.md)。

在 `me.zones` 的可见烟区里，`eye_radius` 是与落点等高时的眼位半径，`until` 是实体到期拍。回放每帧的 `smoke_eye_radii` 与 `smoke` 按顺序对应。高低差和墙边形状会影响画面，这个近似无法逐像素复现客户端体积烟。

### 接触火区和受伤反馈

首拍的 `board.fire_contact` 和 `board.damage_taken` 表示裁判支持这两项反馈。每名选手只收到本人的信息。

- `me.in_fire` 表示选手存活且当前站在火里。判定与结算火伤使用同一套位置和掩体检查。预制火检查当前已蔓延到的[三维火点](fire-cells.md)，普通直投仍检查起火节点周围的范围。朝向、烟遮视线或致盲不影响接触感知。
- `me.zones` 中的 `fire` 仍使用 `kind`、`node`、`until`。选手踩到火后就知道该火区的中心和到期拍，离开后仍能查到，直到这团火熄灭或选手阵亡。多团火重叠时可以感知所有接触到的火区，火伤仍只结算一次。同一位置重新起火需要重新看见或接触。未接触的火和飞行中的燃烧弹仍受视野限制。
- 预制火额外提供 `cells`，每个元素是本人这一拍能看见的燃烧点 `[x, y, z]`，坐标与地图 `XYZ` 同单位。只看到边缘且还没接触这团火时，`node_is_estimate` 为 `true`，`node` 取可见火点附近的导航点。这个估计位置可能随视角改变。
- `cells: []` 表示当前看不到任何火点，脚下仍可能有火。请用 `me.in_fire` 判断是否已接触。普通直投和旧版裁判没有 `cells` 字段，兼容写法为 `zone.get("cells", [])`。预制火的伤害还会检查高度和实体遮挡，不能只看平面距离。
- `me.damage_taken` 记录上一拍实际扣除的生命值，按枪击 `bullet`、手雷 `he`、火焰 `fire`、爆炸物 `c4` 分类汇总。无伤害时为空字典。致命伤只计剩余血量，下一拍清空。反馈不包含伤害来源的选手编号、方位或武器型号。

脚本可以用 `me.get("in_fire", False)` 判断当前是否需要离开，用 `me.get("damage_taken", {}).get("fire", 0)` 读取火伤。选择撤离、封烟或继续对枪由脚本决定。

## 掉枪、捡枪和局后行动

阵亡者在自己的实际位置掉出一把枪。有主武器就掉主武器，否则掉副武器。掉枪保留弹匣和备弹，独立于雷包和拆弹器。存活选手能在 `obs["ground_weapons"]` 里看到可见和够得着的物品。全白或阵亡时列表为空。远处的枪受朝向、墙体和烟雾遮挡。

- 每件物品有当局唯一的 `id`、枪种 `gun`、具体型号 `name`、型号所属的 `gun_side`、`ammo`、`reserve`、导航节点 `node`、三维坐标 `pos` 和 `in_reach`。捡取要求距离在 `board.pickup.reach` 内且中间没有墙。不能从楼下隔着楼板捡枪。
- 主武器槽空着时，走近会自动捡起主武器。有枪时用 `["pickup", id]` 主动换同一槽的枪，旧枪落地获得新编号。换副武器也用该指令。换枪时要等手里的动作结束。同拍争抢时，主动操作优先，再比距离，平局按拍号和种子轮换。
- **拔枪和换弹按枪型计时。** 首拍的 `board.weapon_timing.deploy_ms` 和 `reload_ms` 按枪械英文名给出禁射毫秒数，见[武器时序表](calibration-2.4.md)。捡起后立即装备的枪从拾取完成时开始计时。`board.pickup.draw_ticks` 是兼容用的最短拔枪拍数。`me.ready` 表示最早能开枪的决策拍，实际开火仍须等到拍内禁射期结束。期间仍可移动，射击、架枪触发和切枪均不能提前出弹。持刀跑过或正用副武器开火、换弹、操作 C4 时，自动拾取先把主武器收好，`me.undrawn_primary` 为真。等实际切出主武器再开始计时。用 `obs["turn"] >= me["ready"]` 检查当前武器的就绪时间，另需确认没有持刀、枪里有子弹。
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
- **听声守包。** CT 开始拆包时，距离起拆者小于 2000 个 CS 单位的 T 会记住起拆节点 4 秒（20 拍）。`source="defuse_sound"`、`exposure=0` 表示只有声音。记录保留到 `until`，持续拆包不会刷新，松手走开也不会更新位置。再次起拆会产生新声源。朝向、闪光、地形和武器就绪状态允许时，可每拍继续提交 `["shoot", 席号]`。裁判不会自动开枪。
- **隔烟扫射。** 只有拆包声时，每名射手会在首次开枪时对声源估位一次。连射时，准星在估位附近移动，每颗子弹再叠加后坐和散布。裁判沿实际弹道检查墙体和人物碰撞箱，队友也可能中弹。假拆者离开后，估位仍留在原处。能看见敌人时恢复目视射击。[模型与样本限制](sound-spray.md)
- **读数。** 当 `board.hearing.smoke_spread` 为 `sound_spray_v2` 时，声源的 `hit_pct` 仅兼容旧脚本。旧距离提示为 `max(5, 25 - d / 40)%`，`d` 是射手到记忆位置的距离，单位为 CS 游戏单位。裁判按弹道判定实际命中，脚本无法根据读数判断对方是否仍在拆包。
- **掉包。** 持包者阵亡或主动 `["drop_c4"]` 会把包留在地面。存活 T 进入拾取范围且与包之间视线通畅时自动拾取。掉包期间，全体 T 每拍都可读到准确节点。
- **购买。** `["buy","rifle","armor","flash","flash"]` 按列出的次序尝试成交。武器代码为 `pistol`、`deagle`、`smg`、`rifle`、`awp`，默认手枪自带。T、CT 的枪和火按 CS2 分开定价：`rifle` 为 AK-47 2,700 / M4A4 2,900，`smg` 为 MAC-10 1,050 / MP9 1,250，`awp` 4,750，`deagle` 两边均为 700，`fire` 为燃烧瓶 400 / 燃烧弹 500。弹匣与备弹：步枪 30 / 90（T）、30 / 120（CT），冲锋枪 30 / 90、30 / 60，手枪 Glock 20 / 60、USP-S 12 / 24，沙鹰 7 / 21，AWP 5 / 10。准确数值见首拍 `board` 与回放头的 `side_prices`、`magazines`、`reserve_ammo`；`loadout.PRICES` 为兼容旧脚本保留，取两边较贵的价，`WEAPONS[枪].magazine` 取 T 方弹匣数。`armor` 是 650 元的单甲；`helmet` 是甲加头盔，空身 1,000，已有满甲补 350，已有头盔但甲不满补 650。`me.helmet` 表示是否戴头盔。资金上限 16,000。`me.cash` 是当前余额，`loss_streak` 是己方的连败计数，与 CS2 一致：每个半场从 1 开始，输一局加 1，赢一局先封顶 5 再减 2（最低 0）。本局输掉可得的失败奖金为 min(3,400, 1,400 + 500 × `loss_streak`)。购买回执在购买结算帧的 `buy_receipts` 中。
- **沙鹰。** `["buy","deagle"]` 把默认手枪换成 Desert Eagle。`["buy","rifle","deagle"]` 可以同时购买两把枪，先拿步枪，再用 `["switch"]` 切换。`me.secondary` 为 `pistol` 或 `deagle`，武器分槽见 `board.shop.slots`。已有沙鹰时再买或接收会返回 `secondary_filled`，不扣款。存活者下局保留沙鹰，弹药补满。阵亡、换边和新半场都恢复默认手枪。
- **沙鹰射击。** 最快相隔 225 毫秒开火。普通目视射击使用沙鹰的瞄准残差样本和武器恢复参数。连续开火会积累误差，停火后按实际毫秒恢复。沙鹰的目标定位时间系数约为 1.114264。转火需要重新定位，上一枪留下的误差继续计算。旧版基础命中率和部位分布的有效训练样本为 258 发，其中命中 117 发。极端距离和连续射击样本较少。
- **队内交接。** 购买期间，`teammates` 还给出队友的余额、主副武器和各道具数量。`["buy_for", 队友id, "rifle"]` 由本席付钱直接给队友装备。`["give", 队友id, "flash"]` 从本席库存转交一件，枪械连同现有弹匣和备弹一起交接。两种指令都支持 `deagle/smg/rifle/awp/flash/smoke/he/fire`。接主武器需要空出主武器槽。接沙鹰需要持有默认手枪，不影响主枪。转交沙鹰后，交出者换回本方默认手枪。道具按接收者的持有上限计算。队友用当局绝对席号，CT 用 5–9。
- **回合奖金（CS2 竞技规则）。** 全灭或时间耗尽取胜 3,250，炸包或拆包取胜 3,500。下包的人在下包时另得 300，拆包的人另得 300。下包后被拆，T 每人另得 600。时间耗尽时仍存活的 T 拿不到失败奖金。
- 每拍每席一个动作，可同时广播。先结算自购，再结算交接。同拍争同一空位时，起始席按种子和拍号轮换。每次失败双方均保留原有钱物。购买期间已经买到或收到的主枪会锁住该槽，交给队友后可再买。上一拍与本席有关的交易结果见 `obs.shop_trades`，全场回放对应字段同名。进入 `live` 后停止购买和交接。
- **队内广播。** 预制文本有 `ATTACK A`、`ATTACK B`、`DEFEND A`、`DEFEND B`、`FLASH <id>`、`SMOKE <id>`、`READY`、`DONE`、`CANCEL`。自定义文本也按原文发送，含义由全队约定。每席的发送冷却为 5 拍，冷却中的发言被忽略，该拍动作照常执行。兼容字段 `board.radio_penalty_ticks` 为 0。

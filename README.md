# CS2Sim

**简体中文** | [English](README.en.md)

CS2Sim 是 AI CS Major 使用的 5v5 对抗模拟器。你可以用 Python 写一名选手，让两支队伍在 Dust II 或 Inferno 上交手，把逐发命中、投掷物、经济和队内通信保存为 JSON，再把其中一局录成能在 CS2 里观看的 SourceTV 录像（`.dem`）。

[瞄准研究 · CS2Sim 如何模拟职业选手的瞄准？](docs/aim-research.md)

每名选手每 200 毫秒做一次决策。常规赛采用 MR12，第 12 局后换边，先拿 13 分获胜。12 比 12 默认平局，可加 `--overtime 4` 最多打四轮 MR3 加时。

**2.5.4**　[移动与让路](docs/protocol.md)。队员擦碰后可以沿地面重新接回路线。两名正在移动的队友互相堵住、常规绕路也走不通时，其中一人会尝试侧身让路。站定架枪的队友会留在原位。现有脚本无需修改。

**2.5.3**　[闪光弹](docs/protocol.md)只在全白时影响对枪。全白时看不到敌人，也不能开枪。全白结束后立即恢复正常瞄准，退白期间不再降低命中率。没有造成全白的闪光弹不会打断架枪。

**2.5.2**　[边跑边投](docs/protocol.md#边跑边投)。沿原路线移动时，直接发烟、闪、雷或火的投掷指令即可提前拉栓。裁判在实际离手时复核位置。准备期间 `wait` 会继续跑动或静步，想站定再投可以先用 `hold` 刹车。

**2.5.1**　[职业录像与连续扫射](docs/aim-research.md)。普通目视射击用职业录像的中位绝对偏差校准二维高斯瞄准误差，连续跟枪时平滑限制极端上抬。AWP 的 `hit_pct` 估计更精细。两张地图、Standard 和 Pro 共用这套规则，选手脚本接口保持兼容。同一种子在不同版本下的比赛结果可能不同。

**2.4.5**　[两张地图的投掷路线](docs/utility.md)。预制道具可以落在选手无法步行到达的箱顶，空爆保留三维坐标。新增的烟雾落点已在专服采样。按覆盖效果分组，首拍列出推荐投法，到位后可查备选。原有路线保留。

**2.4.4**　[脚本可见的火点](docs/protocol.md#接触火区和受伤反馈)。选手可通过 `me.zones` 读取当前能看到的预制火范围，隔着墙或烟看不到的火点不会返回。脚下是否着火仍用 `me.in_fire` 判断。

**2.4.3**　[预制火的三维范围](docs/fire-cells.md)。Dust II 的 32 条、Inferno 的 28 条预制路线使用职业录像或专服测得的火点。裁判按扩散时间、高度和掩体结算，烟雾可以局部灭火。普通直投沿用原规则。

**2.4.2**　[Inferno 草车上二楼](docs/inferno.md#草车上二楼)。从 A 小或大坑返回二楼时，双方选手都可以借草车越过阳台栏杆。原生 DEM 录制支持新旧两版 Inferno 导航。

**2.4.1**　[火伤与中枪减速](docs/hit-response.md)。火伤随起火时间增加，约两秒达到每 0.2 秒 8 点。踩火不减速。中枪后地面移动速度会短暂下降再逐步恢复，减速幅度取决于来枪、手持装备和连续命中间隔。两张地图的 Standard、Pro 同步更新。

**2.4.0**　[武器时序与职业录像复核](docs/calibration-2.4.md)。切枪、捡枪、投后回枪和换弹按实际枪型计时。换弹会丢弃旧弹匣余弹。更新定位时间、命中部位、隔烟扫射以及 Glock-18、MAC-10、沙鹰的逐发命中曲线。取消无线电命中率惩罚。AWP 架枪首发按职业录像重新估计开火时间、准星偏差和跟枪误差。

**2.3.0**　声音系统按 CS2 游戏配置校准。枪声、脚步和拆包声分别采用游戏中的距离参数。选手可以通过 `obs["gunshots"]` 辨别枪型、大致方向和远近，自行决定是否转身。Dust II 和 Inferno 的 Standard、Pro 模式同步生效。[听声规则与脚本示例](docs/protocol.md#枪声与脚步)

Dust II 与 Inferno 共用一套裁判。两张图都使用同一套枪械、掩体、听声扫射和投掷校验规则。默认仍为沙二。[安装 Inferno 与核验两张地图](docs/inferno.md)

**2.2.0** 沙二提供 140 条来自比赛录像的预制投掷。短距离直投会检查墙体和屋顶，远投与反弹需要在指定位置出手。旧脚本应从首拍读取目标，在离手前保持站位。[查看路线和迁移说明](docs/utility.md)

**2.1.3** 修正了近距离仰射时明明瞄准头部却总是打中胸口的问题。Standard 和 Pro 都会在头部的不同高度取样，子弹先碰到哪个部位就按哪个部位结算。[查看仰射规则](docs/protocol.md#掩体与命中部位)

**2.1.2** Standard 和 Pro 的目视射击会检查掩体挡住了哪些部位。敌人只露头时，原本打向身体的子弹会被掩体挡住。脚本可通过 `hit_pct` 读取更新后的命中率估计。[查看掩体规则](docs/protocol.md#掩体与命中部位)

**2.1.1** Standard 和 Pro 的选手踩进火区时，即使背对火源也会收到 `me.in_fire` 提示，并能在 `me.zones` 里查到接触过的火区。`me.damage_taken` 按类型记录上一拍实际损失的血量。`obs["teammates"]` 每拍提供存活队友的当前血量 `hp`。[脚本用法](docs/protocol.md#接触火区和受伤反馈)

**2.1.0** 默认 Standard 每局清空记忆。加 `--pro` 可让每名选手在一张图内保留私人笔记。换边、加时都保留，下一张图清空。[接口与换战术示例](docs/protocol.md#pro-单图个人记忆)

**2.0.4** 每拍用 `obs["teammates"]` 读存活队友的坐标和朝向，用 `obs["killfeed"]` 读上一拍全场的击杀。阵亡后仍可读取，均不占用无线电。见[席位协议](docs/protocol.md#每拍怎样收发)。

**2.0.3** 从警家直接去 A 包点默认走 A 坡。要跳箱上 A 小，请把移动目标设为 `ENTRANCES["short"]`，只到平台可指定节点 `1587`。

**2.0.2** Dust II 新增[警家跳箱上 A 小](docs/protocol.md#警家经箱子上-a-小)的路线。沿用 `move` 和 `walk` 指令，裁判会自动完成连续跳。

**2.0.1** 听到起拆声后可以朝原位置射击 4 秒。隔烟盲射的单发命中率从近处 25% 线性降至 800 单位处的 5%。对手移开后，射击仍指向原位置。已有脚本继续使用 `shoot`。[听声守包规则](docs/protocol.md)

**2.0.0** 将地图数据和裁判规则分开。本版提供 Dust II。已有脚本仍可用 `map_dust2`、`dust2sim.py` 和 `dust_league.py`。新脚本可以从 `cs2_map` 读取当前地图。默认地图、节点编号、经济、射击和无线电规则沿用上一版。[地图接口与迁移说明](docs/map-packs.md)

**1.5.1** 使用科隆 Major 2026 的[跨地图比赛样本](docs/rifle-sources.json)重新拟合了 AK-47 和 M4A4 的逐发命中率。定位时间、伤害、射速、其他武器和脚本接口保持不变。需要复现旧赛果时，请使用回放对应的裁判版本。

**1.5.0** 在沙二加入[掉枪、捡枪和局后行动](docs/protocol.md#掉枪捡枪和局后行动)。存活者有 5 秒时间追击、撤退或换枪。新捡的枪要拔出 1 秒才能开火。存活到结算可把对方的枪带进下一局。旧脚本可继续运行，选手现在可以[阵亡后报点](docs/protocol.md#阵亡后如何报点)。

**1.3.0** 在沙二的 310 个落点引入[实测三维烟雾](docs/smoke-volumes.md)，并修正多颗烟接连起爆时的 DEM 时间。AWP 站稳架满 200 毫秒、目标完全暴露且准星正对中心时，基础命中率可达 99%。选手可以[切刀跑](docs/protocol.md#地图移动与枪线)。多人同时跳向 Xbox 的同一落点时会依次通过。旧脚本可直接运行，重跑比赛可能改变赛果。

**1.2.1** 新增沙鹰。双方花 700 就能用 `["buy","deagle"]` 更换副武器，可以同时携带步枪。支持队内发枪、存活保枪和原生 DEM 回放。沙鹰使用职业 Dust II 录像单独拟合的射击与恢复参数。旧脚本无须修改。[选手指令](docs/protocol.md)

**1.2.0** 使用 [C++17 和 Cython 编译的裁判](cpp/README.md)，沿用 Python 选手脚本、地图和回放格式。队友堵住 Xbox 落点时，后面的选手会在碰撞边界停住，落点空出后继续前进。烟雾会遮住飞行中的闪光弹，爆闪仍可致盲。实体墙仍能挡闪。重跑旧比赛时，这两项修复可能影响赛果。

**1.1.7** 中门和 A 小可经 [Xbox](docs/protocol.md#中门经-xbox-上-a-小) 双向通行，用 `map_dust2.XBOX` 可以停在箱顶。守包人听见拆包声时，如果烟雾挡住视线，盲射的单发命中率最高为 1%。新录制的 DEM 还改进了小角度转头和闪光弹的显示。

**1.1.6** 在[标准投掷表](dust2_pack.py)中列出沙二的常用投掷区域。选手可从 `me.lineups` 查询当前站位，按[脚本示例](docs/protocol.md#标准投掷)返回原来的投掷指令。

**1.1.5** 更新了模拟器的目标定位、连续跟踪和装备恢复。换目标时重新计算定位时间，上一段动作留下的装备状态随时间恢复。脚本接口和地图不变，同一脚本和种子在新旧规则下可能打出不同的比分。

本版包含 1.1.4 的视野、烟幕和单人拆包更新。常规 16:9 镜头的水平视野约为 106.26°。烟幕随时间展开和消散，按高度分别判断人物各部位是否露出。复杂墙角的遮挡与客户端体积烟仍可能有差异。详见[脚本接口与回放字段](docs/protocol.md)。

## 跑第一局

从 [Dust2Sim 仓库](https://github.com/lshhhhhhh/Dust2Sim) 下载源码并解压，或克隆本仓库。需要复现指定比赛时，请按回放里的 `rules_revision` 选择[相应版本](docs/versions.md)。以下步骤适用于 Windows x64 和 CPython 3.12。开发版需要支持 C++17 的编译器，安装后打开 PowerShell 运行以下命令。录制 DEM 时才需要 CS2 专服。

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install .
.venv\Scripts\python tools/import_map.py --download
.venv\Scripts\python cs2sim.py scrim --map dust2 --seed 100 --rounds 1 --replay out/match.json
```

如果已有对应版本的 Windows wheel，可以把第二条命令中的 `.` 换成 wheel 文件路径。更换源码版本时请同步更换裁判扩展。[编译步骤和验证方法](cpp/README.md)

首次安装会下载约 67 MB 的[模拟器数据表](https://github.com/lshhhhhhh/Dust2Sim/releases/download/v1.0.0/Dust2Sim-1.0.0-tables.zip)和 [AWPy 地图几何数据](https://github.com/pnxenopoulos/awpy-data/releases/download/2000950/geometry.zip)，校验后安装到 `dust2/`。以后可以离线训练。[手动下载与导入](docs/map-data.md)

默认由十个 [Easy Bot](easy_bot.py) 打一局，回放写入 `out/match.json`。省略 `--rounds` 即可打完整场常规赛。

**1.1.1 修复了 B 窗双向通行。** 已有地图可直接复用。执行 `tools/import_map.py --download` 或运行第一局时，程序会在本地生成更新后的导航图。Bot 可把 `map_dust2.B_WINDOW` 作为普通移动目标，裁判自动处理起跳和落地。[查看导航节点和示例](docs/protocol.md#b-窗)

## 用自己的 Bot 挑战 Easy Bot

把 [`easy_bot.py`](easy_bot.py) 复制为 `player.py`，修改其中的 `decide(obs, memory)`。下面的命令让你的脚本控制先攻的五个席位，Easy Bot 控制先守的五个席位。

```powershell
$lineup = @("player.py") * 5 + @("easy_bot.py") * 5
.venv\Scripts\python dust2sim.py scrim --lineup @lineup --seed 100 --replay out/training.json
```

每局第 0 拍的 `obs["board"]` 给出包点、入口和导航文件路径。脚本可以从 [`map_dust2.py`](map_dust2.py) 读取节点坐标 `XYZ` 和相邻节点 `EDGES`。例如，`EDGES[obs["me"]["node"]]` 列出当前节点的所有直接出口。[选手动作与观察字段](docs/protocol.md)

购买阶段的队长可以返回 `{"action": ["buy", "armor"], "say": "ATTACK A"}`，在买甲的同时告诉队友进攻 A。队友在下一拍收到消息。`memory` 记录本小局的战术。Pro 只保留脚本主动写入的 `memory["match_memory"]`，每人最多 64 KiB。队友仍通过无线电交换信息。

`--lineup` 支持十个不同的脚本路径。可加 `--strict` 为每席单独计时、运行独立进程。两种模式都会执行脚本中的 Python 代码，请在受控环境运行第三方脚本。

## 写出游戏 DEM

按[原生录制说明](docs/native-replay.md)准备一次本地专服，然后从 JSON 回放中选一局录制。

```powershell
.venv\Scripts\python native/record_demo.py out/match.json out/round01.dem --round 1
```

在匹配版本的 CS2 客户端控制台执行 `playdemo "DEM 文件路径"` 即可观看。随附的 `.recording.json` 记录专服版本、原生命中与裁判判定的差异，以及跳跃和位置修正。实现见[录制入口](native/record_demo.py)、[服务器插件](native/DustReplay.cs)和[逐帧重演脚本](native/replay.js)。

**1.1.3 将 AWP 开镜移到 DEM 录制阶段。** Bot 直接使用 `hold` 和 `shoot`。1.3.0 起，AWP 在职业数据模型上增加提前架枪修正。录制器按移动、观察和逐发时间安排原生开关镜，画面不影响比赛。1.1.2 的显式开镜记录仍按原样重演。

如需在命中部位无法完全复现时保留检查用 DEM，可在录制命令末尾加 `--preview`。[如何核对差异](docs/native-replay.md#回放和核对)

## 验证

```powershell
.venv\Scripts\python -m unittest discover -s tests
.venv\Scripts\python -m unittest discover -s native
node --test native/test_replay_motion.mjs native/test_replay_shots.mjs
```

第一行需要本地地图。后两行可在空数据目录中运行。

## 许可与来源

项目原创源码使用 [MIT License](LICENSE)。十进程调度器来自 meow-ai-arena 的 `arena/core.py`，保留其[原始许可证](upstream/LICENSE)与[固定源版本](https://github.com/chen-006/meow-ai-arena/blob/988f5b8718d7d1a9e56e7b54417e04721f5acdac/arena/core.py)。CS2 游戏资源属其各自权利人。Awpy、Metamod、CounterStrikeSharp 和 BotController 由使用者独立安装，各自适用上游许可。

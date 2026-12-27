# 在 CS2 里看一局模拟赛

录制器在隔离的 Windows 本地专服上重演十名选手，使用 CS2 的物理、人物动作和 SourceTV 写出 DEM。裁判仍决定比赛结果。录像端会核对原生接触和模拟命中，二者偶尔可能有差异。

从 1.5.0 开始，判胜后仍有 5 秒的行动记录。转写器在判胜拍发出回合事件，随后继续播放追击、撤退和换枪，不再追加第二段 5 秒静帧。持枪型号取自回放的 `gun_sides`，拾取在玩家到达位置的那一拍生效。更早的存档按原有规则回放。

## 准备专服

本版实测环境为 Windows、Python 3.12 x64、CS2 专服 build 2000952，以及带 Roslyn C# 编译器的 Visual Studio。Dust II 使用 build 2000950 的地图数据，Inferno 使用 build 2000952。录制前会检查对应的专服版本和地图指纹。游戏和工作目录放在同一 NTFS 卷可复用只读 VPK。

录制 Inferno 前请按[地图安装说明](inferno.md)准备导航数据。旧录像继续读取原导航，新录像使用带草车路线的导航。回放会依次重演木桶、车头、阳台外沿和翻栏杆四次跳跃。检查 `jump_audit` 时，紧接下一跳的落地高度取自下一跳施加起跳速度之前。

将这些上游发行压缩包放入一个本地文件夹，保留原文件名。

| 上游 | 版本与文件 |
| --- | --- |
| [Metamod:Source](https://www.metamodsource.net/downloads.php?branch=master) | `mmsource-2.0.0-git1494-windows.zip` |
| [CounterStrikeSharp](https://github.com/roflmuffin/CounterStrikeSharp/releases) | `counterstrikesharp-with-runtime-windows-1.0.381.zip` |
| [CS2 Bot Controller](https://github.com/XBribo/CS2-Bot-Controller/releases) | `BotController-MM-windows-0.10.1.zip` 和 `BotController-CSS-API-0.10.1.zip` |

```powershell
.venv\Scripts\python native/restore_renderer.py "游戏安装目录\game" "插件压缩包目录"
.venv\Scripts\python native/record_demo.py out/match.json out/round01.dem --round 1
```

第一条命令在仓库的 `.cache/dust-demo-native/game` 准备专服副本。第二条临时再建一份运行目录，编译 C# 插件、加载回放、绑定本机回环地址并录制。有现成专服时可以直接向录制命令传 `--server "隔离专服目录\game"`。并行任务应使用不同的 `--port`，相邻的下一个端口留给 SourceTV。

## 回放和核对

在对应版本的 CS2 客户端控制台执行 `playdemo "DEM 文件路径"`。游戏 HUD、观战视角和播放控制由客户端提供。只录一个片段可追加 `--start 16.8 --seconds 3`，时间使用裁判回合秒数。普通的逐发比赛记录会先测量原生射击偏移，再录最终 DEM。

`.recording.json` 中的 `contacts.discrepancies` 给出命中差异，`jump_audit`、`path_gaps` 和 `unsafe_corrections` 用于定位动作问题。`demo_sha256` 与 DEM 内容对应，`round_origin_tick` 是游戏内的起始时钟。游戏不兼容新版 DEM 时可核对报告中的 `server_build`。

### 回放中的转头

有逐发时间和视角记录时，新录制的 DEM 默认启用 `pro_turn_v1`。它用 64 段职业录像的中位曲线，在 109.375 毫秒内呈现横向 8° 至不足 12° 的转头，保留原始起止视角。俯仰变化超过横向变化一半、移动跟随、跨越阵亡或原本更慢的片段均沿用原视角。若当前 200 毫秒片段与该选手开火前后各 5 个游戏 tick 的区间相交，也会保留原视角。

在 `.recording.json` 的 `camera_turns` 中，`applied` 记录处理次数，`by_seat` 按席位 0 至 9 统计。缺少逐发时间或视角记录时，`profile` 为 `legacy`。此项只影响新录制的镜头，比赛判定和已有 DEM 保持原样。

### 视野与烟幕

闪光弹飞行时只显示一个游戏模型，不绘制拖尾。录制器优先使用三维采样，只有平面记录时沿用模拟的水平坐标和时序，高度由重演器估算。带彩色线的旧 DEM 需从原比赛记录重新转写。

从 1.1.4 起，裁判使用普通 16:9 镜头的水平视野，按水平方向和地图遮挡判断目视接触。镜头俯仰、开镜放大、观战透视和客户端的体积烟仍可能改变观众所见。

A 小定点烟的实际落点见 `area_events[].node`。旧脚本指定箱顶节点时，裁判会记录原始请求 `requested_node`，并把修正后的地面节点和坐标交给录制器。旧回放保留当时的事件和落点。

1.3.0 起，准备时间重叠的烟雾弹分配给不同的录制助手。`.recording.json` 的 `smoke_timing` 逐颗列出计划和实测起爆时刻及偏差，单位为相对回合录制首拍的 tick。`smoke_windows` 使用 DEM 的绝对 tick，起点取实际起爆事件。缺失事件或严重偏移会中止输出。详见[实测和限制](smoke-volumes.md#录像)。

录制器沿用原始 `area_events` 的落地时刻。每次在同一处补烟也会单独记录。复盘地图可按 `smoke` 的顺序读取 `smoke_eye_radii`，显示该拍与落点等高的站立者眼位处的遮挡半径。半径为零时仍可能有烟雾实体。旧记录没有该数组，可回退到回放头的 `utility.smoke_radius`。

### AWP 的观战视角

1.1.3 起，模拟赛没有开镜动作或开镜状态。录制器从移动、预瞄、切换装备、投掷和开火记录生成镜头指令。剪辑若从开镜中途开始，视角可在专服预播放时恢复。录制不修改比赛记录、开火时间或结果。

新录制的 DEM 默认让 AWP 在横向修正尚未结束时打空。对于自动生成的开镜镜头，录制器通常在开火前 9 至 11 个游戏 tick 发出开镜指令。首枪和回镜后的跟枪都适用。近距离限制横扫角度，对移动目标优先表现出跟枪滞后。选手明确记录的开关镜动作、无逐发数据的旧局、打向远处声音位置的盲射以及命中其他人的子弹均保留原有时序。

同名 `.recording.json` 中的 `lateral_awp` 按枪列出开火 tick、席位、带方向的水平偏移量（游戏单位）和偏移类型。`side` 表示横向偏差，`trailing` 表示跟枪滞后。第五项如有，表示计划提前多少 tick 开镜。实际开镜时刻以 `awp_scope.views` 为准。直接播放已录好的 DEM 时画面不变。

在同名 `recording.json` 中查看 `awp_scope.source`，各取值的含义如下。

| 取值 | 数据来源 |
| --- | --- |
| `presentation` | 1.1.3 录制器生成的观战镜头。不能据此推断 Bot 做过开镜决策。 |
| `recorded` | 兼容 1.1.2 保存的 `scoped` 和 `shot_scoped`。原有记录优先，包括明确的未开镜状态。 |
| `unknown` | 更早的记录缺少开镜数据。保留原有行为，不猜测选手意图。 |

`changes` 给出开关镜指令，`views` 记录专服视角变化，`shots` 逐发对照预期与专服状态和倍率。这些 tick 相对录制片段第一帧，负数表示预播放。`mismatches` 统计逐发不一致的数量。每个确认过的开镜片段仍可能包含开火后的原生退镜。

### 预览与严格核对

默认录制会在原生命中部位与裁判不符时停止。若只想检查回合过程，可追加 `--preview`。预览仍使用原始命中记录，并核对原生开火、道具和回合事件。报告中的 `preview` 为 `true`，`hitgroups.discrepancies` 逐项列出期望和实测部位。实测列表为空表示该时刻未检测到对预期对象的原生接触。对照画面时还要检查 `contacts.discrepancies` 和 `awp_scope.mismatches`。

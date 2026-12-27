# Dust II 投掷路线与迁移

沙二从 CS2Sim 2.2.0 开始使用下列规则。[炼狱小镇](inferno.md)从 2.3.0.dev1 起共用相同的校验流程，站位和轨迹由各自的地图包提供。Standard 和 Pro 采用相同的投掷规则。选手仍发送道具类型和目标节点。裁判先查预制投掷，再检查能否近距离直接投到目标。没有匹配的远投、隔墙投或反弹投会被拒绝。导航能走到某处，不代表道具能飞过去。

## 给脚本作者

1. 首拍读取 `board.utility.lineups`。按名字或目标选路线，从 `sources` 找一个起点。不要把整个区域都视为合法起点。
2. 到达起点后，确认名字出现在 `me.lineups`，再按 `[row["kind"], row["target"]]` 出手。跳跃途中不能借用地面路线。预制跳投的腾空出手已经包含在记录里。
3. 经过 6 拍准备，裁判按离手时的实际坐标复核。沿墙侧移或跑出站位可能取消这次投掷。道具仍在背包里时，脚本可以重新找位。投掷成功后再加上 `travel_ticks` 才会生效。
4. 普通直投最远 125 雷达单位，约 550 游戏单位。这个保守上限是模拟器的规则。还要满足视线、出手通道、限速与弹道净空检查。`exact` 只能关闭烟雾落点替换。脚下烟仍可用 `["smoke"]`。

例如，A 大车位火沿用 `A_CAR_FIRE`，新起点为 7124、7125、7320、7321，目标为 9691，飞行 7 拍。原来的 6578 到 4854 已失效。B 窗烟仍可从 B 洞上层越墙投出，预制起点为 1195、8465、8489，目标 9985，飞行 46 拍。

[常用路线与示例代码](protocol.md#标准投掷) · [全部 140 条投掷记录](../dust2_throws.json) · [烟雾采样与校准](smoke-volumes.md)

## 数据从哪里来

本次使用 58 份本地 CS2 职业比赛 Dust II GOTV 录像。离线工具提取了 23,180 次可配对的出手和爆开事件，18,884 次通过轨迹、起点、落点等检查。保留常用战术后，再按起点和终点的联合分布补充其他高频组合。每条路线选取一次真实出手，保留该次的飞行时间与反弹，不组合不同选手的起止位置。

| 种类 | 路线数 | 结算位置 |
|---|---:|---|
| 烟雾弹 | 48 | 40 个不同落点，均有专服体积样本 |
| 闪光弹 | 36 | 录像的三维爆点 |
| 燃烧弹 | 32 | 职业赛录像中各火点的三维位置和扩散时间，详见[火区测量](fire-cells.md) |
| 手雷 | 24 | 录像的三维爆点 |

- `demo` 为源录像 SHA-256 的前 16 位，`release` 为原始出手 tick。`support` 是附近起止组合的样本数。`anchor` 是代表起点，`sources` 为可用站位。两队分别从出生区域出发都可以到达全部 841 个不同站位，共 1,113 个路线与站位组合。
- 起点关联可行走地面，校验出手者的实测位置、脚下高度、手部到首个轨迹点的连线。扩展站位与代表点之间限 60 游戏单位，地面高差不超过 12 单位，要求双向连通并通过多高度遮挡检查。落点水平方向限定在实测爆点 40 游戏单位以内，单独检查高度和遮挡。
- `track` 各项为相对 64 Hz tick 和游戏世界坐标 X、Y、Z。压缩时保留反弹拐点，逐段检查地图碰撞网格。烟火按节点校正落点，末端出现单帧跳动时仅允许用不超过 8 tick 且无遮挡的短线段连接。裁判按 5 Hz 取样，回放在离手事件中只存一次轨迹，原生录像将首尾对齐离手和生效时刻。旧回放仍可沿用原路径。
- 对无预制的直投，裁判按出手高度、目标高度和飞行时间构造重力抛物线，每 50 毫秒检查中心和四个方向的净空。脚下烟按短落地后等待处理。遮挡测试使用当前地图网格。移动物体、玩家挡道具、动态反弹及任意力度的自由投掷仍未完整模拟。预制路线允许在小范围站位复用职业录像，不保证每一个站位在客户端以相同按键和瞄角都能复现。

## 离线维护

准备好同版地图、已编译裁判和合法取得的本地 Dust II 录像。离线提取需要 demoparser2、pandas、numpy，建表另需 scipy。运行比赛无需这些分析依赖。原始录像和提取缓存不放入发行包。

```powershell
$files = Get-ChildItem -LiteralPath D:/demos/dust2 -File -Filter *.dem
$demos = $files.FullName
python tools/maps/extract_utility.py .cache/throws @demos
python tools/maps/build_utility.py .cache/throws .cache/throws-candidate.json
python tools/maps/bake_fire.py .cache/throws-candidate.json .cache/throws-measured.json --demos .cache/fire-demos
```

检查候选表的站位、飞行时间和烟雾落点，确认后更新 `dust2_throws.json`。新落点须按[采样说明](smoke-volumes.md)补录。保留 `tools/maps/dust2_smoke_anchors.json` 中的历史落点。执行以下测试核对可达性、起手与取消、实际生效、回放和烟雾体积。

```powershell
python setup.py build_ext --inplace
python -m unittest discover -s tests
python -m unittest discover -s native
```

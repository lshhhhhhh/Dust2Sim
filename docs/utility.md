# Dust II 投掷路线与迁移

沙二从 CS2Sim 2.2.0 开始使用下列规则。[炼狱小镇](inferno.md)从 2.3.0.dev1 起共用相同的校验流程，站位和轨迹由各自的地图包提供。Standard 和 Pro 采用相同的投掷规则。选手仍发送道具类型和目标节点。裁判先查预制投掷，再检查能否近距离直接投到目标。没有匹配的远投、隔墙投或反弹投会被拒绝。导航能走到某处，不代表道具能飞过去。

## 给脚本作者

四类预制路线都支持[边跑边投](protocol.md#边跑边投)。沿路线移动时直接用原来的 `[kind, target]` 提前拉栓，静步、跑动和站定共用同一套动作。下面是到位后投掷的方法。

1. 首拍读取推荐表 `board.utility.lineups`。按名字或目标选路线，从 `sources` 找一个起点。不要把整个区域都视为合法起点。
2. 到达起点后，确认名字出现在 `me.lineups`，再按 `[row["kind"], row["target"]]` 出手。跳跃途中不能借用地面路线。预制跳投的腾空出手已经包含在记录里。
3. 经过 6 拍准备，裁判按离手时的实际坐标复核。沿墙侧移或跑出站位可能取消这次投掷。道具仍在背包里时，脚本可以重新找位。投掷成功后再加上 `travel_ticks` 才会生效。
4. 普通直投最远 125 雷达单位，约 550 游戏单位。这个保守上限是模拟器的规则。还要满足视线、出手通道、限速与弹道净空检查。`exact` 只能关闭烟雾落点替换。脚下烟仍可用 `["smoke"]`。

例如，A 大车位火沿用 `A_CAR_FIRE`，新起点为 7124、7125、7320、7321，目标为 9691，飞行 7 拍。原来的 6578 到 4854 已失效。B 窗烟仍可从 B 洞上层越墙投出，预制起点为 1195、8465、8489，目标 9985，飞行 46 拍。

[常用路线与示例代码](protocol.md#标准投掷) · [沙二 1,310 条投掷记录](../dust2_throws.json) · [烟雾采样与校准](smoke-volumes.md)

## 同一战术的不同投法

| 地图 | 推荐烟 | 推荐闪 | 推荐火 | 推荐雷 | 首拍合计 | 另有备选 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Dust II | 112 | 147 | 138 | 115 | 512 | 798 |
| Inferno | 77 | 142 | 112 | 126 | 457 | 645 |

每局首拍只列推荐路线，包含 2.4.4 的全部 237 条旧路线。每拍的 `me.lineups` 只引用首拍表中的名字。当前站位另有备选投法时，`me.lineup_variants` 给出这些名字对应的 `[kind, target, travel_ticks]`。脚本可以只看推荐路线。备选路线也要分别检查道具库存、冷却和出手位置。

备赛时可以用 Python 按需查询。例如，查询 Inferno 棺材烟的不同站位和飞行时间。

```python
from utility_lineups import LINEUPS, lineup_options

for name in lineup_options("B_COFFINS_SMOKE"):
    row = LINEUPS[name]
    print(name, row.label, sorted(row.sources), row.target, row.travel_ticks)
```

`lineup_options` 的第一个名字是推荐投法。同组投法的起点、落点、速度、遮挡和效果仍然各自独立。不要把第一条的目标与第二条的站位组合。可用 `me.get("lineup_variants", {})` 查询当前位置的备选。离线查全表用 `LINEUPS`，只查推荐表用 `RECOMMENDED`。

分组只影响检索。离线工具分别比较 T 和 CT 的火点随时间覆盖哪些站位、手雷对各站位的无甲伤害、闪光弹在正面视角的作用时间与爆开前一拍的遮挡、烟雾在第 5 和第 20 拍封住的抽样视线。烟雾采用静态无阻挡的局部视线，闪光没有模拟所有朝向。采样结果不能保证两种投法在每个角度、每一拍都等效。

工具先保留旧名和指定战术，再按附近投掷样本数排序。候选与推荐投法直接比较，使用加权 Dice 相似度 `2(a·b)/(‖a‖²+‖b‖²)`，低于 0.70 时单独展示。相反方向、部分高低差以及烟火落在不可行走物体上的情形另行区分。相似度与采样间距只是目录筛选参数，比赛判定不使用这些阈值。没有每图或每类数量上限。

## A 小箱顶火

在猫道的 7026 等 14 个出手点，检查 `FIRE_3440_1182` 是否在 `me.lineups` 中，站稳后发 `["fire",1182]`。6 拍准备，离手后再飞 10 拍。用 T 方燃烧瓶，满血守方站在 1247 不动且没有烟灭火时，起火约 0.4 秒后首次掉血，3.6 秒后阵亡。1182 是箱顶落点，不能用作走上箱子的指令。

## 数据从哪里来

从 2.4.5 起，建库工具保留旧表，不对任何道具设置总数上限。新增路线要求附近至少有 3 次投掷，按起点和终点联合去重。只有指定站位的完整预制路线可以使用不可步行的目标。烟雾弹优先检查精确匹配的预制投掷，普通烟仍执行原有地面替换。2.5.2 起可在接近合法站位时提前准备，裁判仍会在离手时复核站位和通道。


本次使用 80 份本地 CS2 职业比赛 Dust II GOTV 录像。离线工具提取了 37,472 次可配对的出手和爆开事件，34,906 次通过轨迹、起点、落点等初筛。保留常用战术后，再按起点和终点的联合分布补充其他高频组合。每条路线选取一次真实出手，保留该次的飞行时间与反弹，不组合不同选手的起止位置。

| 种类 | 路线数 | 结算位置 |
|---|---:|---|
| 烟雾弹 | 274 | 224 个不同落点，均有专服体积样本 |
| 闪光弹 | 522 | 录像的三维爆点 |
| 燃烧弹 | 269 | 职业赛录像中各火点的三维位置和扩散时间，详见[火区测量](fire-cells.md) |
| 手雷 | 245 | 录像的三维爆点 |

- `demo` 为源录像 SHA-256 的前 16 位，`release` 为原始出手 tick。`support` 是附近起止组合的样本数。`anchor` 是代表起点，`sources` 为可用站位。两队分别从出生区域出发都可以到达全部 3,889 个不同站位，共 10,467 个路线与站位组合。
- 起点关联可行走地面，校验出手者的实测位置、脚下高度、手部到首个轨迹点的连线。扩展站位与代表点之间限 60 游戏单位，地面高差不超过 12 单位，要求双向连通并通过多高度遮挡检查。烟火的落点在实测位置水平 40 游戏单位以内，单独检查高度和遮挡。闪光和手雷保留实际空爆位置。如果正下方没有合适节点，选取有效距离内无遮挡的参考点。
- `track` 各项为相对 64 Hz tick 和游戏世界坐标 X、Y、Z。压缩时保留反弹拐点，逐段检查地图碰撞网格。烟火按节点校正落点，末端出现单帧跳动时仅允许用不超过 8 tick 且无遮挡的短线段连接。裁判按 5 Hz 取样，回放在离手事件中只存一次轨迹，原生录像将首尾对齐离手和生效时刻。旧回放仍可沿用原路径。
- 对无预制的直投，裁判按出手高度、目标高度和飞行时间构造重力抛物线，每 50 毫秒检查中心和四个方向的净空。脚下烟按短落地后等待处理。遮挡测试使用当前地图网格。移动物体、玩家挡道具、动态反弹及任意力度的自由投掷仍未完整模拟。预制路线允许在小范围站位复用职业录像，不保证每一个站位在客户端以相同按键和瞄角都能复现。

## 离线维护

准备好同版地图、已编译裁判和合法取得的本地 Dust II 录像。离线提取需要 demoparser2、pandas、numpy，建表另需 scipy。运行比赛无需这些分析依赖。原始录像和提取缓存不放入发行包。

```powershell
$files = Get-ChildItem -LiteralPath D:/demos/dust2 -File -Filter *.dem
$demos = $files.FullName
python tools/maps/extract_utility.py .cache/throws @demos
python tools/maps/expand_utility.py dust2 .cache/throws .cache/fire-demos .cache/dust2.json
```

同一份录像应同时生成出手轨迹和[完整火点记录](fire-cells.md)。`expand_utility.py` 读取当前发行表，在候选文件旁写入 `.audit.json`，记录每种道具的筛选数量和缺少体积的烟雾落点。已有投掷不覆盖。新落点须按[采样说明](smoke-volumes.md)补录。

```powershell
$nodes = (Get-Content .cache/dust2.audit.json -Raw | ConvertFrom-Json).missing_smoke
$env:CS2SIM_MAP = $env:DUST2SIM_MAP = "dust2"
if ($nodes.Count) {
    python native/bake_smoke.py .cache/new-dust2 --nodes @nodes --server D:/cs2/game
    # 在装有 cs2parser 3.1.1 的工作目录运行打包命令
    $demos = @((Get-ChildItem .cache/new-dust2/*.dem).FullName)
    node native/bake_smoke.mjs .cache/added.smk @demos
    python tools/maps/append_smoke.py .cache/dust2.json .cache/added.smk .cache/de_dust2.smk
}
```

核对合并后的体积包和候选表后再一起更新。保留 `tools/maps/dust2_smoke_anchors.json` 中的历史落点。将新路线和体积包装到对应地图后，执行 `python tools/maps/group_utility.py dust2 .cache/dust2-grouped.json`。Inferno 使用参数 `inferno` 和独立的输出文件。确认生成表只增删或修改了 `variant_of` 字段，再替换相应地图的 `*_throws.json`。`tools/maps/utility_pins.json` 保存默认展示的旧名和指定战术。执行以下测试核对可达性、起手与取消、实际生效、回放和烟雾体积。

```powershell
python setup.py build_ext --inplace
python -m unittest discover -s tests
python -m unittest discover -s native
```

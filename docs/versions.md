# 版本怎么读

| 看到的值 | 含义 |
| --- | --- |
| `CS2Sim 2.3.0.dev2` | 声音系统按 CS2 客户端 2000955 的配置校准。枪声按实际武器区分，脚步与起拆声分别计算听距。Standard 和 Pro 共用[听声规则](protocol.md#枪声与脚步)。 |
| `CS2Sim 2.3.0.dev1` | 统一开发版。沙二与炼狱小镇共用裁判和脚本接口。季军赛存档仍用赛事当时的裁判。[版本说明](inferno.md) |
| `CS2Sim 2.2.0`、`rules_revision: "2.2.0"` | 沙二采用 140 条预制投掷和近距离直投。起手与离手都检查真实位置。旧脚本仍可提交节点，超出新规则的请求会失效。[迁移说明](utility.md) |
| `CS2Sim 2.1.3`、`rules_revision: "2.1.3"` | 修正仰射时胸部挡住全部头部弹道的问题。Standard 和 Pro 在原有头部权重内分配多个瞄点，沿实际弹道判定伤害。 |
| `CS2Sim 2.1.2`、`rules_revision: "2.1.2"` | 目视射击按七个部位检查掩体。只露头时保留原有爆头机会，取消被挡住的身体命中。穿人沿同一条弹道逐人结算。Standard 与 Pro 同步生效。 |
| `CS2Sim 2.1.1`、`rules_revision: "2.1.1"` | Standard 和 Pro 支持感知脚下的火区并记住已接触的火区，按类型反馈上一拍实际损失的血量，每拍提供存活队友的当前血量。旧脚本中依赖 `teammates[].hp` 的分支可能开始生效。 |
| `CS2Sim 2.1.0`、`rules_revision: "2.1.0"` | 默认 Standard 沿用每局重置。Pro 在回放头标记 `match.mode="pro"`，每名选手独立保留当图笔记。两种模式都可选 MR3 加时。 |
| `CS2Sim 2.0.4`、`rules_revision: "2.0.4"` | 每拍新增全场击杀提示和存活队友朝向。双方十席都能接收击杀提示，阵亡后仍可读取。 |
| `CS2Sim 2.0.3`、`rules_revision: "2.0.3"` | 警家直接去 A 点默认走 A 坡，去 A 小仍可连续跳箱。沿用 2.0.2 的导航与实测轨迹。 |
| `CS2Sim 2.0.2`、`rules_revision: "2.0.2"` | Dust II 恢复从警家经箱子连续跳上 A 小的路线。旧脚本可直接寻路，新录像记录四段跳跃，历史导航文件保留。 |
| `CS2Sim 2.0.1`、`rules_revision: "2.0.1"` | 起拆位置保留 4 秒。隔烟听声射击每发按距离判定一次，命中率从 25% 线性降到 5%。旧回放保留原版本。 |
| `CS2Sim 2.0.0`、`rules_revision: "2.0.0"` | 公开包仅含 Dust II，沿用 1.5.1 的对战规则。地图通过适配器加载，保留旧脚本入口、节点编号和 `seat-v1` 协议。 |
| `Dust2Sim 1.5.1`、Git 标签 `v1.5.1`、`rules_revision: "1.5.1"` | 仅更新 AK-47 和 M4A4 的逐发命中模型。使用科隆 Major 2026 的 [21 场训练录像](rifle-sources.json)，另用 7 场验证、14 场复验。脚本和地图数据可沿用，同一种子重赛时击杀和比分可能改变。 |
| `Dust2Sim 1.5.0`、Git 标签 `v1.5.0`、`rules_revision: "1.5.0"` | 沙二新增[掉枪、捡枪和局后行动](protocol.md#掉枪捡枪和局后行动)。局后继续 5 秒，首次拔出捡来的枪需要 1 秒。回放记录枪型和判胜拍。 |
| `Dust2Sim 1.4.0`、`rules_revision: "1.4.0"` | 在 1.5.0 一并发布。支持[阵亡后收发队内广播](protocol.md#阵亡后如何报点)。选手可以继续指挥，阵亡角色无法行动，也看不到或听不到新的局部信息。旧脚本可以继续使用。 |
| `Dust2Sim 1.3.0`、Git 标签 `v1.3.0`、`rules_revision: "1.3.0"` | 新增[310 个落点的实测烟雾体积](smoke-volumes.md)、AWP 提前架枪修正与切刀跑。修复多人争抢 Xbox 落点和多烟 DEM 起爆偏移。沿用原地图和选手接口，重跑旧比赛可能改变赛果。 |
| `Dust2Sim 1.2.1`、Git 标签 `v1.2.1`、`rules_revision: "1.2.1"` | 增加副武器 Desert Eagle，支持购买、交接、保枪和原生 DEM。沿用 1.2.0 的地图。 |
| `Dust2Sim 1.2.0`、Git 标签 `v1.2.0`、`rules_revision: "1.2.0"` | [裁判改为 C++ 扩展](../cpp/README.md)，保留 Python 选手接口。修复 Xbox 等跳跃在落点被队友挡住时的轨迹越界。烟雾仍能遮住来闪提示，爆闪只受实体遮挡、距离和朝向影响。 |
| `Dust2Sim 1.1.7`、Git 标签 `v1.1.7`、`rules_revision: "1.1.7"` | 中门与 A 小可以经 Xbox 双向通行，新增箱顶目标 `xbox`。烟雾完全挡住视线时，拆包声仍提供原始位置，听声盲射的单发命中率最高为 1%。仅凭声音获得的接触显示零暴露。新录制的 DEM 改进了小角度转头和闪光弹的显示。 |
| `Dust2Sim 1.1.6`、`rules_revision: "1.1.6"` | 标准投掷按区域、道具和落点查表。新增首拍 `board.utility.lineups` 和每拍 `me.lineups`。回放按每颗道具的 `travel_ticks` 还原飞行时间，旧回放保留原计时。 |
| `Dust2Sim 1.1.5`、Git 标签 `v1.1.5`、`rules_revision: "1.1.5"` | 目视接触增加单目标定位计时和跟踪历史。装备状态按各席位的游戏内动作时间独立恢复。沿用 1.1.4 的烟幕判定、地图和脚本接口。 |
| `Dust2Sim 1.1.4`、[提交 ece5e10](https://github.com/lshhhhhhh/Dust2Sim/commit/ece5e108840f202a1f2721a2767d6188d1dc74fa)、`rules_revision: "1.1.4"` | CT 单人拆包。16:9 水平视野约 106.26°，近距离移步衔接预瞄。烟幕按时间、观察高度和身体采样点判断。新增回放字段 `smoke_eye_radii`，保留 `rules_version: 21`。 |
| `Dust2Sim 1.1.3`、Git 标签 `v1.1.3`、`rules_revision: "1.1.3"` | 移除手动开镜指令、开镜限速和旧版 AWP 架点额外加成。目视对手使用现有的职业 AWP 模型。DEM 按录像时间线控制原生开关镜。 |
| `Dust2Sim 1.1.2`、Git 标签 `v1.1.2` | 回放新增逐拍及逐发开镜记录，修复原生观战开镜和部分跳跃轨迹，增加带核对报告的预览。比赛判定不变，沿用 `rules_revision: "1.1.1"`。 |
| `Dust2Sim 1.1.1`、Git 标签 `v1.1.1`、`rules_revision: "1.1.1"` | B 窗支持双向通行，新增入口 `window` 和 25 毫秒移动轨迹。回放沿用 `rules_version: 21` 的结构，具体版本见 `rules_revision`。 |
| `Dust2Sim 1.0.0`、Git 标签 `v1.0.0` | 首次公开发行的裁判与原生 DEM 工具版本。见 [release.json](../release.json)。 |
| `rules_version: 21`、`rules_revision: "21-rc7-team-buy"` | 本版裁判写入每局回放头的原始标识。识别旧比赛优先看完整的 revision。 |
| `Dust2Sim-v21-rc7-team-buy.zip` | 比赛原先使用的内部发布包。SHA-256 见 release.json。1.0.0 沿用它的移动、掩体、经济、队内发枪与胜负结算。 |
| `rules_revision: "21-rc8-he-economy"`（1.1.0-dev.1） | 1.0.0 之后的第一版规则修订。手雷伤害、半径和护甲，以及失败奖金、回合奖金改为 CS2 实测值。其余规则不变。 |
| `rules_revision: "21-rc9-flash"`（1.1.0-dev.2） | 在 21-rc8 上把闪光改为 CS2 实测：效果随距离和视线偏角变化，全白为效果减 3.25 秒，生效范围约 3,000 游戏单位，最大投距 250 雷达单位。 |
| `rules_revision: "21-rc10-bullets-helmet"`（1.1.0-dev.3） | 子弹伤害改为 CS2 逐发计算（游戏文件中的基础伤害、爆头倍率、护甲比、距离衰减，T/CT 分开；部位倍率；护甲规则），新增甲加头盔购买项。 |
| `rules_revision: "21-rc11-prices-magazines"`（1.1.0-dev.4） | 枪和火按 CS2 分阵营定价，弹匣和备弹改为 CS2 数值。 |
| `rules_revision: "21-rc12-pro-aim"`（1.1.0-dev.5） | 看得见目标时的每发命中率改用职业 Dust II 录像拟合的七枪模型（`pro_aim.py`、`pro_aim_models.json`）。 |
| `2000950`、`2000952` | 地图输入所属的 CS2 build 和本版实测的录制专服 build。 |

此前 v16、v17、v18 和 v21 的其他候选版都是各自独立的历史规则。已赛结果仍按当时的裁判解释。今后公开发行由 Git 标签定位源码，回放头标识实际采用的规则；同名源码和不同比赛用图可通过地图校验清单区分。

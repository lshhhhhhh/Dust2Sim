# 远古遗迹 · 日间 de_ancient

可选的实验地图包，面向本地 5v5 模拟和 JSON 回放。地图数据按 CS2 2000955 采集，接入时使用 [CS2Sim 2.5.1](https://github.com/lshhhhhhh/Dust2Sim/commit/3387af918be1c617942d5a1f73d37963c1960319) 的裁判。默认地图仍为 Dust II。无需启动游戏、安装服务器或导入另外两张图。

## 从干净目录开始

在 Windows x64 上使用 CPython 3.12 和支持 C++17 的 Visual Studio C++ 生成工具及 Windows SDK。在仓库根目录执行。

~~~powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
.\.venv\Scripts\python.exe tools/import_ancient.py --download
.\.venv\Scripts\python.exe tools/import_ancient.py --check
.\.venv\Scripts\python.exe tests/test_ancient.py
.\.venv\Scripts\python.exe cs2sim.py scrim --map ancient --strict --pro --seed 100 --replay out/ancient.json
~~~

使用默认十份 Easy Bot。也可以使用 `--map de_ancient`。标准模式去掉 `--pro`。只打一个回合时加 `--rounds 1`。用自编脚本参赛时，在 `--lineup` 后依次传入先攻方五份、先守方五份可信脚本的路径。不同地图另开进程。

首次导入从[贡献者的 Release](https://github.com/nibushiyigeren123-bot/Dust2Sim/releases/tag/ancient-2000955-r1) 获取 [Ancient-2000955-tables.zip](https://github.com/nibushiyigeren123-bot/Dust2Sim/releases/download/ancient-2000955-r1/Ancient-2000955-tables.zip)，从 AWPy 获取 [geometry.zip](https://github.com/pnxenopoulos/awpy-data/releases/download/2000952/geometry.zip)。已备好两份压缩包和 Python 环境时，可以离线导入。

~~~powershell
.\.venv\Scripts\python.exe tools/import_ancient.py --archives .\Ancient-2000955-tables.zip .\geometry.zip
~~~

导入器只读取 [13 个指定文件](../tools/ancient-files.json)，按长度和 SHA-256 核验，网格只取日间版。若遇到不匹配的现有目录，会报错并保留原文件。请先备份已有地图和烟体，再在新目录中复测。投掷目录随源代码版本交付。

## 修改与复测

| 位置 | 用途 |
| --- | --- |
| [注册表](../map_catalog.py) 和 [Ancient 适配器](../ancient_pack.py) | 延迟加载，沿用每个裁判进程一张地图的约定 |
| `ancient/navigation.json` 和 `ancient/locations.json` | 6,978 个节点，50,175 条有向边。A 点 913，B 点 393，双方各 5 个出生位，15 个入口 |
| `ancient/*.bin.gz` | 视线、暴露、射线余量、地面高度、坡面、C4 伤害 |
| `smoke_data/de_ancient.smk` | 6,413 个非空烟体记录，覆盖全部 49 个不同的预制烟目标 |
| [投掷表](../ancient_throws.json) | 50 烟、39 闪、31 雷、30 火，合计 150 条路线、1,161 个路线与出手点组合 |
| [地图接口](map-packs.md) 和 [火区测量](fire-cells.md) | 图数据、世界坐标、选手接口和火区时钟 |

`tools/import_ancient.py --check` 只校验安装表。改动投掷表后，执行以下单图核验。该命令会检查路线和烟体，在标准、Pro 两种模式下分别比较快速与严格模式的比分和逐帧哈希。成功后输出一份 JSON。准备好另外两张图后，可以继续做三图回归。

~~~powershell
.\.venv\Scripts\python.exe tools/verify_maps.py ancient
.\.venv\Scripts\python.exe tools/verify_maps.py --with-ancient
~~~

无参数的 `tools/verify_maps.py` 仍只要求安装 Dust II 和 Inferno。安装表换版时，需同时更新归档和文件清单，保持导航编号与所有按节点索引的表一致。发布前请从全新目录做一次离线导入和十席复跑。

## 与原测试版的差别

[原 2.3.0 完整模拟器源码与数据包](https://github.com/nibushiyigeren123-bot/Dust2Sim/releases/download/ancient-2000955-r1/CS2Sim-2.3.0-Ancient-2000955.zip) 保留原版的 151 条路线及安装说明，独立下载网格。旧版按节点处理火区，不可混用两版的引擎与投掷表。

新版本用 [bake_fire.py](../tools/maps/bake_fire.py) 生成逐点起火时刻。先把投射物、起火事件和火区实体按所属实体及刻度关联，再读取各点首次出现的时间。

- 19 条来自 6 场录像。对照投出刻、初始位置、起火刻和所有者，读取投出一方实际火点。另一方沿用空间分布，扩散时刻由同阵营长到 16 个火点的记录按顺位取中位数估计。T 有 308 个样本，CT 有 299 个样本。
- 另 12 条来自本地专服。两方分别实测飞行与火点，更新轨迹后按落点附近 40 个游戏单位、垂直差 −6 至 32、落点到参考站位可见的条件复核。保留符合条件的原目标。两个目标调整为 `FIRE_1958_6328` 和 `FIRE_4228_4886`，原目标分别为 1307 和 2497。`B_FIRE_5402_2307` 的原模型与实测起火点相差约 388 个游戏单位，找不到合规参考点，新版排除这一条。
- 仓库内保留了其余 120 条非燃烧路线的原始字段。可用 `lineups()`、`league.throw_solution` 和 `utility_lineups.burn_pattern` 在相同地图进程里检查数据。

## 已知限制

导航采用站姿图，没有发布跳跃边，少数点位可能停滞。烟体节点 2877 没有非空样本，使用现有回退逻辑。测试使用日间 2000955，原作者的专服测量基准为 2000952。旧版 73 项对照中 63 项相符、10 项有差异，包含移动、C4 近墙、烟体、专服进程退出和原生重演。详见旧版压缩包内 `ANCIENT-VALIDATION.md`。本次没有改动共享裁判或接入新版专服 DEM 录制流程。跨模式逐帧一致只验证模拟器内部的一致性。

## 数据来源与署名

- [CS2Sim / Dust2Sim](https://github.com/lshhhhhhh/Dust2Sim) 的模拟器代码和十人调度器分别保留仓库根目录的 `LICENSE` 和 `upstream/LICENSE`。
- [blanchon 的 OpenCS2 Dataset Demo](https://huggingface.co/datasets/blanchon/opencs2_dataset_demo) 数据卡标注 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。选用比赛 2392212、2392290、2392487、2392683、2393041、2393042。提取投掷物的时间和坐标，去重、筛选、简化轨迹，关联导航站位，去除选手身份。表内的 `demo` 为原始录像 SHA-256 前 16 位。未分发赛事录像、选手资料或第三方数据集原文件。再利用请保留署名及变更说明，并核对赛事来源的适用条款。
- 从 [AWPy 2000952](https://github.com/pnxenopoulos/awpy-data/releases/tag/2000952) 单独获取日间地图的碰撞网格。网格文件 SHA-256 为 `991bd47e39c47ab07c74bd64fd76103c90cc569acce2ecda6b6adfe3064e3d02`。模拟导航、地形、视线、C4 和烟体表针对日间 2000955 制作。没有附带 CS2 安装程序、VPK、原始 NAV、第三方网格、插件或 DEM。游戏资源权利归各自权利人。

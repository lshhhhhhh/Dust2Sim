# 在 CS2Sim 中使用 Inferno

从 `2.3.0.dev1` 起，Dust II 和 Inferno 使用同一套编译模块、脚本接口和比赛流程。每个进程加载一张地图。地图包提供导航和跳跃路线、碰撞和可见性数据、出生点、包点、投掷位置、飞行轨迹和烟雾采样。武器、掩体、听声扫射、投掷校验、经济和 Pro 记忆都由同一套代码处理。

## 运行一场练习赛

在仓库根目录安装 [Python 环境和裁判](../README.md) 后，执行以下命令。请在已激活的虚拟环境中操作。开发版需要从对应源码编译扩展。

```powershell
python tools/import_inferno.py --download
python cs2sim.py scrim --map inferno --pro --strict --rounds 1 --seed 100 --replay out/inferno.json
```

已有季军赛的地图压缩包时，可以用 `python tools/import_inferno.py Bronze-Inferno-data.zip` 离线安装。安装器只读取并校验 13 个地图文件。开发版的烟雾体积和投掷表随源码提供。直接把整份旧压缩包解到仓库根目录会覆盖新版烟雾文件。

省略地图参数且未设置地图环境变量时，默认加载 Dust II。原有脚本仍可导入 `map_dust2`。地图名取自首拍的 `board.map`，节点和路线以当前地图为准。默认演示使用 `easy_bot.py`。

## 草车上二楼

从 A 小或大坑附近前往二楼时，脚本可以直接移动到 `board.entrances.balcony`。寻路会比较草车和锅炉房的距离。走草车时，选手依次跳到车旁的木桶、车头和阳台外沿，再越过栏杆。只想上草车架枪时，可以把目标设为 `board.entrances.hay_cart`。

读取导航时请使用首拍的 `board.navigation`。安装器和裁判会根据原地图生成 `inferno/navigation-inferno-hay.json`，旧版 `inferno/navigation-inferno.json` 保留给历史录像使用。

## 投掷路线

首拍读取 `board.utility.lineups`，到位后从 `me.lineups` 确认能否出手。2.4.4 的 97 条路线均保留。新一轮从 66 份职业录像中提取 33,878 条配对记录，30,655 条通过初筛。[两张图的投掷校验规则](utility.md)相同。

首拍只展示 457 条推荐投法，另外 645 条按站位提供。可通过 [同一战术的不同投法](utility.md#同一战术的不同投法) 查询其他选择。下表统计包括备选在内的所有轨迹。

| 数据 | Inferno | Dust II |
| --- | ---: | ---: |
| 烟雾弹 | 250 | 274 |
| 闪光弹 | 380 | 522 |
| 燃烧弹 | 205 | 269 |
| 手雷 | 267 | 245 |

Inferno 的 1,102 条轨迹中，1,067 条取自职业赛录像，7 条燃烧弹轨迹来自 CS2 专服复投，另 28 条由出手位、落点和碰撞网格计算，包括石板闪的地面反弹。表里用 `demo` 或 `model` 标明来源。205 颗预制火都附有[火点与扩散时间](fire-cells.md)。`B_FIRST_FIRE` 是一二箱连烧火，`B_SECOND_FIRE` 是二箱后火。

使用相同的本地录像和离线分析依赖时，可以重建候选表。两个地图的提取目录请分开。

```powershell
$demos = Get-ChildItem .\demos\inferno\*.dem
python tools/maps/extract_utility.py --map inferno .cache/inferno-throws $demos.FullName
python tools/maps/expand_utility.py inferno .cache/inferno-throws .cache/fire-demos .cache/inferno-measured.json
```

## 升级前检查

两张图都安装好后运行 `python tools/verify_maps.py`。脚本先校验地图数据，在两个独立进程中核对引擎文件和共用规则，再对每张图的 Standard 与 Pro 各打两局，比对快速模式与独立进程模式的逐帧结果，并运行裁判和回放测试。任一地图缺失都会报错。

[季军赛 Pro06 存档](https://github.com/lshhhhhhh/Dust2Sim/releases/tag/bronze-inferno-pro06)保留比赛当时的 `2.0.4.dev5`。要核对原赛果，请在单独目录使用存档所带的裁判、脚本和地图包。统一版包含赛后的规则改动，同一份脚本在统一版上可能产生不同结果。

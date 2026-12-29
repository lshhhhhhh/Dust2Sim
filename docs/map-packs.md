# CS2Sim 2.0 地图接口

## 用现有脚本比赛

默认地图是 Dust II。以下两种调用都可以使用原来的十份 Python 脚本。

```powershell
python cs2sim.py scrim --map dust2 --lineup @lineup --rounds 1 --seed 100 --replay out/new.json
python dust2sim.py scrim --lineup @lineup --rounds 1 --seed 100 --replay out/legacy.json
```

`dust_league.py`、`runner.match`、`runner.regulation`、`decide(obs, memory)` 继续可用。Windows 扩展包仍叫 `dust2sim-engine`，请将源码和扩展一起升级到同一版本。已有沙二地图目录可以复用。

## 选择地图

每个裁判进程只装载一张地图。命令行 `--map` 优先，其次是 `CS2SIM_MAP` 和旧变量 `DUST2SIM_MAP`。支持 `dust2` 和 `inferno`，并可选装[远古遗迹实验包](ancient.md)（`ancient`）。三者均可添加 `de_` 前缀。安装地图包见[沙二](map-data.md)和[炼狱小镇](inferno.md)。`--strict` 启动的十个选手进程会继承主裁判选中的地图。

在 Python 中，先选择地图，再导入会读取地图的模块。

```python
import cs2sim

cs2sim.select_map("dust2")
import cs2_map as arena
from runner import regulation

print(arena.MAP_NAME, arena.SITES, arena.ENTRANCES)
```

`map_dust2` 与 `cs2_map` 共用导航节点、可见性表和寻路缓存。地图包可以在 `narrow_climbs` 中按起跳顺序声明一次只适合一人通过的连续跳点。寻路在该通道的最后一跳计入整组跳跃的排队余量，不改变物理轨迹。旧脚本可以继续使用 `XBOX`、`B_WINDOW` 和 `MID_DOORS`。跨图脚本应从首拍 `board` 或 `arena.ENTRANCES` 读取当前地图的点位。写死的沙二节点编号只适用于沙二。

切换地图请启动新进程。C++ 扩展在导入时保存图、碰撞和烟雾数据的引用。切图时另起进程可以避免一局读取另一张图的缓存。多张地图可以并行运行。

## 增加地图

1. 以 [dust2_pack.py](../dust2_pack.py) 为例，实现 [MapPack](../map_catalog.py)。为这张图指定地图标识、地图数据版本、碰撞体版本、坐标原点、必需资源和默认示范脚本。
2. `load_graph` 提供节点、边、步行目标、跳跃轨迹和需要实时计算视野的扩展节点。`export_graph` 返回回放读取的导航文件名。移动采样间隔为 25 毫秒，裁判每 200 毫秒收一次指令。每格相当于 4.4 个游戏单位，雷达贴图使用独立的显示变换。
3. `locations` 提供两个包点、每方五个出生点、防守点、入口和烟雾目标。`lineups()` 返回按名称索引的地图投掷记录，每条记录含 `label, kind, anchor, sources, target, travel_ticks, track`。轨迹保留相对时间与三维世界坐标，格式见[投掷数据](utility.md)。投掷时机、装备、弹道裁决和观察格式由共用规则负责。
4. 准备同一版节点对应的碰撞网格、地面、可见性、射线余量、C4 伤害表和实测烟雾包。在 `map_catalog.py` 的 `_PACKS` 注册延迟加载的工厂。只安装当前地图的资源也应能独立跑完一局。
5. 在独立进程中做回归测试。检查回放头的 `map`、`build`、`navigation` 和 `rules_revision`。新地图若要录制 CS2 原生 DEM，还要在录像工具中验证对应的地图、摄像机和录像资源。

[对局行为对照](../cpp/README.md#行为对照)可以比较新旧裁判每一拍的选手观察、比赛结果和回放。

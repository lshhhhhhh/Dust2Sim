# 准备本地地图数据

## 直接安装

在仓库根目录执行一次以下命令，即可离线运行模拟赛。

```powershell
.venv\Scripts\python tools/import_map.py --download
```

安装器从 Dust2Sim 发布页读取 10 张预计算表，从 AWPy 的几何数据包读取 `de_dust2.mesh`。它在临时目录中逐个检查 SHA-256，全部通过后一次性安装到 `dust2/`。已有地图时，重复执行会复用本地文件。[11 项文件清单](../tools/map-files.json)

1.3.0 的[烟雾数据](smoke-volumes.md)随源码放在 `smoke_data/de_dust2.smk`。升级时要同步更新源码和裁判扩展，已安装的地图可复用。

裁判继续使用原始的 11 个输入文件。基础图 `navigation.json` 的哈希还用于验证斜坡和侧移数据。安装器根据 [B 窗、Xbox 和警家箱子的通行数据](../window_route.py) 生成三份导航图。1.1.1 至 1.1.6 版回放使用 `dust2/navigation-1.1.1.json`，1.1.7 至 2.0.1 使用含 Xbox 路线的 `dust2/navigation-1.1.7.json`。2.0.2 起使用含警家跳箱的 `dust2/navigation-2.0.2.json`。从旧版升级时，首次开局也会生成当前版本的导航图。只读环境请在设为只读前运行安装命令。脚本从回合头的 `navigation` 字段获取实际使用的文件名。

如果自动下载受阻，可以手动下载 [Dust2Sim 模拟器数据表](https://github.com/lshhhhhhh/Dust2Sim/releases/download/v1.0.0/Dust2Sim-1.0.0-tables.zip) 和 [AWPy geometry.zip](https://github.com/pnxenopoulos/awpy-data/releases/download/2000950/geometry.zip)。把两个 ZIP 放在仓库根目录，直接运行以下命令。

```powershell
.venv\Scripts\python tools/import_map.py --archives Dust2Sim-1.0.0-tables.zip geometry.zip
```

## 已有兼容的 Dust2Sim 参赛包

```powershell
.venv\Scripts\python tools/import_map.py "路径\参赛包.zip"
```

导入器只读取清单列出的地图文件。

## 从原始输入构建

1. 从指定地图版本的 `navs.zip`、`geometry.zip` 和 `map_data.json` 准备 `de_dust2.nav`、`de_dust2.mesh`、`map_data.json`，放入同一个本地目录，例如 `input/`。[AWPy 地图数据 build 2000950](https://github.com/pnxenopoulos/awpy-data/releases/tag/2000950)
2. 用 Source 2 Viewer 打开本地 CS2 的 Dust II 地图 VPK，把地图内的 `baked_bomb_damage.vdata_c` 导出为文本 KV3 `input/baked_bomb_damage.vdata`。构建器读取其中的游戏伤害采样。[Source 2 Viewer](https://valveresourceformat.github.io/)
3. 按[专服准备步骤](native-replay.md)配置 build 2000952，安装构建依赖。使用 Python 3.12 x64，在一个还没有 `dust2/` 的检出目录运行下面的命令。

```powershell
.venv\Scripts\python -m pip install -r tools/requirements-map.txt
.venv\Scripts\python tools/build_map.py input input/baked_bomb_damage.vdata
```

已有隔离专服时可追加 `--server "路径\game"`。构建分为导航与视线计算、游戏内角色碰撞扫描、侧移与斜坡采样、C4 数值表转换。游戏服务器只在本机运行。构建日志在 `.cache/`，生成的 `dust2/` 用于同版本的后续对局。

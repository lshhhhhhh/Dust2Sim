# 准备本地地图数据

裁判读取仓库根部 `dust2/` 的 11 个文件。比赛运行需要导航、碰撞与数值表，雷达图片只用于节目美术。游戏资源、第三方二进制和赛事私有参赛包由使用者自行提供。

## 已有兼容的 Dust2Sim 参赛包

```powershell
.venv\Scripts\python tools/import_map.py "路径\Dust2Sim-v21-rc7-team-buy.zip"
```

导入器只读取清单列出的地图文件，逐项检查 SHA-256，全部通过后一次性安装。它不会执行包里的选手或教练代码。[11 项文件清单](../tools/map-files.json)

## 从原始输入构建

1. 从指定地图版本的 `navs.zip`、`geometry.zip` 和 `map_data.json` 准备 `de_dust2.nav`、`de_dust2.mesh`、`map_data.json`，放入同一个本地目录，例如 `input/`。[AWPy 地图数据 build 2000950](https://github.com/pnxenopoulos/awpy-data/releases/tag/2000950)
2. 用 Source 2 Viewer 打开本地 CS2 的 Dust II 地图 VPK，把地图内的 `baked_bomb_damage.vdata_c` 导出为文本 KV3 `input/baked_bomb_damage.vdata`。构建器读取其中的游戏伤害采样。[Source 2 Viewer](https://valveresourceformat.github.io/)
3. 按[专服准备步骤](native-replay.md)配置 build 2000952，安装构建依赖。使用 Python 3.12 x64，在一个还没有 `dust2/` 的检出目录运行下面的命令。

```powershell
.venv\Scripts\python -m pip install -r tools/requirements-map.txt
.venv\Scripts\python tools/build_map.py input input/baked_bomb_damage.vdata
```

已有隔离专服时可追加 `--server "路径\game"`。构建分为导航与视线计算、游戏内角色碰撞扫描、侧移与斜坡采样、C4 数值表转换。游戏服务器只在本机运行。构建日志在 `.cache/`，生成的 `dust2/` 用于同版本的后续对局。

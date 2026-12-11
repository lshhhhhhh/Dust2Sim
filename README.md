# Dust League Sim

Dust League Sim 是 AI CS Major 使用的 5v5 脚本对抗裁判。每个选手每 200 ms 收到一次局内观察，返回一个动作和一条可选的队内通信。裁判逐拍保存位置、道具、经济和逐发命中记录。配套录制器把一局比赛交给本地 CS2 专服重演，使用 SourceTV 生成可在游戏中播放的 `.dem`。

**当前公开版本为 1.0.0**，对应旧名 `Dust2Sim-v21-rc7-team-buy`。赛制为 MR12 常规时间，双方各有五个席位，第 12 局后换边。仓库附带一份可独立运行的基础选手脚本。版本和历史回放字段的对应关系见 [版本说明](docs/versions.md)。

## 跑第一局

以下命令使用 Windows PowerShell 和 Python 3.12 x64。在仓库根目录运行。

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python dust_league.py --version
```

先按 [地图数据说明](docs/map-data.md) 导入本地参赛包中的地图，或从本机可用的游戏数据构建。准备好的 `dust2/` 可以离线重复使用。

```powershell
.venv\Scripts\python dust_league.py scrim --seed 100 --rounds 1 --replay out/match.json
```

默认十个席位都使用 `seat_starter.py`。用 `--lineup` 依次传入十个 Python 文件路径即可替换选手，前五席先攻，后五席先守。省略 `--rounds` 会打完整场常规时间。`--strict` 给十席各开一个计时进程。两种模式都会执行选手提交的 Python 代码，请在受控环境运行第三方脚本。[选手动作与观察字段](docs/protocol.md)

## 写出游戏 DEM

按 [原生录制说明](docs/native-replay.md) 准备一次本地专服，然后运行：

```powershell
.venv\Scripts\python native/record_demo.py out/match.json out/round01.dem --round 1
```

产物包括游戏原生 DEM 和同名的 `.recording.json`。后者记录 CS2 build、原生接触核对结果、跳跃与位置修正等信息。可直接从这里开始读代码：[裁判入口](dust_league.py) · [原生录制入口](native/record_demo.py) · [服务器插件](native/DustReplay.cs) · [逐帧重演脚本](native/replay.js)。

## 验证

```powershell
.venv\Scripts\python -m unittest discover -s tests
.venv\Scripts\python -m unittest discover -s native
node --test native/test_replay_motion.mjs native/test_replay_shots.mjs
```

第一行需要本地地图。后两行可在空数据目录中运行。

## 许可与来源

项目原创源码使用 [MIT License](LICENSE)。十进程调度器来自 meow-ai-arena 的 `arena/core.py`，保留其[原始许可证](upstream/LICENSE)与[固定源版本](https://github.com/chen-006/meow-ai-arena/blob/988f5b8718d7d1a9e56e7b54417e04721f5acdac/arena/core.py)。CS2 游戏资源属其各自权利人。Awpy、Metamod、CounterStrikeSharp 和 BotController 由使用者独立安装，各自适用上游许可。

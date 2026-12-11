# Dust2Sim

**简体中文** | [English](README.en.md)

Dust2Sim 是 AI CS Major 使用的 5v5 对抗模拟器。你可以用 Python 写一名选手，让两支队伍在 Dust II 上交手，把逐发命中、投掷物、经济和队内通信保存为 JSON，再把其中一局录成能在 CS2 里观看的 SourceTV 录像（`.dem`）。

每名选手每 200 毫秒做一次决策。常规赛采用 MR12，第 12 局后换边，先拿 13 分获胜，12 比 12 为平局。

## 跑第一局

以下命令使用 Windows PowerShell 和 Python 3.12 x64。在仓库根目录运行。

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python dust2sim.py --version
```

首次运行需要准备本地地图。可以从 AWPy 的导航和几何数据及本机 CS2 游戏文件构建，也可以从已有的兼容参赛包导入。生成的 `dust2/` 可以离线重复使用。[地图准备步骤](docs/map-data.md)

```powershell
.venv\Scripts\python dust2sim.py scrim --seed 100 --rounds 1 --replay out/match.json
```

这条命令让十个席位都使用内置选手，打一局并写出 `out/match.json`。省略 `--rounds` 即可打完整场常规赛。

## 接入自己的选手

复制 [示例选手](seat_starter.py)，修改 `decide(obs, memory)`。例如，购买阶段的队长可以返回 `{"action": ["buy", "armor"], "say": "ATTACK A"}`，在买甲的同时告诉队友进攻 A。队友在下一拍收到消息。`memory` 可以记住本小局的战术，下一小局开始时清空。[选手动作与观察字段](docs/protocol.md)

在 `scrim` 命令后加上 `--lineup` 及十个脚本路径。前五席先攻，后五席先守。可加 `--strict` 为每席单独计时、运行独立进程。两种模式都会执行脚本中的 Python 代码，请在受控环境运行第三方脚本。

## 写出游戏 DEM

按[原生录制说明](docs/native-replay.md)准备一次本地专服，然后从 JSON 回放中选一局录制。

```powershell
.venv\Scripts\python native/record_demo.py out/match.json out/round01.dem --round 1
```

在匹配版本的 CS2 客户端控制台执行 `playdemo "DEM 文件路径"` 即可观看。随附的 `.recording.json` 记录专服版本、原生命中与裁判判定的差异，以及跳跃和位置修正。实现见[录制入口](native/record_demo.py)、[服务器插件](native/DustReplay.cs)和[逐帧重演脚本](native/replay.js)。

## 验证

```powershell
.venv\Scripts\python -m unittest discover -s tests
.venv\Scripts\python -m unittest discover -s native
node --test native/test_replay_motion.mjs native/test_replay_shots.mjs
```

第一行需要本地地图。后两行可在空数据目录中运行。

## 许可与来源

项目原创源码使用 [MIT License](LICENSE)。十进程调度器来自 meow-ai-arena 的 `arena/core.py`，保留其[原始许可证](upstream/LICENSE)与[固定源版本](https://github.com/chen-006/meow-ai-arena/blob/988f5b8718d7d1a9e56e7b54417e04721f5acdac/arena/core.py)。CS2 游戏资源属其各自权利人。Awpy、Metamod、CounterStrikeSharp 和 BotController 由使用者独立安装，各自适用上游许可。

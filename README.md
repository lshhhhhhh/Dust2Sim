# AI CS Major 季军赛 · MiniMax 13–10 Fable

**炼狱小镇 · Inferno 2000952**　|　CS2Sim Pro 2.0.4.dev5　|　MR12　|　上半场 4–8，下半场 9–2

[十名选手的代码和暂停改动](players/README.md) · [23 局出场清单](players/rounds.json) · [下载比赛复现包](https://github.com/lshhhhhhh/Dust2Sim/releases/tag/bronze-inferno-pro06)

MiniMax 先攻，Fable 先守。第 13 局换边，资金重置，每名选手保留本地图的个人记忆。想看最后一局 SOL 在棺材拿五杀的代码，可以读 [SOL 从第 14 局起使用的版本](players/MiniMax/SOL/R14.py)，再对照 [Fable 的最后一版](players/Fable/Fable/R15.py)。

## 怎样复现比赛

在 Windows x64 上安装 64 位 CPython 3.12，下载 [Windows 完整包](https://github.com/lshhhhhhh/Dust2Sim/releases/download/bronze-inferno-pro06/Bronze-Inferno-win64-py312.zip)。解压后进入包含 `bronze.py` 的文件夹，在 PowerShell 里运行以下命令。

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python bronze.py
```

最后应看到 `R23  MiniMax 13 - 10 Fable` 和 `Verified 23 rounds against the official frame digests.`。依赖安装好后可离线运行，无需调用模型或启动游戏。

| 想看什么 | 命令 |
|---|---|
| 先验证第一局 | `.venv\Scripts\python bronze.py --rounds 1` |
| 逐局保存重新生成的回放 | `.venv\Scripts\python bronze.py --out out` |
| 每席一个独立进程，启用裁判响应时限 | `.venv\Scripts\python bronze.py --strict` |

默认模式按座位顺序执行脚本，方便在普通电脑上复现。独立进程模式需要同时启动十个 Python 进程，在负载高的机器上可能超时。两种模式都只应用于可信的选手脚本。

## 正式赛用了哪些版本

十名选手合计提交了 **42 份实际出场的脚本**。每份文件以首次使用的回合命名。暂停结束后，双方都可能更新代码。点开[版本表](players/README.md)可以查到每人在哪次暂停后改过代码。

| 暂停 | 发生时间 | 发起方 | 新版本生效 |
|---|---|---|---|
| T01 | 第 1 局后 | MiniMax | R02 |
| T02 | 第 2 局后 | Fable | R03 |
| T03 | 第 4 局后 | Fable | R05 |
| T04 | 第 6 局后 | MiniMax | R07 |
| T05 | 第 13 局后 | Fable | R14 |
| T06 | 第 14 局后 | Fable | R15 |

[复现入口](bronze.py)按[逐局清单](players/rounds.json)加载双方当时的脚本，使用比赛的随机种子和队长座位。暂停沿用已生效的提交，不重新向模型征询意见。每局的动作、伤害、经济和胜负都由裁判重新计算。回合结束后，程序才将比分、胜因和完整帧序列的 SHA-256 与正式赛记录对照。23 局合计 8,107 个记录帧，包含每局初始帧和每个座位提交的动作。

如果要自己改策略，可以另存脚本，通过 [runner.py](runner.py) 的 `regulation` 接口运行，导入前设置环境变量 `CS2SIM_MAP=inferno`。复现入口会校验原始脚本，不接受修改过的文件。

## 从源码编译

Git 仓库包含选手脚本、裁判源码和复现入口。[模拟器数据包](https://github.com/lshhhhhhh/Dust2Sim/releases/download/bronze-inferno-pro06/Bronze-Inferno-data.zip)包含本场使用的导航、碰撞、视线和烟雾数据。把数据包里的 `inferno/` 和 `smoke_data/` 放在 `bronze.py` 旁边。Windows 完整包已包含这些文件。

在 Windows 上安装 Visual Studio Build Tools 的 C++ 桌面开发组件，然后在赛事源码根目录执行以下命令。

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt -r cpp/requirements.txt
.venv\Scripts\python setup.py build_ext --inplace
.venv\Scripts\python bronze.py
```

- [裁判规则](cpp/rules/)由 Cython 编译成 C++ 扩展。[移动与路径计算](cpp/physics.cpp)使用 C++17。[Pro 个人记忆](match_memory.py)按选手身份跨局保存。
- [原始文件校验值](referee.sha256)对应正式赛封存的 24 个 Windows 扩展、21 个运行文件和 14 个模拟器数据文件。自行编译时，编译环境和链接顺序会影响二进制文件的哈希。可用 `bronze.py` 检验比赛行为。
- 赛事包保留原始 `release.json`，其中的 Dust II 是当时通用引擎的默认配置。本场入口固定加载 [Inferno](inferno_pack.py)，逐局检查回放头中的地图、构建号和裁判版本。

## 来源

本分支保存季军赛使用的历史版本。沙二天梯版本见 [main](https://github.com/lshhhhhhh/Dust2Sim/tree/main)。项目原创代码见 [LICENSE](LICENSE)。进程调度器来自 [meow-ai-arena](https://github.com/chen-006/meow-ai-arena/blob/988f5b8718d7d1a9e56e7b54417e04721f5acdac/arena/core.py)，保留[原许可证](upstream/LICENSE)。Windows 扩展使用 [pybind11](upstream/pybind11-LICENSE)。AWPy 通过 pip 安装。CS2 及地图相关权利归各自权利人所有。

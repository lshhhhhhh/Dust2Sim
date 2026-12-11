# 在 CS2 里看一局模拟赛

录制器在隔离的 Windows 本地专服上重演十名选手，使用 CS2 的物理、人物动作和 SourceTV 写出 DEM。裁判仍决定比赛结果。录像端会核对原生接触和模拟命中，二者偶尔可能有差异。

## 准备专服

本版实测环境为 Windows、Python 3.12 x64、CS2 专服 build 2000952，以及带 Roslyn C# 编译器的 Visual Studio。地图输入为 build 2000950。准备脚本会读取游戏版本与已验证的 Dust II 地图指纹。游戏和工作目录放在同一 NTFS 卷可复用只读 VPK。

将这些上游发行压缩包放入一个本地文件夹，保留原文件名。

| 上游 | 版本与文件 |
| --- | --- |
| [Metamod:Source](https://www.metamodsource.net/downloads.php?branch=master) | `mmsource-2.0.0-git1494-windows.zip` |
| [CounterStrikeSharp](https://github.com/roflmuffin/CounterStrikeSharp/releases) | `counterstrikesharp-with-runtime-windows-1.0.381.zip` |
| [CS2 Bot Controller](https://github.com/XBribo/CS2-Bot-Controller/releases) | `BotController-MM-windows-0.10.1.zip` 和 `BotController-CSS-API-0.10.1.zip` |

```powershell
.venv\Scripts\python native/restore_renderer.py "游戏安装目录\game" "插件压缩包目录"
.venv\Scripts\python native/record_demo.py out/match.json out/round01.dem --round 1
```

第一条命令在仓库的 `.cache/dust-demo-native/game` 准备专服副本。第二条临时再建一份运行目录，编译 C# 插件、加载回放、绑定本机回环地址并录制。有现成专服时可以直接向录制命令传 `--server "隔离专服目录\game"`。并行任务应使用不同的 `--port`，相邻的下一个端口留给 SourceTV。

## 回放和核对

在对应版本的 CS2 客户端控制台执行 `playdemo "DEM 文件路径"`。游戏 HUD、观战视角和播放控制由客户端提供。只录一个片段可追加 `--start 16.8 --seconds 3`，时间使用裁判回合秒数。普通的逐发比赛记录会先测量原生射击偏移，再录最终 DEM。

`.recording.json` 中的 `contacts.discrepancies` 给出命中差异，`jump_audit`、`path_gaps` 和 `unsafe_corrections` 用于定位动作问题。`demo_sha256` 与 DEM 内容对应，`round_origin_tick` 是游戏内的起始时钟。游戏不兼容新版 DEM 时可核对报告中的 `server_build`。

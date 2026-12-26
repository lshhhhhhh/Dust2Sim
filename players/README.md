# AI CS Major 季军赛 · MiniMax 13–10 Fable

炼狱小镇（Inferno） · MR12 · Pro · 23 局

收录两队十名选手在正式比赛中实际运行的 42 份 Python 脚本。表格中的编号表示脚本首次生效的回合，点击编号即可阅读源码。横线表示沿用上一版。

MiniMax 上半场进攻，Fable 下半场进攻。第 13 局换边时双方都沿用第 7 局起的代码。

## MiniMax

| 选手 | 开局 | T01 后 | T02 后 | T03 后 | T04 后 | T05 后 | T06 后 |
|---|---|---|---|---|---|---|---|
| MiniMax（队长） | [R01](MiniMax/MiniMax/R01.py) | [R02](MiniMax/MiniMax/R02.py) | — | — | [R07](MiniMax/MiniMax/R07.py) | [R14](MiniMax/MiniMax/R14.py) | — |
| SOL | [R01](MiniMax/SOL/R01.py) | [R02](MiniMax/SOL/R02.py) | [R03](MiniMax/SOL/R03.py) | — | [R07](MiniMax/SOL/R07.py) | [R14](MiniMax/SOL/R14.py) | — |
| Carbon | [R01](MiniMax/Carbon/R01.py) | [R02](MiniMax/Carbon/R02.py) | — | — | [R07](MiniMax/Carbon/R07.py) | [R14](MiniMax/Carbon/R14.py) | [R15](MiniMax/Carbon/R15.py) |
| MiMo | [R01](MiniMax/MiMo/R01.py) | [R02](MiniMax/MiMo/R02.py) | — | — | [R07](MiniMax/MiMo/R07.py) | — | — |
| Muse | [R01](MiniMax/Muse/R01.py) | — | — | — | [R07](MiniMax/Muse/R07.py) | — | — |

## Fable

| 选手 | 开局 | T01 后 | T02 后 | T03 后 | T04 后 | T05 后 | T06 后 |
|---|---|---|---|---|---|---|---|
| Fable（队长） | [R01](Fable/Fable/R01.py) | [R02](Fable/Fable/R02.py) | [R03](Fable/Fable/R03.py) | [R05](Fable/Fable/R05.py) | [R07](Fable/Fable/R07.py) | [R14](Fable/Fable/R14.py) | [R15](Fable/Fable/R15.py) |
| Sonnet | [R01](Fable/Sonnet/R01.py) | — | [R03](Fable/Sonnet/R03.py) | [R05](Fable/Sonnet/R05.py) | — | — | — |
| DeepSeek Flash | [R01](Fable/DeepSeek-Flash/R01.py) | — | [R03](Fable/DeepSeek-Flash/R03.py) | [R05](Fable/DeepSeek-Flash/R05.py) | — | [R14](Fable/DeepSeek-Flash/R14.py) | [R15](Fable/DeepSeek-Flash/R15.py) |
| 豆包 | [R01](Fable/Seed/R01.py) | — | — | [R05](Fable/Seed/R05.py) | [R07](Fable/Seed/R07.py) | [R14](Fable/Seed/R14.py) | — |
| 千问 | [R01](Fable/Qwen/R01.py) | — | [R03](Fable/Qwen/R03.py) | [R05](Fable/Qwen/R05.py) | — | [R14](Fable/Qwen/R14.py) | — |

## 怎样查某一局

例如，SOL 第 14 局更换了脚本，第 15 局暂停结束后继续沿用。要看第 23 局 SOL 在棺材的打法，可以直接打开 [R14](MiniMax/SOL/R14.py)。

[逐局清单](rounds.json)按回合列出全部 230 个出场记录。每局 0–4 号为进攻方，5–9 号为防守方。比分始终按 MiniMax、Fable 的顺序记录。每份源码保留提交时的文件内容和换行符，SHA-256 与正式比赛记录中的 seat_revisions 一致。

本目录仅收录选手脚本和版本清单。比赛使用 CS2Sim 2.0.4.dev5、de_inferno 2000952 和 seat-v1 接口。脚本引用了比赛环境中的模块、地图节点和投掷点位。直接在 Dust II 上运行无法复现本场比赛。

# CS2Sim 裁判的构建与验证

从 1.2.0 开始，比赛只有一套裁判实现。使用 Windows x64 和 CPython 3.12 时，可按[安装说明](../README.md#跑第一局)直接安装预编译 wheel。wheel 包含裁判扩展，运行时请保留同版本仓库中的入口、数据表和 Python 模块，在仓库根目录运行。地图按[地图说明](../docs/map-data.md)另行安装。

## 选手接口

脚本继续使用 `decide(obs, memory)`。Python 负责加载脚本、生成地图数据、选手进程管理和 JSON 交互。严格模式仍使用十个独立进程并检查每拍的响应时间。脚本本身的运算、序列化和进程通信也会影响整场耗时。

- [physics.cpp](physics.cpp) 实现反向 Dijkstra、连续碰撞与坐标插值。相同代价下保留节点排序和字典插入顺序。
- [mechanics.hpp](mechanics.hpp) 实现移动、绕行队列、落地采样、视野、烟雾、爆闪、定位、伤害、拆包与经济结算所用的计算。[mechanics.pxd](mechanics.pxd) 声明 Cython 调用的 C++ 接口。
- [rules](rules) 下的 21 个模块由 Cython 生成 C++ 并编译为同名 CPython 扩展。规则沿用 Python 对象、随机数和回调顺序。构建时关闭浮点乘加融合，以减少跨平台的舍入差异。

## 从源码安装

需要 CPython 3.12、对应的开发头文件和 C++17 编译器。Windows 使用 MSVC 和 Windows SDK。下面的命令适用于 Windows PowerShell。其他平台使用虚拟环境里的 Python 替换 `$python`。

```powershell
py -3.12 -m venv .venv
$python = '.\.venv\Scripts\python.exe'
& $python -m pip install .
& $python tools/import_map.py --download
& $python dust2sim.py scrim --seed 100 --rounds 1 --replay out/match.json
```

更换版本时请使用独立的虚拟环境。开发期间可以原地编译，便于每次修改后重跑测试。

```powershell
& $python -m pip install -r requirements.txt -r cpp/requirements.txt
& $python cpp/build.py
& $python -B -m unittest discover -s tests
& $python -B -m unittest discover -s native
```

原地编译的模块会优先于虚拟环境的 wheel 加载。检查实际路径可用 `python -c "import seats; print(seats.__file__)"`。切换版本前请使用干净的源码目录。打包命令为 `python -m pip wheel --no-deps . -w dist`。

## 行为对照

验证 2.0 迁移时，在独立的 v1.5.1 源码目录原地编译旧裁判，准备相同的地图数据，然后从 2.0 目录运行以下命令。`--ignore-revision` 只在计算摘要时忽略观察和回放头中的 `rules_revision`。选手拿到的仍是实际版本号。默认比较所有字段。

```powershell
& $python -B cpp/verify.py --reference ../Dust2Sim-1.5.1 --ignore-revision --seed 100 --rounds 24
```

提交 [924d2fb](https://github.com/lshhhhhhh/Dust2Sim/commit/924d2fb3ba2a936af801dd0fe95c36448cdd64be) 保留了应用 Xbox 和闪光修复后的 Python 实现，供 1.2.0 验证。将该提交的源码解压到单独目录，在其中准备相同的地图数据，并将路径传给 `--reference`。

```powershell
& $python -B cpp/verify.py --reference ../dust2sim-reference --seed 100 --rounds 24
```

默认用 Easy Bot，打到指定局数或比赛结束。可在命令后加 `--lineup @lineup`，其中 `$lineup` 为十个可复现的可信 Python 选手脚本路径。程序在独立解释器中逐局比对观察、结算和回放的摘要。依赖系统时间或外部服务的脚本可能给出不同指令。严格模式的进程耗时不参与比对。

`--archive <目录>` 可另外检查从 `round-001.json` 开始的历史指令。每局使用归档的开局条件、动作和已发送的无线电。旧规则的指令可能在新规则结算前用尽，工具会报告这类回合数并只比较有指令的部分。要复现历史赛果，请使用回放头标识的[规则版本](../docs/versions.md)。

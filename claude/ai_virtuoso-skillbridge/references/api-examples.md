# API 示例（virtuoso-bridge-lite）

所有示例在目标服务器上执行（本地文件用 `python vb.py --host <host> run example.py`
上传运行，或用 `ssh -o BatchMode=yes <host> '~/tools/virtuoso-bridge/venv/bin/python -I example.py'`）。

`vb.py` 的所有命令都必须提供 `--host <IP|user@IP|ssh别名>`（无默认服务器）：目标必须
能在本地 ssh config 中匹配到 Host 条目，且配置好公钥免密登录；运行期不会提示输入密码。

## 0. 连接

```python
from virtuoso_bridge import VirtuosoClient

client = VirtuosoClient.from_env()   # 自动读取 ~/.virtuoso-bridge/.env
print(client.library.list())
```

## 1. Library

```python
info = client.library.create(
    "MYLIB", "/path/to/project/MYLIB", technology_library="<TECH_LIB>")
print(info.path, info.technology_library)

info = client.library.get("bridge_test")
print(info.path, info.technology_library)
```

## 2. 原理图（create / modify / read / check）

```python
from virtuoso_bridge.virtuoso.schematic import (
    schematic_create_inst_by_master_name as inst,
    schematic_create_pin as pin,
    schematic_label_instance_term as label,
    schematic_wire_instance_terms_labeled as wwire,
)

# 新建（会覆盖同名视图；编辑器退出时自动 schCheck + dbSave）
with client.schematic.create("bridge_test", "nand2") as sch:
    sch.add(inst("analogLib", "nmos4", "symbol", "MN0", 0.0, -1.5, "R0"))
    sch.add(inst("analogLib", "pmos4", "symbol", "MP0", 0.0, 1.5, "R0"))
    sch.add(wwire("MP0", "D", "MN0", "D", "OUT"))      # 同网对面端子：一根线+一个标签
    sch.add(label("MN0", "G", "A"))                     # 侧向端子：stub + 标签
    sch.add(label("MN0", "S", "gnd!"))                  # 全局地直接用 gnd!，勿再放 gnd 符号
    sch.add(pin("A", -3.0, 0.0, "R0", direction="input"))
    sch.add(pin("OUT", 3.0, 0.0, "R180", direction="output"))

# 修改已有视图（追加，不删除原内容）
with client.schematic.modify("bridge_test", "inverter") as sch:
    sch.add('let((rbInst) rbInst = car(setof(x cv~>instances x~>name == "MN")) '
            'unless(rbInst error("instance not found")) '
            'dbReplaceProp(rbInst "w" "string" "2u"))')

# 回读拓扑 / 检查保存
data = client.schematic.read("bridge_test", "inverter_tb")
print(data["pins"])                 # {name: {direction, net, ...}}
print(data["nets"])                 # {name: {connections: [...]}}
report = client.schematic.check_and_save("bridge_test", "inverter_tb")
print(report.status, report.ok, [(d.severity, d.message) for d in report.diagnostics])
```

要点：
- `schematic.create` 是**重建**（mode `w`），只在新建或明确授权替换时用；日常改动用 `modify`。
- 实例参数（analogLib/PDK 简单参数）可用 `dbReplaceProp(inst <name> "string" <value>)`，与 editor 同一批执行时按顺序生效。
- `gnd!` 是全局地网；给地网络另起 `VSS` 等名称连到 `analogLib/gnd` 会被 schCheck 判为 short。

## 3. 符号

```python
res = client.symbol.generate_from_schematic("bridge_test", "nand2")
print(res.action, res.terminal_names, res.pin_order)   # created / replaced

ports = client.symbol.read_ports("bridge_test", "nand2")
print(ports["terms"], ports["selectionBoxes"])
```

手工画符号时用 `client.symbol.create(...)` 上下文 + `symbol_create_*` builder（见仓库
`skills/virtuoso/references/symbol-python-api.md`）。

## 4. Maestro（ADE Assembler）仿真

```python
LIB, CELL = "<LIB>", "inverter_tb"
MODELS = "/path/to/models.scs"   # 含 section tt 的模型文件（目标机绝对路径）

# 1) 首次：确保 maestro 视图存在
sess = client.maestro.open_session(LIB, CELL)             # maeOpenSetup
client.maestro.save_setup(LIB, CELL, session=sess)        # 落盘 master.tag / maestro.sdb
client.maestro.close_session(sess)

# 2) 打开 GUI session（仿真必须 GUI 模式）
session = client.maestro.open_gui_session(LIB, CELL, timeout=180)

# 3) 配置 test / 模型 / 分析
client.maestro.create_test(CELL, lib=LIB, cell=CELL, view="schematic", session=session)
client.maestro.set_env_option(
    CELL, '(("modelFiles" (("' + MODELS + '" "tt"))))', session=session)
client.maestro.set_analysis(
    CELL, "tran", options='(("stop" "4n") ("errpreset" "moderate"))', session=session)
client.maestro.save_setup(LIB, CELL, session=session)

# 4) 运行并检查每个 point 的 spectre.out
history, status = client.maestro.run_and_wait(
    session=session, timeout=900, check=True, lib=LIB, cell=CELL)
print(history, status)          # e.g. "Interactive.1" done

# 5) 导出波形（OCEAN 表达式）
h = history.strip('"')
client.maestro.export_waveform(
    session, 'VT("/OUT")', "/tmp/ai_vb/out.txt", analysis="tran", history=h)
```

结果目录：`~/simulation/<lib>/<cell>/maestro/results/maestro/<history>/.../spectre.out`。

## 5. 独立 Spectre（无 ADE）

```python
from virtuoso_bridge.spectre.runner import SpectreSimulator, spectre_mode_args

sim = SpectreSimulator.from_env(
    spectre_args=spectre_mode_args("spectre"), work_dir="./sim_out")
result = sim.run_simulation("inv_tb.scs", {})
print(result.ok, result.errors)
```

注意：服务器登录 shell 的 PATH 里没有 spectre；ADE 能跑是因为继承了 Virtuoso 进程
环境（PATH 含 `/data/Cadence/INNOVUS201/tools.lnx86/spectre/bin`，LD_LIBRARY_PATH 含
IC618 inca 库）。独立跑 Spectre 时需要一个设置该环境的 wrapper（部署时用过的做法：
从运行中 Virtuoso 的 `/proc/<pid>/environ` 取出 PATH/LD_LIBRARY_PATH 再 exec spectre）。

## 6. 参考案例（库名可自定）

- library `<LIB>`：`inverter`（analogLib nmos4/pmos4，model=nch/pch，w=1u，l=180n；schematic + symbol）
- `<LIB>/inverter_tb`：inverter + vpulse(0/1.8V, 100ps 边沿) + vdc(1.8V) + cap(10fF)
- `<LIB>/inverter_tb/maestro`：spectre test + tran(stop=4n)，模型文件带 section `tt`
- 预期结果：tran 波形 OUT 与 IN 反相，摆幅约 0–1.8V

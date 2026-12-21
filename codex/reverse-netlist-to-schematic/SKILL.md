---
name: reverse-netlist-to-schematic
description: Generate readable Cadence Virtuoso schematics and symbols from flat SPICE/CDL netlists — parse/merge, module partitioning, plan, generation, and net/device/port/grid/schCheck verification. Drawing rules are not maintained in this skill; they come from the schematic_rules skill. Use when the user provides a .sp/.cdl netlist and wants it redrawn in an OA library (PIR/PIDR/PB8R/PO8R class cells).
---

# 从网表反向到原理图（reverse netlist → schematic）

把平铺 SPICE/CDL 网表反向成人可读的 Virtuoso `symbol` + `schematic`。
本 skill 内含**规则文档**、**可复用模板脚本**和**已跑通的 PIDR 实例**。

原理图绘制规则**不在本 skill 内维护**，统一由 `schematic_rules` skill 提供
（`sch_rules.md`，G/A/B/C/M/D/E/F 分节与优先级）。开始绘制前先执行
`schematic_rules` skill（传入工程目录；安装到工程并在 AGENTS.md/CLAUDE.md 中引用），
或直接读取 `schematic_rules` skill 目录下的 `assets/sch_rules.md`。
本页只给执行流程与要点；文中出现的规则编号均指该文件。

## 何时使用

- 用户给一个 `.sp`/`.cdl` 网表，要求在 OA 库里生成原理图/symbol。
- 要把已有自动导入的错误视图重画成可读的门级/晶体管级原理图。
- 需要合并并联 MOS、按功能/电源域分区、按 0.0625 网格画线、自动验证。
- 典型 cell：PIR、PIDR、PB8R、PBD8R、PO8R、PVDD1CAPR。

**不适用**：大规模层次网表（如 SRAM，几十个 subckt）。那种情况用
`sram/` 的层次化脚本（每个 subckt 生成 symbol+schematic，叶子画晶体管）。

## 硬性前置：先问原理图存放位置（不得跳过）

不同项目的 OA 库和工程路径不同。**生成前必须向用户询问并逐项确认目标
位置**，禁止默认写入 `test` 或沿用上一个 cell 的库。用户确认后才能填
`cell_model.py` 的 `LIB`/`CELL`；两者为空时 `analyze_netlist.py` 和
`gen_schematic.py` 会直接中止。

执行时向用户提问确认（可一次问清多项），拿到回答后再填
`LIB`/`CELL`；不要从示例、上一次会话或工程默认值推断。

生成前确认单（逐项等待用户回答，不要自行假设）：

| 问题 | 示例 |
|---|---|
| 原理图放在哪个服务器/工程路径？ | `hunter@192.168.124.43`，`/home/hunter/work/ncuc` |
| OA 库名是什么？`cds.lib` 里定义了吗？ | `test`，或新库 `myproj_lib` |
| 目标 cell 名是什么？ | `pidr` |
| 该 cell/view 已存在吗？如何处理？ | 不存在 / 先备份 / 用户明确要求覆盖 |
| 本地工作目录、远程工作目录？ | `<local>\pidr_gen`、`<project>/pidr_gen` |

若 OA 库不存在：先问用户是添加 `DEFINE <LIB> <path>`，还是改用已有库；
不要擅自创建、覆盖或清理库。确认后再继续。

## 开始前必须确认

| 项 | 示例 | 说明 |
|---|---|---|
| 网表路径 | `D:\...\sch\pidr\pidr.sp` | 本地文件；先确认顶层 `.SUBCKT` 与端口 |
| 目标库/单元 | 由用户指定（如 `test` / `pidr`） | **必须问用户**；库须在服务器 `cds.lib` 中已定义；不得默认 `test` |
| PDK 库/模型名 | `smic13mmrf_1233`；`p12/n12/p33/n33`、`rndifsab_ckt` | 符号库；pin 偏移按实际 symbol 核实 |
| 服务器 | `hunter@192.168.124.43` | SkillBridge 必须在运行（见 `virtuoso-skillbridge` skill） |
| 工程路径 | `/home/hunter/work/ncuc` | SkillBridge 装在 `<project>/skillbridge` |
| Python | `/data/Mentor/calibre/aoi_cal_2022.4_28.13/bin/python3` | 能在服务器上 `import skillbridge`（3.8+） |
| WSL 发行版 | `Debian` | Windows OpenSSH 常被拒；经 WSL SSH |
| 目标 cell 是否已存在 | 是 → 先备份/删除 | 生成脚本检测到已存在会中止 |

需要向用户询问缺失项；不要硬编码不同环境的服务器/路径。
端口方向不确定时先按：电源/PAD = `inputOutput`，纯输入 = `input`，
纯输出 = `output`，并在完成后用终端校验兜底。

## 前置检查（远程）

```bash
wsl.exe -d <WSL_DISTRO> -- bash -lc 'ssh <USER>@<HOST> "hostname; \
  ls -la /tmp/skill-server-default.sock; \
  grep -E \"^[[:space:]]*DEFINE[[:space:]]+<LIB>\" <PROJECT>/cds.lib"'
```

- socket 不存在：让用户在 Virtuoso CIW 执行 `load("<PROJECT>/skillbridge/start_bridge.il")`。
- `cds.lib` 没有 `<LIB>` 的 `DEFINE`：先问用户是新增库定义还是换库。
- 用 SkillBridge 检查目标 cell：`ws.dd.get_obj("<LIB>", "<CELL>")`；
  非 `None` 时先问用户“备份 / 覆盖 / 中止”，不要直接写。
- **以上位置信息必须来自用户的回答，不能沿用模板里的示例值。**

## 工作流

### 1. 解析网表并建模（本地）

把 `assets/template/` 拷到工作目录（如 `<PROJECT>/<cell>_gen/`），
按网表填写 `cell_model.py`。**先按上面的确认单填写 `LIB`/`CELL`
（用户指定的原理图存放位置）和 `SRC`**；`LIB`/`CELL` 为空时脚本会中止。

1. `analyze_netlist.py` 会先独立解析源网表，按 **model/W/L/G/B + 无序
   {D,S}** 分组合并（A1/A2，见 schematic_rules），再与 `DEV` 逐组比对 m、参数、连接；
   同时校验端口、X 实例、模块覆盖。
2. 合并后每个组在 `DEV` 中写**一个**条目，D/S 方向显式选定（后面
   `LABEL_SPEC` 的 `swaps` 必须与这里一致）。
3. 运行：

```bash
python -I analyze_netlist.py        # 输出 <CELL>_model.json 和 STRUCT/MERGE CHECK
```

输出必须是 `STRUCT/MERGE CHECK: PASS` 才继续。

### 2. 划分模块与布局

在 `cell_model.py` 中填 `MODULES` 与 `LAYOUT`：

- 按功能分模块（核心逻辑、电平转换、INV 链、ESD、上拉/下拉、电阻等），
  每块有标题、一行描述、边界框。
- PMOS 在上、NMOS 在下；不同体/电源域不交织。
- **M1（大模块 label 模式）**：模块源 MOS（合并前 m 之和）> `THRESHOLD_N`
  （默认 5）时，只把**恰好连接 2 个 MOS 的 net** 画实线，其余全部网标。
  在 `LABEL_SPEC` 里指定器件顺序、列位置、`swaps`、`routes`。
- **M2**：模块输入在左、输出在右；用列顺序体现。
- **M3**：首尾串联的反相器放同一模块，按输入→输出左→右排列。
- 电源/地（C2）：每个脚单独短引线 + 网标，绝不互连；body 脚同样处理。
- 模块放置：`LAYOUT.left` 左列自上而下，`LAYOUT.right` 右列；
  `LAYOUT.resistor` 指定 X0 模块放在哪个模块下方。

### 3. 先生成 plan，网格断言（本地）

```bash
python -I gen_schematic.py --plan-only
```

它只构建 `*_plan.json`，不连 Virtuoso；输出 `PLAN GRID: OK` 才继续。
plan 中记录每个模块的 `source_mos`、`mode`（bus/label）与阈值 N。
所有 instance/wire/label/dot/rect/text 坐标必须是 0.0625 的整数倍。

### 4. 上传并生成（远程）

执行前把确认单复述给用户：**服务器/工程、OA 库、cell 名、cell 是否已
存在及处理方式**；用户确认后再运行。位置有任何变化都要重新确认。

```bash
wsl.exe -d <WSL_DISTRO> -- bash -lc 'ssh <USER>@<HOST> "mkdir -p <REMOTE_DIR>" && \
  scp <LOCAL_DIR>/cell_model.py <LOCAL_DIR>/gen_schematic.py \
      <LOCAL_DIR>/check_schematic.py <USER>@<HOST>:<REMOTE_DIR>/'

wsl.exe -d <WSL_DISTRO> -- bash -lc 'ssh <USER>@<HOST> \
  "cd <REMOTE_DIR> && <PYTHON> gen_schematic.py"'
```

- 远程运行前确认 `SKILLBRIDGE_HOME`（模板默认
  `/home/hunter/work/ncuc/skillbridge`，不同工程用环境变量覆盖）。
- `gen_schematic.py` 先 checks `dd.get_obj(LIB, CELL)`，已存在则中止。
- 创建 `symbol`（body、pin、pin 名、实例标签）→ 构建/应用 plan →
  `schCheck` → 器件/net/端口/网格验证 → 全部通过才 `dbSave`。
- 必须用 `bash -lc '...'` 包住 WSL 命令，避免 Git Bash 把 `/mnt/...`
  路径改写成 `C:/Program Files/Git/mnt/...`。

### 5. 只读复核（远程）

```bash
wsl.exe -d <WSL_DISTRO> -- bash -lc 'ssh <USER>@<HOST> \
  "cd <REMOTE_DIR> && <PYTHON> check_schematic.py"' > <LOCAL_DIR>/<CELL>_check.txt
```

必须看到：`NET CHECK: PASS`、`RESULT: PASS`、grid 0 off-grid、
terminal 名称/方向一致、器件参数一致。

### 6. dump + 预览（本地）

```bash
# 上传 <skill_dir>/scripts/dump_cell.py 到 REMOTE_DIR 后：
<PYTHON> dump_cell.py <CELL> <CELL>_dump.json [<LIB>]
scp <USER>@<HOST>:<REMOTE_DIR>/<CELL>_dump.json <LOCAL_DIR>/
python <skill_dir>/scripts/render_dump.py <LOCAL_DIR>/<CELL>_dump.json <LOCAL_DIR>/<CELL>.png
```

用 `<skill_dir>/scripts/render_crop.py` 放大每个模块，检查框重叠、总线密度、
标签碰撞。
注意：渲染脚本按 top-left 画标签，与 Virtuoso 的 lowerLeft 垂直方向相反，
轻微贴近以实际视图为准。

### 7. 收尾

- `README.md` 记录：源、合并表（含 m 总和）、模块、布局规则、验证数字、
  固有 warning 分类、文件清单。
- 更新工程的 `scripts_index.md`。
- 所有中间产物保留：`<CELL>_model.json`、`<CELL>_plan.json`、
  `<CELL>_dump.json`、`<CELL>_check.txt`、`<CELL>.png`、脚本。

## 模板与实例

`assets/template/`：

| 文件 | 作用 |
|---|---|
| `cell_model.py` | **唯一需要按 cell 填写的文件**：SRC、LIB/CELL（**必须来自用户对存放位置的回答**）、PDK 库、端口、符号引脚、DEV、X0、MODULES、LABEL_SPEC、LAYOUT、NOTES、INHERENT_WARN |
| `analyze_netlist.py` | 独立解析/合并校验 → `<CELL>_model.json` |
| `gen_schematic.py` | 构建 plan（`--plan-only`）→ SkillBridge 生成 symbol+schematic → 验证 → 保存 |
| `check_schematic.py` | 只读复核（net/器件/端口/grid/schCheck） |
| `README.template.md` | 生成记录模板 |

`scripts/`：`dump_cell.py`（服务器端导出视图 JSON，可选 lib 参数；用
`SKILLBRIDGE_HOME` 覆盖桥接路径）、`render_dump.py` / `render_crop.py`
（本地 PNG 预览）。

`assets/example_pidr/cell_model.py` 是 PIDR 的完整填写示例
（91 MOS → 13 + X0，3 个 label 模式模块，FP 保留端口）；直接把它
拷成工作目录的 `cell_model.py` 即可复现 PIDR。

## 放行条件

按 `schematic_rules` 的 **E 节**执行；本流程额外要求逐项留档：

- `schCheck` 目标 `[0,0]`；仅允许 CDL 本身固有的单连接 net 警告，
  按 marker 坐标分类后写入 `INHERENT_WARN`（不要笼统忽略）。
- net map、器件参数、端口方向、网格审计全部 PASS（细节见 E1–E5）。
- 任一失败：**不保存**，先修 plan/model。

## 已知坑（流程）

- **目标 cell 已存在**：生成脚本中止；先备份/删除，不要覆盖用户视图。
- **重跑前**：`analyze_netlist.py` 重新校验；`--plan-only` 重新断言网格。
- 绘制相关的坑（DBU vs 0.0625 网格、G11 标签例外、D/S 方向、iopin 过滤、
  固有 warning、左右 tie 车道、X0/电阻 pin 偏移）已统一记录在
  `schematic_rules` 的 `sch_rules.md`「实战注意事项」，本 skill 不再重复。

## 参考

- **原理图绘制规则**：`schematic_rules` skill
  （`assets/sch_rules.md`；用 `schematic_rules` skill（传入工程目录）安装到工程）。
  本 skill 不再保留规则文档。
- 已跑通案例：`assets/example_pidr/cell_model.py`；
  工程内 `D:\work\shannon\ncuc\sch\pidr\`（README、plan、dump、check）。
- 历史案例结果（供规模参考）：
  | 项目 | 源 | 结果 |
  | --- | --- | --- |
  | PB8R | 176 MOS + X0 平铺 | 77 组合并 + X0；56 instances / 662 shapes / 29 nets / schCheck [0,0] |
  | PBD8R | PB8R 克隆 + 2 处补丁 | 57 instances / 675 shapes / 29 nets / [0,0] |
  | PO8R | 120 MOS 平铺 | 39 组合并；46 instances / 525 shapes / 25 nets / [0,0] |
  | SRAM | 41 subckt、157,900 MOS 展开 | 47 cell（41 + 6 变体），2,130 绘制 MOS，359 层次实例，47/47 验证通过，94/94 网格审计通过 |
- SkillBridge 安装/连接/API：`virtuoso-skillbridge` skill。

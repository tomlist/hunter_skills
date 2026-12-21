# <CELL> 原理图生成记录

目标位置（用户确认）：`<HOST>` / `<PROJECT>`，OA 库 `<LIB>`，cell `<CELL>`。

源：`<SRC>`（`.SUBCKT <CELL> <PORTS>`）。
<MOS_COUNT> 个 MOS<可选: + 1 个 `<X_MASTER>` 电阻 X0>。

## 合并结果（<MERGED_COUNT> MOS + <X0?>，m 总和 <SRC_MOS>）

| 实例 | master | W | L | m | D | G | S | B | 源实例 |
|---|---|---|---|---|---|---|---|---|---|
| ... | ... | ... | ... | ... | ... | ... | ... | ... | ... |

m 总和：... = <SRC_MOS>，与源网表一致。
D/S 对称 finger 按 A2 合并；高压/非对称模型未做对调合并。
`analyze_netlist.py` 独立解析源网表并逐组比对，结果
`STRUCT/MERGE CHECK: PASS`。

<可选 X0：master / w / l / m / D-G-S-B 映射>

## 功能模块

- **<模块>**：<器件>，源 MOS <sum>，模式 <bus|label>；<一句话描述>。
- ...

## 布局规则（按 schematic-rules/sch_rules.md）

- 0.0625 网格（DBU 0.00625）；`--plan-only` 断言 `PLAN GRID: OK`；
  视图生成后审计 0 off-grid。
- 每模块 PMOS 上、NMOS 下。
- 大模块 label 模式（M1）：源 MOS > N 的模块只直连 2-MOS 网，其余网标；
  具体直连的 net 与路由：...
- 模块输入在左、输出在右（M2）；串联反相器同模块（M3）。
- 电源/地每脚单独短引线 + 网标（C2），body 脚同样处理。
- 端口条：<PORTS>；端口方向：...
- <FP/保留端口说明，若有>

## 验证（`<CELL>_check.txt`）

- `schCheck [0,<W>]`：<逐条说明 warning 是否为 CDL 固有；E3 分类>
- 网络：NET CHECK PASS；<nets> 个 net 与合并模型一致。
- 器件：<N> 个 MOS + X0 的 cell/W/L/m/model 一致。
- 端口：schematic/symbol 终端名称/方向一致。
- 网格：schematic 0 off-grid；symbol pin 中心 0 off-grid。
- 视图：`<LIB>/<CELL>/schematic` + `symbol`；<instances> 个 instance，
  <shapes> 个 shape。

## 文件

- `cell_model.py`：合并模型、模块划分、label 模式参数、布局配置。
- `analyze_netlist.py` → `<CELL>_model.json`。
- `gen_schematic.py`（`--plan-only` → `<CELL>_plan.json`）→ 生成/验证/保存。
- `check_schematic.py` → `<CELL>_check.txt`。
- `<CELL>_dump.json`、`<CELL>.png`：dump 与预览。

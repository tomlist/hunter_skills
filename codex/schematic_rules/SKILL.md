---
name: schematic_rules
description: Install Cadence Virtuoso schematic drawing rules into a project by creating sch_rules.md and referencing it from AGENTS.md or CLAUDE.md so the AI follows unified rules for schematic and symbol generation (0.0625 grid, PMOS above / NMOS below, pin placement, device spacing, power/ground stub+label, T-junction dots, no 4-way dots, device merging, net/port/grid verification and schCheck, and logic gate symbol rules for AND/OR/NOT/NAND/NOR/XOR/XNOR). Use when a project needs the standard schematic drawing rules or an update to them.
---

# Schematic Rules（原理图绘制规则安装）

把一套经过实战验证的 **Cadence Virtuoso 原理图绘制规则**安装到本地项目：

1. 在项目目录创建 `sch_rules.md`（规则全文，含 G/A/B/C/M/D/E/F 分节）；
2. 在项目的 `AGENTS.md` 或 `CLAUDE.md` 中加入指向该文件的引用，
   让 AI 在画原理图/symbol 前先读取并遵守。

**本 skill 只安装规则，不直接画图。** 安装后，在该项目里做任何
schematic / symbol 绘制（virtuoso-bridge、SkillBridge 或 SKILL 脚本）都应先
阅读并按 `sch_rules.md` 执行。

## 何时使用

- 新项目要开始画/生成原理图，希望 AI 遵循统一绘制规范。
- 已有项目缺少绘制规则，AI 画出的图网格错乱、电源地乱连、标签缺失。
- 想更新项目中的规则到最新版本。

## 调用方式

用户可传入可选的目标目录参数。

- 目标目录缺省为当前工作目录；如果是多模块仓库，建议显式指定项目根目录。
- 执行前若目标目录不存在，先向用户确认路径。

## 执行步骤（必须按此顺序）

### 1. 运行安装脚本（推荐，确定性最高）

```bash
python "<skill_dir>/scripts/install_rules.py" "<目标目录>"
```

`<skill_dir>` 是本 skill 目录（包含 `SKILL.md`）。

脚本行为：

- 复制 `assets/sch_rules.md` → `<目标目录>/sch_rules.md`；
  - 已存在且内容相同 → 跳过；
  - 已存在但不同 → 备份为 `sch_rules.md.bak-<时间戳>` 后覆盖，并打印备份路径。
- 引用规则（幂等，已引用则跳过）：
  - `CLAUDE.md` 存在 → 追加到 `CLAUDE.md`；
  - 否则 `AGENTS.md` 存在 → 追加到 `AGENTS.md`，并在缺少 `CLAUDE.md` 时创建
    仅含 `@AGENTS.md` 的 `CLAUDE.md`（保证 Claude Code 能读到）；
  - 两者都不存在 → 创建 `AGENTS.md`（含引用章节）和 `CLAUDE.md`（`@AGENTS.md`）。
- 只追加一个带标记的章节（`<!-- schematic-rules:begin --> ... end -->`），
  不改动文件其它内容。

### 2. 检查结果

- 确认 `<目标目录>/sch_rules.md` 存在且非空；
- 确认 `AGENTS.md` 或 `CLAUDE.md` 中出现 `sch_rules.md` 引用；
- 向用户报告：创建/更新/备份了哪些文件。

### 3. 立即生效

安装后，**当前会话后续绘制原理图时也要遵守 `sch_rules.md`**：先读该文件，
再开始画图；画完必须做 net/器件/端口/网格校验 + schCheck 后才保存。

## 手动安装（脚本不可用时）

1. 复制 `<skill_dir>/assets/sch_rules.md` 到 `<目标目录>/sch_rules.md`。
2. 在 `AGENTS.md` 或 `CLAUDE.md` 末尾追加：

```markdown
<!-- schematic-rules:begin -->
## Schematic drawing rules (must follow)

Before creating or editing Cadence Virtuoso schematics or symbols (via
virtuoso-bridge, SkillBridge, or SKILL scripts), read and follow
[`sch_rules.md`](sch_rules.md) in this directory.

Hard rules:

- 0.0625 grid for every coordinate (instance xy, wire endpoints, label
  anchors, dot centers, symbol pin centers, box corners).
- PMOS above, NMOS below; power/ground pins each get their own short stub +
  net label (never wired together).
- T-junctions get a dot; no 4-way dots; crossing wires must not have an
  endpoint on the other wire.
- Verify device/net/port/grid + schCheck before saving.
<!-- schematic-rules:end -->
```

## 规则要点（安装后以 sch_rules.md 为准）

| 级别 | 内容 |
| --- | --- |
| P0 网格 | 所有坐标 0.0625 整数倍（DBU 0.00625 只保证合法，不代表可手连）；浮点用 `snap()` 统一处理 |
| P1 语义/验证 | MOS 合并（A1/A2/A3 需等价映射表）；net 名与源一致；器件/网络/端口/schCheck/网格全部通过才保存 |
| P2 连线硬约束 | 电源/地每个脚单独短引线 + 网标，永不互连（含 body 脚）；T 点加焊点；禁止 4 路焊点；交叉处不得有端点落在对方线上 |
| P3 模式 | 源 MOS > 5 的模块用 label 模式（只直连 2-MOS 网）；输入在左、输出在右；串联反相器同模块 |
| P4/P5 风格 | PMOS 上 / NMOS 下；**PIN 方位（D7）：输入左、输出右、电源上、地下**；**器件间距（B7）：相邻器件中心距 横向=2×器件宽、纵向=2×器件高**；细线用 `dbCreateLine`；net 标签放引脚外侧；模块框/标题用 annotate 层 |
| H 逻辑门 symbol | 独立坐标系：**原点左上、Y 向下、100×100**；图元 LINE/ARC/CIRCLE/POLYLINE/BEZIER/CLOSED_PATH；AND/OR/NOT/NAND/NOR/XOR/XNOR 形状规则；pin **A/B/Y**（输入左、输出右）；反相圈为圆且不重叠主轮廓；XOR/XNOR 有附加输入侧曲线；文本不算几何、缩放保持比例 |

## 故障排查

| 现象 | 处理 |
|---|---|
| 目标目录不存在 | 先与用户确认路径，不要自动创建到错误位置 |
| `sch_rules.md` 已存在但被修改过 | 脚本会自动备份后覆盖；如用户要保留旧版，先确认再运行 |
| `CLAUDE.md` / `AGENTS.md` 已有内容 | 只在末尾追加标记章节，不删除/重排原文 |
| 同一项目多个子目录 | 规则应放在实际绘图项目的根目录（含 cds.lib / 工程脚本的目录） |

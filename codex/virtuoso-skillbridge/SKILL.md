---
name: virtuoso-skillbridge
description: Connect to and operate a running Cadence Virtuoso schematic session over SSH using SkillBridge — read the active cellview, place/move/delete instances, draw thin wires, add net labels and text annotations, and run schCheck/dbSave. Use when the user wants to inspect or edit a Virtuoso GUI session, including unsaved or locked cellviews, or wants to install SkillBridge on a server.
---

# Virtuoso SkillBridge

用 Python 直接调用正在运行的 Virtuoso 会话里的 SKILL 函数。适合修改**已打开、未保存、被 GUI 锁定**的 cellview；批处理 `virtuoso -nograph` 无法访问这些内容。

## 何时使用

- 读取当前 GUI 中正在编辑的原理图（实例、网络、图形、坐标）。
- 批量放置/移动/删除器件、画线、加网络标签或文字标注。
- 运行 `schCheck`、`dbSave`，并在屏幕上实时看到变化。
- 需要绕开 `sch.oa` 文件锁或 0 字节未保存状态。

## 环境信息（必须先询问用户）

这些信息**不是固定的**。在执行 install 或任何操作前，先向用户确认：

| 参数 | 说明 | 示例 |
|---|---|---|
| 服务器地址 | hostname 或 IP | `server.example.com` |
| 用户名 | SSH 登录用户 | `user` |
| 工程路径 | 服务器上的项目根目录；SkillBridge 安装在其下 `skillbridge/` | `/home/user/project` |
| Python 路径 | 服务器上可用的 Python 解释器（3.8+） | `/usr/bin/python3` |
| 连接模式 | 默认 Unix socket；只有远程/MCP 访问才用 TCP | `unix` / `tcp` |
| TCP 端口 | 仅 TCP 模式使用，默认 7777 | `7777` |

示例（仅作示例，不要当作默认值）：

```
host=server.example.com  user=user  project=/home/user/project
python=/usr/bin/python3  mode=unix
```

命令中的 `<WSL_DISTRO>` 换成你的 WSL 发行版名（例如 `Debian`）。


- 如果服务器没有系统 `python3`（例如只有 PDK 自带的 Python），必须让用户提供可用解释器路径。
- Windows 自带 OpenSSH 可能因公钥策略无法登录；优先经 WSL：
  ```
  wsl.exe -d <WSL_DISTRO> -- ssh <USER>@<HOST>
  ```
- 工程路径下的 `cds.lib` 应包含目标库定义；缺失时库名可能无法解析。
- Unix socket 只在本机；TCP 模式只监听服务器 `localhost`。客户端脚本必须在服务器上运行。

## install：安装并启动 SkillBridge

**先向用户询问上面的 host / user / project / python / 连接模式，不要使用硬编码值。**
（端口只在 TCP 模式下需要。）

1. 运行安装脚本（参数式）：

   ```
   wsl.exe -d <WSL_DISTRO> -- bash <skill_dir>/scripts/install_skillbridge.sh \
     --host <HOST> --user <USER> --project <PROJECT> \
     --python <PYTHON> [--tcp] [--port <PORT>]
   ```

   也可以不带参数直接运行，脚本会在终端里逐项询问：

   ```
   wsl.exe -d <WSL_DISTRO> -- bash <skill_dir>/scripts/install_skillbridge.sh
   ```

   `<skill_dir>` 是本 skill 的目录（包含 `SKILL.md`）。在 WSL 下通常对应
   `/mnt/c/.../virtuoso-skillbridge`；如果 skill 在别处，替换为实际路径。

2. 脚本会：
   - 先校验 `vendor/skillbridge-1.8.0.tar.gz` 的 SHA-256，再从**原始 sdist 解压**部署到 `<PROJECT>/skillbridge/`
     （不使用服务器上已有的副本）；
   - 生成 `<PROJECT>/skillbridge/start_bridge.il`；
   - 用用户提供的 Python 校验 `py_compile` 和 `import skillbridge`；
   - 默认检查 Unix socket `/tmp/skill-server-default.sock`；使用 `--tcp` 时检查 `127.0.0.1:<PORT>`。

   skill 内置了**完整原版 1.8.0**（原始压缩包 `vendor/skillbridge-1.8.0.tar.gz`，
   来源/SHA-256 说明在 `vendor/PROVENANCE.md`），安装过程不需要联网，也不会修改源码。

3. 如果桥接未监听（Unix socket 不存在 / TCP 端口未开），**让用户在正在运行的 Virtuoso CIW 中**执行：

   ```skill
   load("<PROJECT>/skillbridge/start_bridge.il")
   ```

   这一步必须由用户在 GUI 内完成（桥接进程要跑在 Virtuoso 会话里）。

4. 用户确认执行后，验证（默认 Unix socket）：

   ```
   cd "<PROJECT>"
   SKILLBRIDGE_HOME="<PROJECT>/skillbridge" \
     <PYTHON> -I /tmp/skillbridge_probe/sb.py ping
   ```

   TCP 模式则加：

   ```
   SKILLBRIDGE_HOME="<PROJECT>/skillbridge" SKILLBRIDGE_FORCE_TCP=1 \
     SKILLBRIDGE_PORT="<PORT>" <PYTHON> -I /tmp/skillbridge_probe/sb.py ping
   ```

   返回 `(plus 3 4) = 7` 即成功。

5. 若提示 `server is already running`：先在 CIW 执行 `pyKillServer`，再重新 load。

脚本支持的环境变量（与参数等价）：

```
SKILLBRIDGE_HOST
SKILLBRIDGE_USER
SKILLBRIDGE_PROJECT
SKILLBRIDGE_DIR      # 覆盖安装目录，默认 <project>/skillbridge
SKILLBRIDGE_MODE     # unix（默认）或 tcp
SKILLBRIDGE_PORT     # 仅 tcp 模式
SKILLBRIDGE_PYTHON
```

## 启动/检查桥接

如果 `<PROJECT>/skillbridge/` 不存在，先按本 skill 的 install 步骤安装。

在 **Virtuoso CIW** 中执行（每个 Virtuoso 会话一次）：

```skill
load("<PROJECT>/skillbridge/start_bridge.il")
```

`start_bridge.il` 默认启动 Unix socket；如果 install 时用了 `--tcp`，则启动 TCP。等价于：

```skill
load("<PROJECT>/skillbridge/python_server.il")
pyStartServer(?python "<PYTHON>")
```

TCP 模式（仅远程/MCP 需要）：

```skill
pyStartServer(?id "<PORT>" ?forceTcp t ?python "<PYTHON>")
```

- 提示 `server is already running`：先 `pyKillServer`，再重新 load。
- 验证（默认 Unix socket）：

  ```python
  import sys
  sys.path.insert(0, "<PROJECT>/skillbridge")
  from skillbridge import Workspace
  ws = Workspace.open()
  print(ws["plus"](3, 4))   # -> 7
  ```

  TCP 模式则用 `Workspace.open("<PORT>", force_tcp=True)`。

## 性能

- TCP（`forceTcp` + 端口）在本机实测约 **80 ms/次**往返；客户端设 `TCP_NODELAY` 后约 **41 ms**，剩余延迟来自服务器侧 Nagle/延迟 ACK。
- Unix socket（客户端与 Virtuoso 同机）：独立批处理实例约 **0.29 ms/次**（~3400 次/秒）；当前 GUI 会话约 **0.64 ms/次**（~1550 次/秒）。
- 当前部署默认使用 Unix socket；TCP 7777 已关闭。需要远程/MCP 时再启用 `--tcp`。
- 因此：客户端在服务器本机时优先用 Unix socket：

  ```skill
  pyStartServer(?python "<PYTHON>")
  ```

  ```python
  ws = Workspace.open()   # 默认 /tmp/skill-server-<id>.sock
  ```

- 只有需要远程/MCP 访问时才用 `?forceTcp t ?id "<PORT>"`。
- TCP 慢的原因是协议把 10 字节长度和 payload 分两次小写发送；不要用 TCP 做高频逐调用操作。
- install 脚本默认生成 Unix socket 启动脚本；只有需要远程/MCP 时才用 `--tcp`。

## 运行 Python 脚本

1. 本地写好脚本（如 `C:\...\task.py`）。
2. 通过 WSL 上传并在服务器上运行：

   ```
   wsl.exe -d <WSL_DISTRO> -- bash -lc 'scp -q /mnt/c/.../task.py <USER>@<HOST>:/tmp/skillbridge_probe/task.py && ssh <USER>@<HOST> "cd <PROJECT> && SKILLBRIDGE_HOME=<PROJECT>/skillbridge <PYTHON> -I /tmp/skillbridge_probe/task.py"'

   TCP 模式在命令前加 `SKILLBRIDGE_FORCE_TCP=1 SKILLBRIDGE_PORT=<PORT>`。
   ```

3. 本 skill 自带 `scripts/sb.py`（安装脚本会把它复制到服务器 `/tmp/skillbridge_probe/sb.py`）：

   ```
   cd <PROJECT>
   SKILLBRIDGE_HOME=<PROJECT>/skillbridge <PYTHON> -I /tmp/skillbridge_probe/sb.py ping
   ... sb.py active | instances | nets | check | save | load <file.il> | eval "<expr>"
   ```

   TCP 模式加 `SKILLBRIDGE_FORCE_TCP=1 SKILLBRIDGE_PORT=<PORT>`。

## 常用 API

### 活动视图与打开

```python
ws = Workspace.open()                           # 默认 Unix socket
# TCP: ws = Workspace.open("<PORT>", force_tcp=True)  # id 必须是字符串
cv = ws.ge.get_edit_cell_view()                 # 当前编辑的 cellview（可读写）
# 或按名字打开：
cv = ws.db.open_cell_view_by_type("<lib>", "<cell>", "schematic", "schematic", "r")
```

### 读取

```python
for i in cv.instances:
    print(i.name, i.libName, i.cellName, i.xy, i.orient, i.m)
for n in cv.nets:
    print(n.name, ["%s/%s" % (it.inst.name, it.name) for it in (n.instTerms or [])])
```

### 创建器件并设参数

```python
master = ws.db.open_cell_view_by_type(
    "<pdkLib>", "<model>", "symbol", "schematicSymbol", "r")
inst = ws.sch.create_inst(cv, master, "M4", [4.0, 2.0], "R0")
inst.w = "4.6e-06"
inst.l = "1.3e-07"
inst.m = "1"
# 其他 PDK 参数按需设置，例如 inst.<param> = "<value>"
```

### 细线（推荐）与粗线

```python
# 细线（无宽度）
ws.db.create_line(cv, "wire", [[x1, y1], [x2, y2]])

# 不要用 schCreateWire：它创建 width=0.0625 的 path，视觉上偏粗
# ws.sch.create_wire(cv, "draw", "full", [[...]], 0.0625, 0.0625, 0.0625)
```

### 网络标签

```python
ws.sch.create_wire_label(cv, None, [x, y], "NET", "lowerLeft",
                         "R0", "stick", 0.0625, None)
```

- `glue` 必须是 `None`；传 `t` 或导线对象会报 `SCH-1001`。
- 标签点必须落在导线上，才会命名该网络。

### 文字注释（不生成网络）

```python
ws.db.create_label(cv, "annotate", [x, y], "ESD",
                   "lowerLeft", "R0", "stick", 0.15)
```

有效层通常为 `annotate`、`text`；`comment/label/notes/graphic` 可能报 Invalid layer/purpose。绝不要用 `wire` 层放注释。

### 删除、检查、保存

```python
ws.db.delete_object(inst_or_shape)
ws.sch.check(cv)   # 返回 [errors warnings]
ws.db.save(cv)
```

删除前先复制列表快照；不要删除用户添加的图形。

### 批量操作

超过约 20 个对象时，不要逐个走 bridge（往返极慢）。生成一个 `.il` 文件，一次执行：

```python
ws["load"]("/tmp/skillbridge_probe/draw_all.il")
```

`.il` 里的 SKILL 可直接用 `geGetEditCellView()`、`schCreateInst`、`dbCreateLine`、`schCreateWireLabel`、`schCheck`、`dbSave`。

## SKILL 语法坑（已验证）

- `Workspace.open(7777)` 会报错：workspace id 必须是**字符串**，并加 `force_tcp=True`。
- `fprintf(port, "%L", value)` 会报错；用 `sprintf(nil, "%L", value)` 得到字符串后再 `%s`。
- `!(and(...))` 形式在保护判断里会报错；拆成独立的 `if(equal(...) == nil error(...))`。
- `schCreateLine` 未定义；用 `dbCreateLine`。
- `schCreateWireLabel` 的 `glue` 参数传 `nil`。
- `schCheck` 返回 `[errors warnings]`；`[0,2]` 表示 0 错误、2 警告。
- 删除对象时先取列表快照，再 `foreach` 删除。
- 镜像器件用朝向 `"MX"`；引脚相对坐标会上下翻转。

## 符号引脚相对坐标

不同 PDK 的符号引脚偏移不同；画线前应先确认目标 symbol 的 terminal/pin 图形。
下表只是常见 4 端 MOS / 3 端电阻符号的示例，偏移量需按实际 symbol 核实：

| 符号类型 | 上 / 下 | 左 / 右 | 衬底 / 其他 |
|---|---|---|---|
| NMOS（4 端） | D 上、S 下 | G 左 | B 中部右侧 |
| PMOS（4 端） | S 上、D 下 | G 左 | B 中部右侧 |
| 电阻（3 端） | PLUS 上、MINUS 下 | — | B 右侧 |

示例偏移（仅在符号布局与示例一致时适用）：上下引脚 `(x+0.25, y±0.1875)`，
栅极 `(x, y)`，衬底 `(x+0.25, y)`；电阻 PLUS `(x, y)`、MINUS `(x, y-0.375)`、
B `(x+0.125, y-0.1875)`。

短线长度 0.25；标签偏移与对齐：

- 上：`(x+0.20625, y+0.2125)` `lowerLeft`
- 下：`(x+0.20625, y-0.2125)` `lowerRight`
- 左：`(x-0.025, y+0.04375)` `lowerRight`
- 右：`(x+0.525, y+0.04375)` `lowerLeft`

## 安全

1. 任何清空/删除前，先检查活动视图的 `libName/cellName/viewName`，并确认路径/库/单元。
2. 大改前备份目标视图的 `sch.oa`（例如 `<PROJECT>/<lib>/<cell>/schematic/sch.oa`）。
3. 删除实例按名字白名单；删除图形按坐标包围盒，避免误删用户图形。
4. 修改后 `schCheck` + `dbSave`，报告错误/警告。
5. 不要改 SkillBridge 源码；需要适配时只写外层脚本/调用参数。

## 故障排查

- **连不上端口**：Virtuoso 重启后未重新 `load start_bridge.il`；或 `pyStartServer` 失败。看 `skillbridge_skill.log` / `skillbridge_server.log`。
- **调用卡住**：Virtuoso 有模态对话框或正在画线；让用户先按 Esc/完成当前操作。
- **`load` 报最后一行错误**：通常是脚本内部运行时错误；给 `.il` 加 `outfile`/`fprintf` 进度日志（用 `%s`），逐步定位。
- **`schCheck` 有 Floating net 警告**：引导线/悬空标签的预期警告；若需要消除，必须把对应引脚物理连到线上。
- **Python 路径找不到**：服务器可能没有系统 `python3`；让用户提供 PDK/工具自带的解释器路径，并确认可执行。

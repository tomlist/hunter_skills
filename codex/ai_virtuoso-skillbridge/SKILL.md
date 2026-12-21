---
name: ai_virtuoso-skillbridge
description: Operate a running Cadence Virtuoso GUI session over SSH with virtuoso-bridge-lite — run SKILL, create/edit schematics and symbols, run Maestro/Spectre simulations, and export waveforms. Use when the user asks to drive Virtuoso through virtuoso-bridge (not SkillBridge). Requires host=<IP or ssh alias>; ask the user for the server address when omitted — never assume a default; match the local ssh config and never request passwords at runtime.
---

# AI Virtuoso Bridge（virtuoso-bridge-lite）

通过 SSH 驱动目标服务器上部署的 **virtuoso-bridge-lite**，对正在运行的 Virtuoso GUI 会话执行 SKILL、原理图/符号编辑、Maestro/Spectre 仿真。

## 与 virtuoso-skillbridge 的区别

- 本 skill 使用 `virtuoso-bridge`（Arcadia-1/virtuoso-bridge-lite）的 daemon，**不是** unihd-cag 的 SkillBridge。
- 没有 `Workspace.open()`、没有 Unix socket；接口是 CLI / Python API / MCP。
- 两者互不共享端口、socket 和配置，不能混用。

## 服务器参数（必填，无默认值）

**参数格式**：`host=<IP|user@IP|ssh别名> [root=<远程安装目录>] <任务|check|install>`

- **没有默认服务器**。技能文件里不保存任何服务器地址。
- 用户没有给出 `host` 时：**先询问用户要连接的服务器地址**（IP / `user@IP` / ssh 别名），得到答复后再执行；不得猜测，也不得回退到任何内置地址。
- 把 `host=` / `root=` 翻译成命令行参数：`python vb.py --host <值> --root <值> ...`（`--host` 也可用环境变量 `AI_VB_HOST` 显式提供）。
- **host 解析规则**（`scripts/vb.py` 实现，未匹配即停止）：
  1. 读取本地 ssh config（默认 `~/.ssh/config`，可用 `--ssh-config`/`AI_VB_SSH_CONFIG` 覆盖，支持 `Include`）；
  2. 目标匹配某个 `Host` 模式（含 `fnmatch` 通配符）→ 直接使用该目标；
  3. 否则目标等于某条目的 `HostName` → 使用该条目的别名（保证 `Port`/`IdentityFile`/`ProxyJump` 生效）；
  4. 都没有匹配 → 退出并提示用户先配置 ssh config 和公钥免密登录。
- 所有 SSH/SCP 调用强制 `-o BatchMode=yes`：**运行期绝不索要密码/口令**，也不要把密码写进命令、文件或环境变量。

### 未匹配时的配置示例（用户在自己的终端执行一次）

```sshconfig
# ~/.ssh/config
Host <别名>
    HostName <服务器IP或域名>
    User <用户名>
    # Port 22
    # IdentityFile ~/.ssh/id_ed25519
```

```bash
ssh-copy-id -i ~/.ssh/id_ed25519.pub <用户名>@<服务器IP>   # 只需一次
ssh -o BatchMode=yes <别名> true                            # 验证无需密码
```

然后重试 `python vb.py --host <别名> check`。

## 运行前提（目标服务器）

- 目标机已部署 virtuoso-bridge-lite；安装根默认为 `~/tools/virtuoso-bridge`（venv 中有 `virtuoso-bridge` CLI），不同则用 `root=` / `--root` 指定。
- bridge 配置在目标机 `~/.virtuoso-bridge/.env`（本地模式 `VB_REMOTE_HOST=localhost`；`VB_STATE_DIR` 指向私有状态目录）。
- daemon 与正在运行的 Virtuoso 进程绑定；**Virtuoso 重启后**需重新执行 `vb.py start` 打印出的 CIW `load(...)` 行。
- 具体端口、daemon 状态以 `vb.py --host <host> status` 输出为准。
- 离线部署（无外网服务器）参考项目 `deploy/`：便携 Python + cp311 wheels + `install-server.sh`。

## 快速检查

```bash
python vb.py --host <host> resolve   # ssh config 匹配 + 免密连通性
python vb.py --host <host> check     # resolve + bridge status + eval "1+2" 冒烟测试
```

若 daemon 不在：`python vb.py --host <host> start`，把打印出的 `load("...")` 行交给用户在 Virtuoso CIW 里粘贴执行（不要自动注入共享 CIW）。

## 使用方式

### 1) 简单命令（均需 `--host`）

```bash
python vb.py --host <host> status
python vb.py --host <host> eval '(getCurrentTime)'
python vb.py --host <host> load task.il
python vb.py --host <host> doctor
```

等价裸命令（同样强制 BatchMode）：

```bash
ssh -o BatchMode=yes <host> \
  'cd ~/tools/virtuoso-bridge && ./venv/bin/virtuoso-bridge eval "(getCurrentTime)"'
```

### 2) 复杂任务：本地写 Python，由 vb.py 上传执行（推荐）

```bash
python vb.py --host <host> run task.py [args...]
```

服务器端用 venv python 执行，`~/.virtuoso-bridge/.env` 自动加载；脚本暂存在 `/tmp/ai_vb/`。

```python
# task.py
from virtuoso_bridge import VirtuosoClient

client = VirtuosoClient.from_env()
print(client.schematic.read("<LIB>", "<CELL>")["pins"])
```

### 3) MCP（可选，供 MCP 客户端长期使用）

```json
{
  "mcpServers": {
    "vb": {
      "command": "ssh",
      "args": ["-o", "BatchMode=yes", "<ssh别名或user@IP>",
               "<远程安装根>/venv/bin/python <远程安装根>/virtuoso-bridge-lite/mcp_server.py"]
    }
  }
}
```

## 常用操作速查

| 操作 | 入口 |
|---|---|
| 库 | `client.library.create/get/list/set_technology_library` |
| 原理图 | `client.schematic.create/modify/read/check_and_save` |
| 符号 | `client.symbol.generate_from_schematic / read_ports / create` |
| 版图 | `client.layout.*` |
| Maestro 仿真 | `open_gui_session → create_test → set_env_option(modelFiles) → set_analysis → save_setup → run_and_wait(check=True) → export_waveform` |
| Spectre 独立仿真 | `virtuoso_bridge.spectre.runner.SpectreSimulator` |
| 文档查询 | `virtuoso-bridge skill-find/doc-search` |

详细代码示例见 [references/api-examples.md](references/api-examples.md)。

## 已踩过的坑（务必遵守）

1. **地网 `gnd!`**：不要再给 `analogLib/gnd` 端子标另一个网名（schCheck 报 `Net "VSS" shorted to net "gnd!"`）。直接把地网标签写成 `gnd!`，不要放 gnd 符号。
2. **状态目录权限**：`~/.local/state` 若为组可写（如 0775）会被 bridge 安全检查拒绝（表现为 token 鉴权失败）；部署时应把 `VB_STATE_DIR` 指到私有目录（如 `~/.virtuoso-bridge/state`），勿删。
3. **Maestro 仿真必须 GUI session**：后台 `open_session` 不能可靠跑仿真；用 `open_gui_session` + `run_and_wait`。
4. **模型文件**：ADE 用 `maeSetEnvOption` 的 `modelFiles`（带 section，如 `tt`），文件路径用目标机上的绝对路径。
5. **analogLib 器件参数**：用 `dbReplaceProp(inst "model" "string" "nch")` 等设置；网表阶段按模型名引用，需要模型文件里有对应 `model <name> bsim3v3 ...` 定义。
6. **共享 CIW 属于用户**：不要自动点击/关闭未知对话框；删除、覆盖、重启 daemon 前先确认。
7. **schCheck 后必须 dbSave**（`client.schematic.create/modify` 编辑器退出时自动做并回读）。
8. **不要用 `dbOpenCellViewByType` 直接改 GUI 正在编辑的 cellview**；优先用 bridge 的 editor API。

## install / 更新（vendor 方式）

- `vendor/virtuoso-bridge-lite.tar.gz`：vendored 源码包（来源与校验见 `vendor/PROVENANCE.md`）。
- 目标机安装：`python vb.py --host <host> install`（已存在时拒绝覆盖；`--force` 会先备份旧目录）。
- **完全离线**的新机器：参考项目 `deploy/`（便携 Python 3.11.18 + cp311 wheels + `install-server.sh`）。
- 更新后需在 CIW 重新 load setup IL，让 daemon 使用新代码。

## 故障排查

| 现象 | 处理 |
|---|---|
| 未提供 `host` | **先询问用户服务器地址**，不要猜测或使用任何默认值；用户给出后再解析执行 |
| `未在 SSH 配置文件 ... 中找到匹配` | 按输出模板加 Host 块并配置公钥免密登录后重试；**不要让用户把密码贴进对话** |
| `passwordless : FAILED` | 公钥未生效 → 用户先 `ssh-copy-id`；网络不可达 → 检查 IP/端口/网络；agent 不做交互式登录 |
| `eval` 报 daemon/auth 错误 | Virtuoso 重启过 → `vb.py start`，在 CIW load 打印出的路径 |
| `No saved connection...` | 同上；或 `vb.py status --inspect-state` 看状态文件 |
| `Unsafe connection-state ancestor` | `.env` 里的 `VB_STATE_DIR` 被改掉，恢复到私有状态目录 |
| Maestro 报找不到 spectre | ADE 使用 Virtuoso 进程的 PATH；独立 Spectre 需要对应 Cadence 运行环境 |
| schCheck 报 short/未连接 | 检查网名标签是否与 `gnd!`/电源网冲突；用 `client.schematic.read` 回读 nets |

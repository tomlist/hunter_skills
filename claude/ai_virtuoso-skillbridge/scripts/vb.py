#!/usr/bin/env python3
"""Helper for the ai_virtuoso-skillbridge Claude skill.

Talks to the deployed virtuoso-bridge-lite over SSH. Runs on the client
(Windows or Linux), no local virtuoso-bridge install required.

Server selection:
  The server address is REQUIRED. Pass --host (or set AI_VB_HOST). The
  value may be an IP, a user@IP, or an ssh alias. There is no built-in
  default: when neither is given, the script stops and prints what to
  provide; it never prompts interactively for a password.

  The value MUST match a Host entry in the local ssh config (~/.ssh/config
  by default): either the query matches a Host pattern, or the query equals
  a block's HostName (the block's alias is then used). Without a match the
  script stops and prints setup instructions. All SSH/SCP calls use
  BatchMode=yes, so a password can never be requested while the agent runs.

Usage:
  python vb.py --host HOST [--root DIR] resolve   # show & verify the match
  python vb.py --host HOST check                  # resolve + status + smoke test
  python vb.py --host HOST status
  python vb.py --host HOST doctor
  python vb.py --host HOST start                  # prints the CIW load line
  python vb.py --host HOST eval '<SKILL expr>'
  python vb.py --host HOST load <file.il>
  python vb.py --host HOST run <script.py> [args]
  python vb.py --host HOST install [--force]

Environment overrides:
  AI_VB_HOST        ssh target (required unless --host is given)
  AI_VB_ROOT        remote install root (default ~/tools/virtuoso-bridge)
  AI_VB_TMP         remote temp dir (default /tmp/ai_vb)
  AI_VB_SSH_CONFIG  ssh config path (default ~/.ssh/config)
"""
from __future__ import annotations

import argparse
import fnmatch
import glob
import os
import shlex
import subprocess
import sys
import time

DEFAULT_ROOT = "~/tools/virtuoso-bridge"
DEFAULT_TMP = "/tmp/ai_vb"
DEFAULT_SSH_CONFIG = "~/.ssh/config"

BASE_SSH_OPTS = ["-o", "BatchMode=yes", "-o", "ConnectTimeout=10"]

# Resolved at startup by configure(); there is no default server.
HOST = ""
ROOT = DEFAULT_ROOT
TMP = DEFAULT_TMP
CLI = f"{ROOT}/venv/bin/virtuoso-bridge"
PY = f"{ROOT}/venv/bin/python"

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VENDOR_TGZ = os.path.join(SKILL_DIR, "vendor", "virtuoso-bridge-lite.tar.gz")


class UnconfiguredHost(Exception):
    """The target has no matching Host block in the ssh config."""


# ---------------------------------------------------------------------------
# ssh config resolution
# ---------------------------------------------------------------------------

def _parse_ssh_config(path: str) -> list[tuple[list[str], dict[str, str]]]:
    """Parse Host blocks (following Include) as (patterns, lowercase-options)."""
    blocks: list[tuple[list[str], dict[str, str]]] = []
    seen: set[str] = set()

    def read(file_path: str) -> None:
        file_path = os.path.abspath(os.path.expanduser(file_path))
        if file_path in seen or not os.path.isfile(file_path):
            return
        seen.add(file_path)
        current: dict[str, str] | None = None
        try:
            with open(file_path, encoding="utf-8", errors="replace") as stream:
                lines = stream.readlines()
        except OSError:
            return
        for raw in lines:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split(None, 1)
            key = parts[0].lower()
            value = parts[1].strip() if len(parts) > 1 else ""
            if key == "host":
                current = {}
                blocks.append((value.split(), current))
            elif key == "include":
                for pattern in shlex.split(value.replace("\\", "/")):
                    for include in glob.glob(os.path.expanduser(pattern)):
                        read(include)
            elif current is not None and value:
                current.setdefault(key, value)  # first obtained value wins

    read(path)
    return blocks


def _match_block(host: str, blocks) -> tuple[str, dict[str, str]] | None:
    """Return (ssh host token, matched block options) for *host*, or None."""
    host_lower = host.lower()
    # 1) host matches a concrete Host pattern (exact or wildcard)
    for patterns, options in blocks:
        concrete = [p for p in patterns if p != "*"]
        if not concrete:
            continue
        for pattern in concrete:
            if fnmatch.fnmatchcase(host_lower, pattern.lower()):
                return host, options
    # 2) host equals a block's HostName: use that block's first literal alias
    for patterns, options in blocks:
        hostname = options.get("hostname")
        if hostname and hostname.lower() == host_lower:
            literals = [p for p in patterns
                        if "*" not in p and "?" not in p and p != "*"]
            if literals:
                return literals[0], options
    return None


def _ssh_g(target: str) -> dict[str, str]:
    """Effective ssh configuration for *target* (ssh -G), or {} on failure."""
    try:
        proc = subprocess.run(["ssh", "-G", target], text=True,
                              capture_output=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return {}
    if proc.returncode != 0:
        return {}
    effective: dict[str, str] = {}
    for line in proc.stdout.splitlines():
        key, _, value = line.partition(" ")
        key = key.lower()
        if key in ("hostname", "user", "port", "identityfile", "proxyjump"):
            effective.setdefault(key, value.strip())
    return effective


def resolve_ssh_target(query: str, config_path: str) -> tuple[str, dict[str, str]]:
    """Resolve *query* to the ssh/scp target string to use.

    Raises UnconfiguredHost when no explicit Host block matches. Never
    prompts: the caller verifies with BatchMode afterwards.
    """
    user, sep, host = query.rpartition("@")
    blocks = _parse_ssh_config(config_path)
    matched = _match_block(host, blocks)
    if matched is None:
        raise UnconfiguredHost(
            f'no Host entry matches {host!r} in {os.path.expanduser(config_path)}')
    ssh_host, options = matched
    target = f"{user}@{ssh_host}" if sep else ssh_host
    effective = _ssh_g(target)
    if not effective:
        effective = {"hostname": options.get("hostname", host),
                     "user": user or options.get("user", ""),
                     "port": options.get("port", "22")}
    info = {
        "query": query,
        "config_path": os.path.normpath(os.path.expanduser(config_path)),
        "alias": ssh_host,
        "hostname": effective.get("hostname", ""),
        "user": user or effective.get("user", ""),
        "port": effective.get("port", "22"),
        # Only report an IdentityFile the matched block sets explicitly;
        # ssh -G also lists default ~/.ssh/id_* candidates.
        "identityfile": options.get("identityfile", ""),
        "proxyjump": options.get("proxyjump", "") or effective.get("proxyjump", ""),
    }
    return target, info


def print_missing_host() -> None:
    """Ask for a server address when none was supplied (no default)."""
    print("未指定 Virtuoso 服务器地址。", file=sys.stderr)
    print("", file=sys.stderr)
    print("请在调用时提供 host=<IP 或 ssh 别名>，例如：", file=sys.stderr)
    print("     host=1.2.3.4", file=sys.stderr)
    print("     host=user@1.2.3.4", file=sys.stderr)
    print("     host=<~/.ssh/config 中的别名>", file=sys.stderr)
    print("", file=sys.stderr)
    print("并确保本地 ~/.ssh/config 中有匹配的 Host 条目、已配置公钥免密登录", file=sys.stderr)
    print("（本 skill 运行期间不会提示输入任何密码）。", file=sys.stderr)
    print("", file=sys.stderr)
    print("重试：python vb.py --host <地址> check", file=sys.stderr)


def print_unconfigured(query: str, config_path: str) -> None:
    """Explain how to configure ssh access without ever asking a password."""
    user, sep, host = query.rpartition("@")
    login = user if sep else "your_user"
    example_alias = "eda"
    print(f"未在 SSH 配置文件 {os.path.expanduser(config_path)} 中找到匹配 "
          f"'{host or query}' 的主机条目。", file=sys.stderr)
    print("", file=sys.stderr)
    print("本 skill 运行期间不会索要密码（所有 SSH 调用强制 BatchMode=yes）。", file=sys.stderr)
    print("请先在本地终端完成一次性配置：", file=sys.stderr)
    print("", file=sys.stderr)
    print(f"1) 在 {os.path.expanduser(config_path)} 中加入：", file=sys.stderr)
    print(f"     Host {example_alias}", file=sys.stderr)
    print(f"         HostName {host or query}", file=sys.stderr)
    print(f"         User {login}", file=sys.stderr)
    print("         # Port 22", file=sys.stderr)
    print("         # IdentityFile ~/.ssh/id_ed25519", file=sys.stderr)
    print("", file=sys.stderr)
    print("2) 配置公钥免密登录（只需一次）：", file=sys.stderr)
    print(f"     ssh-copy-id -i ~/.ssh/id_ed25519.pub {login}@{host or query}",
          file=sys.stderr)
    print("   （Windows PowerShell 无 ssh-copy-id 时可用：）", file=sys.stderr)
    print(f'     type $env:USERPROFILE\\.ssh\\id_ed25519.pub | ssh {login}@{host or query} '
          '"mkdir -p ~/.ssh && cat >> ~/.ssh/authorized_keys"', file=sys.stderr)
    print("", file=sys.stderr)
    print("3) 验证无需密码：", file=sys.stderr)
    print(f"     ssh -o BatchMode=yes {example_alias} true", file=sys.stderr)
    print("", file=sys.stderr)
    print(f"然后重试：python vb.py --host {example_alias} check", file=sys.stderr)


# ---------------------------------------------------------------------------
# ssh/scp helpers (always passwordless)
# ---------------------------------------------------------------------------

def ssh(cmd: str, *, check: bool = False) -> subprocess.CompletedProcess:
    """Run a command on the bridge host, echoing its output."""
    proc = subprocess.run(["ssh", *BASE_SSH_OPTS, HOST, cmd],
                          text=True, capture_output=True)
    if proc.stdout:
        sys.stdout.write(proc.stdout)
    if proc.stderr:
        sys.stderr.write(proc.stderr)
    if proc.returncode == 255:
        sys.stderr.write(
            "\n[ssh] 连接/认证失败。本脚本不会提示输入密码；"
            "请确认公钥免密登录已配置（ssh -o BatchMode=yes <host> true）。\n")
    if check and proc.returncode != 0:
        raise SystemExit(f"remote command failed ({proc.returncode}): {cmd}")
    return proc


def scp(local: str, remote: str) -> None:
    proc = subprocess.run(
        ["scp", "-o", "BatchMode=yes", "-q", local, f"{HOST}:{remote}"],
        text=True, capture_output=True)
    if proc.returncode != 0:
        raise SystemExit(f"scp failed: {proc.stderr.strip()}")


def remote_tmp() -> None:
    ssh(f"mkdir -p {shlex.quote(TMP)}", check=True)


def passwordless_probe() -> subprocess.CompletedProcess:
    """Verify key-based login works without any interactive prompt."""
    return subprocess.run(["ssh", *BASE_SSH_OPTS, HOST, "true"],
                          text=True, capture_output=True)


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

def configure(host_arg: str | None, root_arg: str | None,
              config_arg: str | None) -> dict[str, str]:
    """Resolve the target and set module-level globals."""
    global HOST, ROOT, TMP, CLI, PY
    query = (host_arg or os.environ.get("AI_VB_HOST") or "").strip()
    if not query:
        print_missing_host()
        raise SystemExit(4)
    config_path = (config_arg or os.environ.get("AI_VB_SSH_CONFIG")
                   or DEFAULT_SSH_CONFIG)
    try:
        HOST, info = resolve_ssh_target(query, config_path)
    except UnconfiguredHost:
        print_unconfigured(query, config_path)
        raise SystemExit(3)
    ROOT = root_arg or os.environ.get("AI_VB_ROOT") or DEFAULT_ROOT
    TMP = os.environ.get("AI_VB_TMP") or DEFAULT_TMP
    CLI = f"{ROOT}/venv/bin/virtuoso-bridge"
    PY = f"{ROOT}/venv/bin/python"
    return info


def print_resolution(info: dict[str, str]) -> None:
    print(f"query        : {info['query']}")
    print(f"ssh config   : {info['config_path']}")
    print(f"Host entry   : {info['alias']}")
    print(f"ssh target   : {HOST}")
    print(f"effective    : user={info['user']} host={info['hostname']} "
          f"port={info['port']}")
    if info.get("identityfile"):
        print(f"identity     : {info['identityfile']}")
    if info.get("proxyjump"):
        print(f"proxyjump    : {info['proxyjump']}")


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------

def probe_failure_hint(stderr: str) -> str:
    text = (stderr or "").lower()
    if "permission denied" in text or "authentication" in text or "password" in text:
        return ("公钥免密登录未生效：请在本地终端用 ssh-copy-id 配置好后重试；"
                "本 skill 不会提示输入密码。")
    if ("timed out" in text or "refused" in text or "no route" in text
            or "could not resolve" in text):
        return "无法连接到该主机（网络不可达或端口错误），请确认 IP/端口/网络。"
    return "SSH 校验失败；请确认主机可达且公钥免密登录已配置（本 skill 不会提示输入密码）。"


def cmd_resolve(args) -> int:
    info = configure(args.host, args.root, args.ssh_config)
    print_resolution(info)
    sys.stdout.flush()
    probe = passwordless_probe()
    if probe.returncode == 0:
        print("passwordless : OK (BatchMode key login works)")
        return 0
    print("passwordless : FAILED", file=sys.stderr)
    if probe.stderr.strip():
        print(probe.stderr.strip(), file=sys.stderr)
    print(probe_failure_hint(probe.stderr), file=sys.stderr)
    return 1


def cmd_check(args) -> int:
    info = configure(args.host, args.root, args.ssh_config)
    print_resolution(info)
    sys.stdout.flush()
    probe = passwordless_probe()
    if probe.returncode != 0:
        print("passwordless : FAILED", file=sys.stderr)
        if probe.stderr.strip():
            print(probe.stderr.strip(), file=sys.stderr)
        print(probe_failure_hint(probe.stderr), file=sys.stderr)
        return 1
    print("passwordless : OK")
    print(f"== bridge on {HOST} ==")
    status = ssh(f"cd {ROOT} && {CLI} status 2>&1")
    print("== smoke test: eval '1+2' ==")
    smoke = ssh(f"cd {ROOT} && {CLI} eval {shlex.quote('1+2')} 2>&1")
    if smoke.returncode != 0 or '"status": "success"' not in (smoke.stdout or ""):
        print("\nDaemon unreachable. Run: python vb.py start", file=sys.stderr)
        print('Then paste the printed load("...") line into the Virtuoso CIW.', file=sys.stderr)
        return 1
    return 0 if status.returncode == 0 else 1


def cmd_status(args) -> int:
    configure(args.host, args.root, args.ssh_config)
    return ssh(f"cd {ROOT} && {CLI} status 2>&1").returncode


def cmd_doctor(args) -> int:
    configure(args.host, args.root, args.ssh_config)
    return ssh(f"cd {ROOT} && timeout 120 {CLI} doctor 2>&1").returncode


def cmd_start(args) -> int:
    configure(args.host, args.root, args.ssh_config)
    r = ssh(f"cd {ROOT} && {CLI} start 2>&1")
    if r.returncode == 0 and "load(" in (r.stdout or ""):
        print("\nIf the daemon is not loaded in the CIW yet, paste the load(...) line")
        print("above into the Virtuoso CIW (once per Virtuoso session).")
    return r.returncode


def cmd_eval(args) -> int:
    configure(args.host, args.root, args.ssh_config)
    return ssh(f"cd {ROOT} && {CLI} eval {shlex.quote(args.expression)} 2>&1").returncode


def cmd_load(args) -> int:
    configure(args.host, args.root, args.ssh_config)
    if not os.path.isfile(args.file):
        print(f"file not found: {args.file}", file=sys.stderr)
        return 2
    remote_tmp()
    remote = f"{TMP}/{int(time.time())}_{os.path.basename(args.file)}"
    scp(args.file, remote)
    return ssh(f"cd {ROOT} && {CLI} load {shlex.quote(remote)} 2>&1").returncode


def cmd_run(args) -> int:
    configure(args.host, args.root, args.ssh_config)
    if not os.path.isfile(args.script):
        print(f"file not found: {args.script}", file=sys.stderr)
        return 2
    remote_tmp()
    remote = f"{TMP}/{int(time.time())}_{os.path.basename(args.script)}"
    scp(args.script, remote)
    extra = " ".join(shlex.quote(a) for a in args.args)
    return ssh(f"cd {ROOT} && {PY} {shlex.quote(remote)} {extra} 2>&1").returncode


def cmd_install(args) -> int:
    configure(args.host, args.root, args.ssh_config)
    if not os.path.isfile(VENDOR_TGZ):
        print(f"vendor tarball missing: {VENDOR_TGZ}", file=sys.stderr)
        return 1
    remote_tmp()
    remote = f"{TMP}/virtuoso-bridge-lite.tar.gz"
    scp(VENDOR_TGZ, remote)

    exists = ssh(f"test -d {ROOT}/virtuoso-bridge-lite && echo yes || echo no")
    installed = "yes" in (exists.stdout or "")
    if installed and not args.force:
        print(f"already installed at {ROOT}/virtuoso-bridge-lite (use --force to replace)")
        return 0
    if installed:
        backup = f"{ROOT}/virtuoso-bridge-lite.bak-{time.strftime('%Y%m%d%H%M%S')}"
        ssh(f"mv {ROOT}/virtuoso-bridge-lite {backup}", check=True)
        print(f"previous checkout moved to {backup}")
    ssh(f"mkdir -p {ROOT}/virtuoso-bridge-lite", check=True)
    ssh(f"tar -xzf {shlex.quote(remote)} -C {ROOT}/virtuoso-bridge-lite", check=True)
    r = ssh(f"{PY} -m pip install --no-index --no-build-isolation -e {ROOT}/virtuoso-bridge-lite 2>&1")
    if r.returncode == 0:
        print("installed. Reload the CIW setup IL so the daemon runs the new code.")
    return r.returncode


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--host", default=argparse.SUPPRESS, metavar="HOST",
                        help="Virtuoso 服务器（必填）：IP、user@IP 或 ssh 别名（须在 ssh config 中配置）")
    common.add_argument("--root", default=argparse.SUPPRESS, metavar="DIR",
                        help="远程安装根目录（默认 ~/tools/virtuoso-bridge）")
    common.add_argument("--ssh-config", default=argparse.SUPPRESS, metavar="FILE",
                        help="ssh config 路径（默认 ~/.ssh/config）")

    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--host", default=None, metavar="HOST", help=argparse.SUPPRESS)
    parser.add_argument("--root", default=None, metavar="DIR", help=argparse.SUPPRESS)
    parser.add_argument("--ssh-config", default=None, metavar="FILE", help=argparse.SUPPRESS)
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("resolve", parents=[common],
                   help="显示 ssh config 匹配与免密连通性").set_defaults(func=cmd_resolve)
    sub.add_parser("check", parents=[common],
                   help="resolve + bridge status + SKILL 冒烟测试").set_defaults(func=cmd_check)
    sub.add_parser("status", parents=[common],
                   help="bridge status").set_defaults(func=cmd_status)
    sub.add_parser("doctor", parents=[common],
                   help="read-only health check").set_defaults(func=cmd_doctor)
    sub.add_parser("start", parents=[common],
                   help="prepare local daemon and print CIW load line").set_defaults(func=cmd_start)

    p_eval = sub.add_parser("eval", parents=[common], help="evaluate one SKILL expression")
    p_eval.add_argument("expression")
    p_eval.set_defaults(func=cmd_eval)

    p_load = sub.add_parser("load", parents=[common], help="load a local .il file in Virtuoso")
    p_load.add_argument("file")
    p_load.set_defaults(func=cmd_load)

    p_run = sub.add_parser("run", parents=[common], help="upload and run a Python script on the server")
    p_run.add_argument("script")
    p_run.add_argument("args", nargs=argparse.REMAINDER)
    p_run.set_defaults(func=cmd_run)

    p_install = sub.add_parser("install", parents=[common],
                               help="deploy vendor/virtuoso-bridge-lite.tar.gz")
    p_install.add_argument("--force", action="store_true",
                           help="replace an existing checkout (backup kept)")
    p_install.set_defaults(func=cmd_install)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())

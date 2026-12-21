#!/usr/bin/env bash
# Install unmodified SkillBridge 1.8.0 on a Virtuoso server and generate the
# CIW start script.
#
# Run inside WSL (recommended) or any machine with SSH access:
#   wsl.exe -d <WSL_DISTRO> -- bash <skill-dir>/scripts/install_skillbridge.sh \
#     --host <HOST> --user <USER> --project <PROJECT> --python <PYTHON> [--tcp]
#
# Default mode is a Unix socket (fastest when the client runs on the same
# server). Use --tcp only for remote/MCP access.
#
# If an option is omitted and stdin is a terminal, the script prompts for it.
# If stdin is not a terminal, missing values are an error.
#
# Environment equivalents:
#   SKILLBRIDGE_HOST, SKILLBRIDGE_USER, SKILLBRIDGE_PROJECT,
#   SKILLBRIDGE_DIR (override install dir), SKILLBRIDGE_PYTHON,
#   SKILLBRIDGE_MODE (unix|tcp), SKILLBRIDGE_PORT
set -euo pipefail

usage() {
  cat <<'EOF'
Usage: install_skillbridge.sh [--host HOST] [--user USER] [--project DIR]
       [--python PATH] [--tcp] [--port PORT] [--dir DIR]

  --host     server hostname or IP
  --user     SSH login user
  --project  project root on the server (SkillBridge goes in <project>/skillbridge)
  --python   Python interpreter on the server (3.8+)
  --tcp      use TCP instead of the default Unix socket
  --port     TCP port when --tcp is used (default 7777)
  --dir      override the install directory (default <project>/skillbridge)

Default mode is Unix socket (recommended when the client runs on the same
server). Use --tcp only for remote/MCP access.
EOF
}

HOST="${SKILLBRIDGE_HOST:-}"
USER_NAME="${SKILLBRIDGE_USER:-}"
PROJECT_DIR="${SKILLBRIDGE_PROJECT:-}"
PYTHON="${SKILLBRIDGE_PYTHON:-}"
MODE="${SKILLBRIDGE_MODE:-}"
PORT="${SKILLBRIDGE_PORT:-}"
REMOTE_DIR="${SKILLBRIDGE_DIR:-}"

while [ $# -gt 0 ]; do
  case "$1" in
    --host) HOST="$2"; shift 2 ;;
    --user) USER_NAME="$2"; shift 2 ;;
    --project) PROJECT_DIR="$2"; shift 2 ;;
    --python) PYTHON="$2"; shift 2 ;;
    --tcp) MODE="tcp"; shift ;;
    --unix) MODE="unix"; shift ;;
    --port) PORT="$2"; shift 2 ;;
    --dir) REMOTE_DIR="$2"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown argument: $1" >&2; usage; exit 2 ;;
  esac
done

if [ -t 0 ]; then
  [ -n "$HOST" ] || read -rp "Server address (hostname or IP): " HOST
  [ -n "$USER_NAME" ] || read -rp "Username: " USER_NAME
  [ -n "$PROJECT_DIR" ] || read -rp "Project path on server (e.g. /home/user/work/project): " PROJECT_DIR
  [ -n "$PYTHON" ] || read -rp "Python interpreter on server (3.8+): " PYTHON
  if [ -z "$MODE" ]; then
    read -rp "Connection mode: unix socket (recommended) or tcp? [unix]: " MODE
  fi
  if [ "${MODE:-unix}" = "tcp" ] && [ -z "$PORT" ]; then
    read -rp "TCP port [7777]: " PORT
  fi
fi

MODE="${MODE:-unix}"
case "$MODE" in
  unix|tcp) ;;
  *) echo "ERROR: unsupported mode '$MODE' (use unix or tcp)" >&2; exit 2 ;;
esac
if [ "$MODE" = "tcp" ]; then
  PORT="${PORT:-7777}"
fi

if [ -z "$HOST" ] || [ -z "$USER_NAME" ] || [ -z "$PROJECT_DIR" ] || [ -z "$PYTHON" ]; then
  echo "ERROR: --host, --user, --project and --python are required." >&2
  echo "       (Interactive terminal was not available for prompting.)" >&2
  usage >&2
  exit 2
fi

PROJECT_DIR="${PROJECT_DIR%/}"
REMOTE_DIR="${REMOTE_DIR:-$PROJECT_DIR/skillbridge}"
REMOTE_DIR="${REMOTE_DIR%/}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILL_DIR="$(dirname "$SCRIPT_DIR")"
TARBALL="$SKILL_DIR/vendor/skillbridge-1.8.0.tar.gz"
EXPECTED_SHA256="d1c1972bc03725ffed32914cc33b7a9d715b76db9bdbbcff18ac1f15fc38dcca"

if [ ! -f "$TARBALL" ]; then
  echo "ERROR: original skillbridge sdist not found at $TARBALL" >&2
  exit 1
fi
if ! command -v sha256sum >/dev/null 2>&1; then
  echo "ERROR: sha256sum is required to verify the original sdist." >&2
  exit 1
fi
ACTUAL_SHA256="$(sha256sum "$TARBALL" | awk '{print $1}')"
if [ "$ACTUAL_SHA256" != "$EXPECTED_SHA256" ]; then
  echo "ERROR: SHA-256 mismatch for $TARBALL" >&2
  echo "  expected: $EXPECTED_SHA256" >&2
  echo "  actual:   $ACTUAL_SHA256" >&2
  exit 1
fi

EXTRACT_DIR="$(mktemp -d)"
trap 'rm -rf "$EXTRACT_DIR"' EXIT
tar -xzf "$TARBALL" -C "$EXTRACT_DIR"
VENDOR="$EXTRACT_DIR/skillbridge-1.8.0"

if [ ! -d "$VENDOR/skillbridge" ]; then
  echo "ERROR: extracted sdist does not contain skillbridge/" >&2
  exit 1
fi

echo "=== SkillBridge install ==="
echo "host:       $USER_NAME@$HOST"
echo "project:    $PROJECT_DIR"
echo "install in: $REMOTE_DIR"
echo "mode:       $MODE"
if [ "$MODE" = "tcp" ]; then
  echo "tcp port:   $PORT"
else
  echo "socket:     /tmp/skill-server-default.sock"
fi
echo "python:     $PYTHON"
echo "sdist:      $TARBALL (SHA-256 verified)"

ssh "$USER_NAME@$HOST" "test -d '$PROJECT_DIR'" || {
  echo "ERROR: project directory does not exist on the server: $PROJECT_DIR" >&2
  exit 1
}
ssh "$USER_NAME@$HOST" "test -x '$PYTHON'" || {
  echo "ERROR: Python interpreter is missing or not executable: $PYTHON" >&2
  echo "       On the server, try: which python3 / which python" >&2
  exit 1
}
if ssh "$USER_NAME@$HOST" "test -f '$PROJECT_DIR/cds.lib'"; then
  echo "cds.lib:    $PROJECT_DIR/cds.lib"
else
  echo "WARNING: $PROJECT_DIR/cds.lib not found; library names may not resolve." >&2
fi

ssh "$USER_NAME@$HOST" "mkdir -p '$REMOTE_DIR'"

echo "--- copying server files and client package ---"
scp -q "$VENDOR/skillbridge/server/python_server.il" \
       "$VENDOR/skillbridge/server/python_server.py" \
       "$USER_NAME@$HOST:$REMOTE_DIR/"
scp -qr "$VENDOR/skillbridge" "$USER_NAME@$HOST:$REMOTE_DIR/"

if scp -q "$SCRIPT_DIR/sb.py" "$USER_NAME@$HOST:/tmp/skillbridge_probe/sb.py" 2>/dev/null; then
  :
else
  ssh "$USER_NAME@$HOST" "mkdir -p /tmp/skillbridge_probe"
  scp -q "$SCRIPT_DIR/sb.py" "$USER_NAME@$HOST:/tmp/skillbridge_probe/sb.py"
fi

echo "--- generating start_bridge.il ---"
TMP_IL="$(mktemp)"
python3 - "$TMP_IL" "$REMOTE_DIR" "$MODE" "$PORT" "$PYTHON" <<'PY'
import sys

out, remote, mode, port, py = sys.argv[1:6]
lines = []
if mode == "tcp":
    lines.append('printf("=== Starting SkillBridge on TCP port %s ===\\n")' % port)
    lines.append('load("%s/python_server.il")' % remote)
    lines.append('pyStartServer(?id "%s" ?forceTcp t ?python "%s")' % (port, py))
else:
    lines.append('printf("=== Starting SkillBridge on Unix socket ===\\n")')
    lines.append('load("%s/python_server.il")' % remote)
    lines.append('pyStartServer(?python "%s")' % py)
lines.append('printf("=== SkillBridge start requested; check with pyStartServer.ipc ===\\n")')
open(out, "w", encoding="utf-8").write("\n".join(lines) + "\n")
PY
scp -q "$TMP_IL" "$USER_NAME@$HOST:$REMOTE_DIR/start_bridge.il"
rm -f "$TMP_IL"

echo "--- verifying remote Python ---"
scp -q "$SCRIPT_DIR/verify_skillbridge_install.py" "$USER_NAME@$HOST:$REMOTE_DIR/"
ssh "$USER_NAME@$HOST" "'$PYTHON' --version"
ssh "$USER_NAME@$HOST" "cd '$REMOTE_DIR' && '$PYTHON' -m py_compile python_server.py"
ssh "$USER_NAME@$HOST" "cd '$REMOTE_DIR' && '$PYTHON' verify_skillbridge_install.py"

echo "--- checking bridge ---"
if [ "$MODE" = "tcp" ]; then
  CHECK_CMD="timeout 2 bash -c '</dev/tcp/127.0.0.1/$PORT'"
  TARGET="127.0.0.1:$PORT"
  PING_ENV="SKILLBRIDGE_FORCE_TCP=1 SKILLBRIDGE_PORT='$PORT'"
else
  CHECK_CMD="test -S /tmp/skill-server-default.sock"
  TARGET="/tmp/skill-server-default.sock"
  PING_ENV=""
fi

if ssh "$USER_NAME@$HOST" "$CHECK_CMD" 2>/dev/null; then
  echo "SkillBridge is already listening ($TARGET)."
  echo "Verifying existing bridge:"
  ssh "$USER_NAME@$HOST" "cd '$PROJECT_DIR' && SKILLBRIDGE_HOME='$REMOTE_DIR' $PING_ENV '$PYTHON' -I /tmp/skillbridge_probe/sb.py ping"
else
  cat <<EOF

Next steps (must be done in the running Virtuoso GUI):
  1) In the Virtuoso CIW, execute:
       load("$REMOTE_DIR/start_bridge.il")
  2) Wait until it returns, then verify on the server:
       cd "$PROJECT_DIR"
       SKILLBRIDGE_HOME="$REMOTE_DIR" $PING_ENV "$PYTHON" -I /tmp/skillbridge_probe/sb.py ping
  3) If you see "server is already running", first run:
       pyKillServer
     then load the start script again.

Mode: $MODE. Unix socket is recommended when the client runs on the same
server; use --tcp only for remote/MCP access.
EOF
fi

#!/usr/bin/env python3
"""Minimal SkillBridge client for a Virtuoso server.

Run this ON the server (with the Python interpreter the install step used):
  <PYTHON> -I sb.py <command>

Environment:
  SKILLBRIDGE_HOME          directory containing the skillbridge package (required)
  SKILLBRIDGE_WORKSPACE_ID  Unix socket id (default: "default", i.e. /tmp/skill-server-default.sock)
  SKILLBRIDGE_FORCE_TCP     set to 1/true/yes to use TCP instead of the Unix socket
  SKILLBRIDGE_PORT          TCP port when SKILLBRIDGE_FORCE_TCP is enabled (default: 7777)

Commands:
  ping                 check the bridge (SKILL (plus 3 4) -> 7)
  active               print active cellview and counts
  instances            list instances (name, master, xy, orient, m)
  nets                 list nets and connected instance terminals
  check                run schCheck on the active cellview
  save                 dbSave the active cellview
  load <file.il>       load a SKILL file in the live session
  eval <skill expr>    evaluate one SKILL expression
"""
import os
import sys

SKILLBRIDGE_HOME = os.environ.get("SKILLBRIDGE_HOME")
WORKSPACE_ID = os.environ.get("SKILLBRIDGE_WORKSPACE_ID") or None
PORT = os.environ.get("SKILLBRIDGE_PORT", "7777")
FORCE_TCP = os.environ.get("SKILLBRIDGE_FORCE_TCP", "").strip().lower() in (
    "1", "true", "yes", "on")

if not SKILLBRIDGE_HOME:
    print(
        "ERROR: SKILLBRIDGE_HOME is required and must point to the directory "
        "containing the skillbridge package (e.g. <project>/skillbridge).",
        file=sys.stderr,
    )
    sys.exit(2)

sys.path.insert(0, SKILLBRIDGE_HOME)
from skillbridge import Workspace  # noqa: E402


def open_workspace():
    if FORCE_TCP:
        return Workspace.open(PORT, force_tcp=True)
    # Linux: Unix socket /tmp/skill-server-<id>.sock
    return Workspace.open(WORKSPACE_ID)


def active_cv(ws):
    cv = ws.ge.get_edit_cell_view()
    if cv is None:
        raise RuntimeError("no active cellview in Virtuoso")
    print("CV: %s %s %s" % (cv.libName, cv.cellName, cv.viewName))
    return cv


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    cmd = sys.argv[1]
    ws = open_workspace()

    if cmd == "ping":
        print("SKILL (plus 3 4) =", ws["plus"](3, 4))
        return 0

    if cmd == "load":
        if len(sys.argv) < 3:
            print("usage: sb.py load <file.il>")
            return 2
        print("LOAD:", ws["load"](sys.argv[2]))
        return 0

    if cmd == "eval":
        if len(sys.argv) < 3:
            print("usage: sb.py eval '<skill expression>'")
            return 2
        print(ws["evalstring"](" ".join(sys.argv[2:])))
        return 0

    cv = active_cv(ws)
    if cmd == "active":
        print("instances:", len(cv.instances or []))
        print("shapes:", len(cv.shapes or []))
        print("nets:", len(cv.nets or []))
        print("check:", ws.sch.check(cv))
    elif cmd == "instances":
        for i in (cv.instances or []):
            print("%-8s %-22s %-6s xy=%s orient=%s m=%s"
                  % (i.name, "%s/%s/%s" % (i.libName, i.cellName, i.viewName),
                     "", i.xy, i.orient, i.m))
    elif cmd == "nets":
        for n in (cv.nets or []):
            terms = []
            for it in (n.instTerms or []):
                try:
                    terms.append("%s/%s" % (it.inst.name, it.name))
                except Exception:  # noqa: BLE001
                    terms.append("?")
            print("%-8s %s" % (n.name, terms))
    elif cmd == "check":
        print("CHECK:", ws.sch.check(cv))
    elif cmd == "save":
        print("SAVE:", ws.db.save(cv))
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

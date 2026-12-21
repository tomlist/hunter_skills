#!/usr/bin/env python3
"""Install Cadence Virtuoso schematic drawing rules into a project.

Copies assets/sch_rules.md into the target directory and references it from
CLAUDE.md / AGENTS.md so AI agents read the rules before drawing schematics.

Usage:
  python install_rules.py [TARGET_DIR]

TARGET_DIR defaults to the current working directory.

Behavior (idempotent, existing content is preserved):
  - <target>/sch_rules.md:
      missing            -> created
      identical          -> left untouched
      different          -> backed up to sch_rules.md.bak-<timestamp>, then
                            overwritten with the bundled version
  - Reference section (managed markers "<!-- schematic-rules:begin/end -->"):
      existing section   -> refreshed in place with the bundled version
      CLAUDE.md exists   -> appended there
      elif AGENTS.md exists -> appended there; creates CLAUDE.md with
                               "@AGENTS.md" when CLAUDE.md is missing
      else               -> creates AGENTS.md with the section and CLAUDE.md
                            containing "@AGENTS.md"

Exit codes: 0 success, 2 bad arguments/target, 1 unexpected I/O error.
"""
from __future__ import annotations

import os
import shutil
import sys
import time
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_DIR = SCRIPT_DIR.parent
RULES_SRC = SKILL_DIR / "assets" / "sch_rules.md"

SECTION = """<!-- schematic-rules:begin -->
## Schematic drawing rules (must follow)

Before creating or editing Cadence Virtuoso schematics or symbols (via
virtuoso-bridge, SkillBridge, or SKILL scripts), read and follow
[`sch_rules.md`](sch_rules.md) in this directory.

Hard rules:

- 0.0625 grid for every coordinate (instance xy, wire endpoints, label
  anchors, dot centers, symbol pin centers, box corners).
- Pins: inputs on the left, outputs on the right, power (VDD) on top,
  ground (VSS/GND) on the bottom; schematic and symbol pins agree.
- Device spacing: adjacent device centers are 2x device width apart
  horizontally and 2x device height apart vertically (snapped to the
  0.0625 grid).
- PMOS above, NMOS below; power/ground pins each get their own short stub +
  net label (never wired together).
- T-junctions get a dot; no 4-way dots; crossing wires must not have an
  endpoint on the other wire.
- Logic-gate symbols follow section H: top-left 100x100 coordinate space,
  pins A/B/Y (input left, output right), inversion bubbles at the output,
  extra input-side curve for XOR/XNOR.
- Verify device/net/port/grid + schCheck before saving.
<!-- schematic-rules:end -->
"""

REFERENCE_MARKER = "sch_rules.md"


def install_rules_file(target: Path) -> tuple[Path, str]:
    """Create/update <target>/sch_rules.md; return (path, status text)."""
    source_text = RULES_SRC.read_text(encoding="utf-8")
    destination = target / "sch_rules.md"
    if destination.exists():
        old_text = destination.read_text(encoding="utf-8", errors="replace")
        if old_text == source_text:
            return destination, "unchanged"
        backup = destination.with_name(
            f"sch_rules.md.bak-{time.strftime('%Y%m%d%H%M%S')}")
        shutil.copy2(destination, backup)
        destination.write_text(source_text, encoding="utf-8")
        return destination, f"updated (backup: {backup.name})"
    destination.write_text(source_text, encoding="utf-8")
    return destination, "created"


BEGIN_MARKER = "<!-- schematic-rules:begin -->"
END_MARKER = "<!-- schematic-rules:end -->"


def _managed_section(text: str) -> str | None:
    """Return the marker-delimited section already present in *text*."""
    start = text.find(BEGIN_MARKER)
    end = text.find(END_MARKER)
    if start == -1 or end == -1 or end < start:
        return None
    return text[start:end + len(END_MARKER)]


def update_reference(path: Path) -> str:
    """Append the managed section, or refresh it in place when markers exist."""
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    current = _managed_section(text)
    if current is not None:
        if current.strip() == SECTION.strip():
            return "already up to date"
        path.write_text(text.replace(current, SECTION.rstrip("\n"), 1),
                        encoding="utf-8")
        return "section updated"
    if REFERENCE_MARKER in text:  # legacy plain mention without markers
        return "already referenced (unmarked; left untouched)"
    if text and not text.endswith("\n"):
        text += "\n"
    if text:
        text += "\n"
    path.write_text(text + SECTION + "\n", encoding="utf-8")
    return "referenced"


def install(target: Path) -> int:
    rules_path, rules_status = install_rules_file(target)
    print(f"[rules]  {rules_path}  -> {rules_status}")

    claude = target / "CLAUDE.md"
    agents = target / "AGENTS.md"
    texts = {
        path: path.read_text(encoding="utf-8", errors="replace")
        if path.is_file() else ""
        for path in (claude, agents)
    }

    owners = [path for path in (claude, agents) if _managed_section(texts[path]) is not None]
    if owners:
        for path in owners:
            print(f"[ref]    {path}  -> {update_reference(path)}")
        if agents in owners and not claude.exists():
            claude.write_text("@AGENTS.md\n", encoding="utf-8")
            print(f"[ref]    {claude}  -> created (imports @AGENTS.md)")
        return 0

    if any(REFERENCE_MARKER in text for text in texts.values()):
        # Plain mention without managed markers: do not duplicate it.
        for path in (claude, agents):
            if REFERENCE_MARKER in texts[path]:
                print(f"[ref]    {path}  -> already referenced (unmarked; left untouched)")
        if not claude.exists() and REFERENCE_MARKER in texts[agents]:
            claude.write_text("@AGENTS.md\n", encoding="utf-8")
            print(f"[ref]    {claude}  -> created (imports @AGENTS.md)")
        return 0

    if claude.exists():
        print(f"[ref]    {claude}  -> {update_reference(claude)}")
    elif agents.exists():
        print(f"[ref]    {agents}  -> {update_reference(agents)}")
        claude.write_text("@AGENTS.md\n", encoding="utf-8")
        print(f"[ref]    {claude}  -> created (imports @AGENTS.md)")
    else:
        agents.write_text("# Project Agent Notes\n\n" + SECTION + "\n",
                          encoding="utf-8")
        print(f"[ref]    {agents}  -> created with rules reference")
        claude.write_text("@AGENTS.md\n", encoding="utf-8")
        print(f"[ref]    {claude}  -> created (imports @AGENTS.md)")

    print("[done]   schematic drawing rules installed.")
    print("         Read sch_rules.md and follow it before drawing schematics.")
    return 0


def main(argv: list[str]) -> int:
    if len(argv) > 2:
        print(__doc__, file=sys.stderr)
        return 2
    target = Path(argv[1]).expanduser().resolve() if len(argv) == 2 else Path.cwd()
    if not target.is_dir():
        print(f"target directory does not exist: {target}", file=sys.stderr)
        return 2
    if not RULES_SRC.is_file():
        print(f"bundled rules missing: {RULES_SRC}", file=sys.stderr)
        return 1
    try:
        return install(target)
    except OSError as exc:
        print(f"install failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))

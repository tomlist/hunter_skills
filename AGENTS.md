# AGENTS.md

Guidance for agents working in this repository. DeepSeek Harness reads this file directly, Claude Code reads `CLAUDE.md` (which imports this file with `@AGENTS.md`), and Codex keeps its own configuration under `codex/`.

## Repository layout

This repository collects custom agent skills. A skill is a directory with a `SKILL.md` definition and an optional `scripts/` bundle:

| Tree | Target | Install root |
|------|--------|--------------|
| `claude/<name>/` | Claude Code | `~/.claude/skills/` |
| `codex/<name>/` | Codex | Codex skill root |
| `deepseek/<name>/` | DeepSeek Harness | `~/.dsh/skills/` |

`claude/` is the source of truth. `codex/` and `deepseek/` are derived from it and must be re-synced when a Claude skill changes.

## Skills inventory

| Skill | Scripts | Description |
|-------|---------|-------------|
| `ai-virtuoso-skillbridge` | Python (`vb.py`) | Drive a running Cadence Virtuoso session over SSH with virtuoso-bridge-lite |
| `changelog` | — | Create or update `doc/changelog.txt` from git history |
| `cl` | — | Copy the platform guidance file (`CLAUDE.md` / `AGENTS.md` / `CODEX.md`) into the current project |
| `git-add-commit` | — | Stage and commit with Uno Conventional Commits |
| `go` | — | Execute pending tasks from `task.yaml` |
| `keil` | — | Build and flash Keil MDK projects |
| `pdf` | Python (8 scripts) | Full PDF manipulation suite |
| `pdf-reading` | — | Read and extract content from PDFs |
| `pyenv` | — | Python virtual environment management |
| `reverse-netlist-to-schematic` | Python templates | Reverse flat SPICE/CDL netlists into Virtuoso schematics |
| `schematic-rules` | Python (`install_rules.py`) | Install Virtuoso schematic drawing rules (`sch_rules.md`) into a project |
| `stm32cubeide-build` | PowerShell | Build STM32CubeIDE projects |
| `stm32cubeide-flash` | PowerShell | Flash firmware via OpenOCD |
| `stm32cubeide-uart-verify` | PowerShell | Verify UART output against patterns |
| `stm32mp135-build-flash` | PS + Python | Build, reset, flash and monitor STM32MP135 (Cortex-A7) firmware via the `do.ps1` pipeline |
| `utf8-convert` | PowerShell | Convert files to UTF-8 encoding |
| `virtuoso-skillbridge` | Python + shell (vendored SkillBridge 1.8.0) | Connect to and edit a running Virtuoso schematic via SkillBridge |
| `vscode-cpp-tag` | Python | Generate VS Code C++ IntelliSense configs |

The Claude directory keeps the underscore names `stm32mp135_build_flash`, `ai_virtuoso-skillbridge`, and `schematic_rules`; every derived tree must use the kebab-case name.

## DSH skill format

DSH discovers skills at `<root>/<name>/SKILL.md` (or a flat `<root>/<name>.md`), **one level deep**, under these roots in priority order:

1. `<project-root>/.dsh/skills` — project root is the nearest `.git` ancestor
2. `<project-root>/.agents/skills`
3. configured `customSkillDirs`
4. `~/.dsh/skills`
5. `~/.agents/skills`

Requirements and pitfalls:

- Frontmatter must be valid YAML with a `name` and a `description`. A missing or unparsable frontmatter makes the skill disappear **silently**.
- `name` must match `^[a-z0-9]+(-[a-z0-9]+)*$` (kebab-case). Underscores and capitals are rejected.
- Quote the `description` when it contains `: ` (for example `Usage: /foo`). A bare scalar with colon-space is invalid YAML and drops the whole skill. The generated `deepseek/` tree quotes every description.
- Optional keys: `whenToUse`, `disable-model-invocation`, `user-invocable`. Unknown keys such as `license` or `allowed-tools` are ignored.
- The description shown in the model catalog is capped at 500 characters; keep routing-critical wording at the start.
- Body paths are resolved against the skill base directory that DSH injects. Use `<skill-dir>` placeholders (for example `<skill-dir>\scripts\build.ps1`), never absolute `~/.claude/skills/...` paths.
- DSH has no `$ARGUMENTS` substitution; arguments arrive as ordinary text in the user message.

## Syncing skills

### Claude Code and this repository

Copy a skill into `claude/` from `~/.claude/skills/` when importing it here, and copy changes back to `~/.claude/skills/` for Claude Code to pick them up.

### `claude/` to `deepseek/`

1. Copy the changed skill directory, renaming it to kebab-case if needed (`stm32mp135_build_flash` became `stm32mp135-build-flash`).
2. Quote the `description` and fix its `name` field to match the directory.
3. Replace machine-specific script paths with `<skill-dir>`.
4. Validate before installing:

```bash
python3 - <<'EOF'
import glob, re, yaml
for f in sorted(glob.glob('deepseek/*/SKILL.md')):
    fm = re.match(r'^---\n(.*?)\n---\n', open(f, encoding='utf-8').read(), re.S).group(1)
    d = yaml.safe_load(fm)
    assert re.fullmatch(r'[a-z0-9]+(-[a-z0-9]+)*', d['name']), f
    print('ok', f, d['name'])
EOF
```

## Install on this WSL host

```bash
mkdir -p ~/.dsh/skills
for d in deepseek/*/; do ln -sfn "$PWD/${d%/}" ~/.dsh/skills/$(basename "$d"); done
ls -l ~/.dsh/skills
```

The links point at the repository, so edits take effect without reinstalling. The model-side catalog refreshes live; the Web GUI `/` menu caches `skills/list` per session, so refresh the page (or start a new session) before expecting the Skills group to update.

## Task tracking

`task.yaml` drives work via the `go` skill (`/go`). Execute pending tasks in order, update each task with a `summary` and timestamps, and append a new empty placeholder at the end.

## Changelog

`doc/changelog.txt` is maintained by the `changelog` skill from git history.

## Behavioral guidelines

Behavioral guidelines to reduce common LLM coding mistakes. Merge with project-specific instructions as needed.

**Tradeoff:** These guidelines bias toward caution over speed. For trivial tasks, use judgment.

### 1. Think Before Coding

**Don't assume. Don't hide confusion. Surface tradeoffs.**

Before implementing:
- State your assumptions explicitly. If uncertain, ask.
- If multiple interpretations exist, present them - don't pick silently.
- If a simpler approach exists, say so. Push back when warranted.
- If something is unclear, stop. Name what's confusing. Ask.

### 2. Simplicity First

**Minimum code that solves the problem. Nothing speculative.**

- No features beyond what was asked.
- No abstractions for single-use code.
- No "flexibility" or "configurability" that wasn't requested.
- No error handling for impossible scenarios.
- If you write 200 lines and it could be 50, rewrite it.

Ask yourself: "Would a senior engineer say this is overcomplicated?" If yes, simplify.

### 3. Surgical Changes

**Touch only what you must. Clean up only your own mess.**

When editing existing code:
- Don't "improve" adjacent code, comments, or formatting.
- Don't refactor things that aren't broken.
- Match existing style, even if you'd do it differently.
- If you notice unrelated dead code, mention it - don't delete it.

When your changes create orphans:
- Remove imports/variables/functions that YOUR changes made unused.
- Don't remove pre-existing dead code unless asked.

The test: Every changed line should trace directly to the user's request.

### 4. Goal-Driven Execution

**Define success criteria. Loop until verified.**

Transform tasks into verifiable goals:
- "Add validation" → "Write tests for invalid inputs, then make them pass"
- "Fix the bug" → "Write a test that reproduces it, then make it pass"
- "Refactor X" → "Ensure tests pass before and after"

For multi-step tasks, state a brief plan:
```
1. [Step] → verify: [check]
2. [Step] → verify: [check]
3. [Step] → verify: [check]
```

Strong success criteria let you loop independently. Weak criteria ("make it work") require constant clarification.

---

**These guidelines are working if:** fewer unnecessary changes in diffs, fewer rewrites due to overcomplication, and clarifying questions come before implementation rather than after mistakes.

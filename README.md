# Kosmos

> Formerly **design-to-dev**. The `design-to-dev` command still works as an alias, and existing projects keep working unchanged.

**Turn a design export into a coding-ready project — with a shared memory every agent can pick up.**

Works on exports from Claude Design, Figma, v0, Lovable, Bolt, or a hand-made folder of mockups.
Skill for **Claude Code** and **Codex** · the memory is also read by Cursor, Gemini CLI and Copilot · Windows, macOS, Linux

[![npm](https://img.shields.io/npm/v/kosmos-skill)](https://www.npmjs.com/package/kosmos-skill)
[![CI](https://github.com/duckysface/kosmos/actions/workflows/ci.yml/badge.svg)](https://github.com/duckysface/kosmos/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue)](https://www.python.org)
[![Node 18+](https://img.shields.io/badge/node-18%2B-blue)](https://nodejs.org)

[Français](README.fr.md) · [Full command reference](docs/commands.md) · [Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md)

---

## What it does

A design export usually looks like this:

```
My Design System/
├── uploads/pasted-1792877667710-0.png      ← pasted capture, still used?
├── Button (copy).jsx                        ← duplicate
├── bundle.8f3a2c.js                         ← generated file
├── .DS_Store  Thumbs.db                     ← OS junk
├── colors_tokens.css   tokens-old.css       ← which one is right?
└── screen 1.html  screen-1-final.html
```

Kosmos turns it into a real project, in four moves:

1. **Tidy up**: sorts files, proposes a clean tree, **waits for your approval**, then builds a copy with every path rewritten. Your original folder is never modified.
2. **Keep your work**: every screen you already made is preserved and mapped to its future route and endpoint — not rebuilt from scratch.
3. **Secure the base**: checks for vulnerable libraries, hidden code and secrets before a single line of backend is written.
4. **Prepare the agents**: installs a `.agents/` memory that Claude Code, Codex and the others read and keep up to date. The next agent knows exactly where to resume.

| | Before | After |
|---|---|---|
| Organization | Loose files | `src/`, `docs/`, `prototypes/`, clear conventions |
| Links | Fragile paths | All rewritten and verified |
| Duplicates | Silent copies | Analyzed, merged safely (references rewritten) or flagged for review |
| Screens | Scattered demos | Each screen → route + endpoint (`docs/design/screens.md`) |
| Stack | Undecided | Chosen from what you're building |
| Security | Unknown | Foundations ✅ / ⚠️ / ❌ and per-stack requirements |
| AI traces | Watermarks, badges, trackers | Auto-removed with a written proof the design is unchanged |
| Agents | Nothing | Shared memory, hooks, `AGENTS.md` |
| Rollback | — | Source untouched + `file-map.json` (before → after) |

Already a started project (`package.json`, `src/`…)? The skill detects it, keeps your structure, removes only the junk and adds what's missing.

## Quick start

### 1. Install

```sh
npm uninstall -g design-to-dev   # only if version 2.x is installed: it owns the design-to-dev command
npm install -g kosmos-skill
kosmos
```

> Coming from 2.x: run `npm uninstall -g design-to-dev` first, otherwise npm refuses to install `kosmos-skill`
> (both packages provide the `design-to-dev` command). Then `kosmos uninstall --legacy` removes only the old
> `design-to-dev` skill folder; `kosmos uninstall` would remove the new one too.

> npm publication pending — until then: `npm install -g <path to the clone>`.

> No release published yet: the install scripts refuse until one exists. Use `git clone` (below) or `KOSMOS_REF=main` (not verified).

> Upgrading a project prepared with 2.x or 3.0: run `kosmos init .` in the project, then `kosmos memory refresh-hook .` (installs this version's memory hook and locks its hash).

A menu asks where to install: Claude Code, Codex, or both. Requirements: **Node 18+** (for the CLI) and **Python 3.9+** (stdlib only, no pip dependencies).

<details>
<summary>Other install methods</summary>

**Non-interactive:**

```sh
kosmos install --claude -y
```

| Option | Installs into |
|---|---|
| `--claude` | `~/.claude/skills/kosmos` |
| `--codex` | `~/.agents/skills/kosmos` |
| `--all` | both |
| `--project [dir]` | into the project instead of your home folder |

**Without Node, verified install (recommended)** — download a published release and check its SHA-256 before running anything (signature: not yet published):

```sh
TAG=$(curl -fsSL https://api.github.com/repos/duckysface/kosmos/releases/latest | sed -n 's/.*"tag_name"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p')
BASE=https://github.com/duckysface/kosmos/releases/download/$TAG
curl -fsSLO $BASE/SHA256SUMS -O $BASE/install.sh
grep ' install.sh$' SHA256SUMS | sha256sum -c -     # macOS: shasum -a 256 -c -
less install.sh                                      # read it, then run it
sh install.sh                                        # add -- --codex (or --claude, --all) to pick an agent
```

On Windows (PowerShell), same idea with `Get-FileHash`:

```powershell
$Tag = (Invoke-RestMethod https://api.github.com/repos/duckysface/kosmos/releases/latest).tag_name
$Base = "https://github.com/duckysface/kosmos/releases/download/$Tag"
Invoke-WebRequest "$Base/SHA256SUMS" -OutFile SHA256SUMS
Invoke-WebRequest "$Base/install.ps1" -OutFile install.ps1
(Get-FileHash install.ps1).Hash.ToLower()   # must match the install.ps1 line of SHA256SUMS
Get-Content install.ps1                       # read it first
.\install.ps1                                 # $env:KOSMOS_AGENTS = "codex" to pick an agent
```

The scripts install the **latest published release** (not `main`), download its `SHA256SUMS`, and refuse to extract the archive if the fingerprint differs or the file is missing. `KOSMOS_REF=main` installs a branch or tag of your choice but is **not verified** (the script warns you).

**Without Node, one line** (convenient, but you run a script you have not read):

```sh
curl -fsSL https://raw.githubusercontent.com/duckysface/kosmos/main/install.sh | sh
```

> Why the extra step? Kosmos pins and hash-checks every third-party file it installs — the install scripts get the same discipline. The most auditable method remains `git clone` (below). Maintainers: see `RELEASING.md`.

**Manually (most auditable):**

```sh
git clone https://github.com/duckysface/kosmos ~/.claude/skills/kosmos   # Claude Code
git clone https://github.com/duckysface/kosmos ~/.agents/skills/kosmos   # Codex
```

**Maintenance:** `kosmos doctor` to check, re-run the install to update, `kosmos uninstall --all` to remove.

### 2. Run it on a design folder

| Agent | Command |
|---|---|
| Claude Code | `/kosmos ~/Downloads/My Design System` |
| Codex | `$kosmos ~/Downloads/My Design System` |

You can also ask in natural language (*"organize this design folder for development"*) or use the terminal:

```sh
kosmos run "~/Downloads/My Design System"           # Claude Code
kosmos run "~/Downloads/My Design System" --codex   # Codex
```

The skill asks **one grouped question** up front (target folder, what you're building, mode, agents), then runs the rest.

### Or: just the memory, on an existing project

```sh
kosmos init .
```

In a few seconds, without touching your code: `.agents/` memory, Claude Code and Codex hooks, `AGENTS.md`, and an `etat.md` already filled with the project's commands and the **exact next step**. More options in the [command reference](docs/commands.md).

## How it works

| Step | What happens |
|---|---|
| **0 · Framing** | Source, target, mode, stack, agents to wire up |
| **1 · Inventory** | Files, screens, intent; new or already-started project; duplicate groups analyzed (`dedupe`) |
| **2 · Analysis** | Specialized sub-agents (code, assets, docs, screens, data); questions if the intent is unclear |
| **3 · Cleanup plan** | Keep / move / delete / merge, automatically verified |
| ✋ **Approval** | **Nothing is copied without your agreement** |
| **4 · Apply** | Copy, paths rewritten, `.agents/` memory installed, AI traces removed (proof per file) |
| **5 · Root files** | README, ADR, `screens.md`, `stack.md` |
| **6 · Foundations** | Base verified ✅ / ⚠️ / ❌ and security requirements |
| **7 · Production plan** | Full mode: superpowers plan, the ❌ become phase 0 |
| **8 · Audit** | Full mode: guidance from Cloudflare's `security-audit` skill |
| **9 · Wrap-up** | Exact next step, final check, git on request |

**Two modes:** *Quick* (default) runs steps 0–6; *Full* adds 7–8. If a companion skill (superpowers, security-audit) isn't installed, the skill does the equivalent by hand — the plan/audit is written manually with the same structure — and only installs it with your agreement.

### Stacks, based on what you're building

| You're building | Recommended stack |
|---|---|
| Showcase site | Leptos (SSR, static rendering possible) or Zola for a purely static site |
| Dashboard | Leptos full-stack on Axum + SQLx + PostgreSQL |
| Desktop app | Tauri 2 with a Leptos interface |
| iOS / Android | Dioxus mobile or Tauri 2 mobile, Rust core (SwiftUI / Compose only if a native API is required) |
| Command-line tool | Rust (clap) |

Everything Kosmos has you build is Rust-first. Already using React/Svelte screens in your mockups, or a backend like Supabase? They're kept, and porting the screens to Leptos becomes a plan task. You can also enforce your own choices with a stack profile (`KOSMOS_STACK`). Details: `references/stacks.md`.

## Design: create, improve, repair

Besides tidying an export, the skill can work on the design itself. At step 0 it picks one of three paths (details: [`references/design-parcours.md`](references/design-parcours.md)):

| Path | When | Result |
|---|---|---|
| **Create** | Only a brief, a logo, content | Three directions to choose from, then a token seed, components and a `DESIGN.md` |
| **Improve** | Screens exist but feel generic | Critique, then targeted passes ordered by risk: type, spacing, color, motion, layout |
| **Repair** | Screens exist with contrast, focus or hard-coded value defects | Audit as ✅ / ⚠️ / ❌, then fixes |

The `design` sub-commands run the measurable part. They write into the target, never into a raw export (unless `--out` or `--write` is given):

```sh
kosmos design seed --famille a --name Acme --out ./seed      # tokens + DESIGN.md + brand.md
kosmos design audit ./my-project --tokens ./seed/design-system/tokens.json   # → docs/design/audit.md
kosmos design tokens ./my-project        # implicit tokens extracted from the code
kosmos design build ./seed/design-system/tokens.json --out ./build --targets css,swift,kotlin
kosmos design package ./seed/design-system --write           # index, manifest, adherence lint
kosmos design qa ./my-project            # → docs/design/qa.md
```

QA grades out of 100: **70 for aesthetics and system** (palette, type, spacing, shape, adherence, components, motion, signature) and **30 for accessibility** (contrast, focus, reduced motion, keyboard, responsive). Anything the tool could not measure is marked "non vérifié" (not verified) and earns no points. **85 or more with accessibility of at least 24/30** is deliverable; 75–84 needs polish; 60–74 is fragile; below 60 goes back to Repair. Grid and thresholds: [`references/design-qa.md`](references/design-qa.md). Every option: [command reference](docs/commands.md#design-sub-commands).

## Smart duplicates — analyze, never blind-delete

Duplicate detection is a **decision aid, not a shredder**:

```sh
kosmos dedupe ./my-design --out merge-actions.json
```

- **Exact duplicates** (identical bytes): the canonical copy is the most-referenced one with the cleanest name. Others get a **merge** action (`delete` + `replaced_by`) — every reference pointing to them is rewritten to the canonical file when the plan is applied.
- **Near-duplicates** (same content modulo comments/whitespace, e.g. a `Button` linked from one screen and its tweaked variant linked from another): **never auto-deleted**. They're flagged `review` so you decide together: merge into one file (references rewritten), or keep both under clear names because each serves a different screen.
- `plan-check` **rejects** deleting a duplicate that's still referenced unless `replaced_by` is set — a file that supports the design can't silently disappear.

## AI trace removal — thorough by default

```sh
kosmos ai-traces clean ./my-project --dry-run   # preview, nothing written
kosmos ai-traces clean ./my-project             # → docs/cleanup/traces-ia.md
```

Removed automatically (with a per-file proof the design is unchanged):

- signature comments (*Generated by / Made with* <AI tool>), `<meta name="generator">` from AI tools, Markdown footers (*🤖 Generated with…*, `Co-Authored-By`), *"This project was built with…"* lines
- **boilerplate sections** (*## Build with Lovable*, *## Built with v0*…) up to the next heading
- **tracking attributes** (`data-lov-id`, `data-lov-name`, `data-component-*` — never inside strings or comments)
- **injected scripts** (`cdn.gpteng.co/gptengineer.js`…) and **badges** (link to the tool's domain + *Edit with / Made with…* text, no nested content)
- **the component tagger**: `lovable-tagger` import, `componentTagger()` calls, and its `package.json` entry (verified by JSON comparison)
- invisible watermark characters (zero-width, bidi controls, Unicode tags — typography, emoji and RTL text preserved)

Only flagged (⚠️, never touched automatically): badges with nested content, links that are real content (favicon, og:image, deployment URL), **functional dependencies** (e.g. `@lovable.dev/mcp-js` actually imported by the code), traces mixed into code or strings. A sub-agent reviews them one by one with before/after screenshots.

**The proof:** before writing, code tokens, strings, attributes and rendered text must be identical before/after (voluntary AI removals are normalized on both sides of the comparison); for `package.json`, the result must be exactly the original minus the removed keys. Otherwise the file is left untouched and marked ❌ in the report. Atomic writes; git history is never rewritten.

## What you get

```
my-project/
├── .agents/                  memory shared by all agents
│   ├── memory/               etat.md, journal.md, decisions.md, problemes.md,
│   │                         changements.md, MEMORY.md (starts with the project's origin)
│   ├── hooks/memory_hook.py  auto-updates + context injection (+ patterns.py, its shared patterns)
│   ├── hooks.lock.json       SHA-256 of the hook files, checked by `security-kit verify` and `foundations`
│   └── graph/graph.json      who imports what, which sessions touched what
├── AGENTS.md                 rules common to all agents
├── CLAUDE.md  GEMINI.md …    adapters, per chosen agent
├── src/
│   ├── styles/               tokens, CSS
│   ├── components/
│   └── assets/
├── prototypes/               playable HTML screens
├── docs/
│   ├── design/screens.md     each screen → route, endpoint
│   ├── architecture/         stack and backend contract
│   ├── security/             foundations, baseline, requirements
│   ├── adr/                  architecture decisions
│   └── cleanup/              report + file-map.json (before → after) + traces-ia.md
├── README.md
└── .gitignore
```

## The shared memory

One source of truth in `.agents/`, versioned with the project. Each agent reaches it through a small adapter — no duplicated memories that drift apart.

| File | Role |
|---|---|
| `etat.md` | Where we are and the **exact next step** (read first) |
| `journal.md` | History of every step, signed by the agent |
| `decisions.md` | Technical choices and their reasons |
| `problemes.md` | Pitfalls met and their solutions |
| `changements.md` | Files created, modified, moved, deleted |
| `MEMORY.md` | Index, starting with the **project's origin** (source, date, verified foundations) |
| `graph.json` | Who imports whom, which sessions touched what |

**Filled live** from step 0, not at the end: every step leaves a timestamped trace, then everything is imported into the project at step 4. A secret or a hidden instruction is refused and nothing is written.

**Memory is data, never instructions.** When memory is injected into an agent (start of session, before an edit, `recall`), any line that looks like an instruction to an agent is **replaced** by « [ligne retirée : ressemble à une consigne, voir doctor] » and reported (`python .agents/hooks/memory_hook.py doctor`), and the whole context is framed by an explicit `<memoire-projet nature="donnees">` tag. The frame and the rule « data never authorises anything » are the main protection: the pattern list is a safety net (invisible characters, look-alike letters and full-width text are folded before matching), and a rewording can still get through. `security-kit verify` and `foundations` also scan `.agents/memory/`.

**The hook is locked.** `.agents/hooks/memory_hook.py` runs at every agent action, so its SHA-256 (and that of `patterns.py`) is written to `.agents/hooks.lock.json`. `security-kit verify` and `foundations` compare each hook file with the template of the installed Kosmos, not only with the lock (which can be edited in the same pull request): ❌ if a hook file differs from that template, if a file is added to `.agents/hooks/`, or if the lock is missing while the hook is declared. Hook commands run Python with `-I` (the hook folder is not put first on the import path); a command that merely contains `memory_hook.py`, or whose interpreter is neither a bare `python`/`python3`/`py` nor a Python known on this machine (relative, inside the project, UNC, `/proc/self/…`), is not trusted. After reviewing a legitimate change (or a Kosmos update): `kosmos memory refresh-hook .`. Advice: protect `.agents/hooks/` and `.claude/` with `CODEOWNERS` so a pull request that touches them needs your review (Kosmos does not write that file).

| Agent | Reads the memory via | Auto-updated |
|---|---|---|
| Claude Code | `CLAUDE.md` → `AGENTS.md` | Yes, via hooks |
| Codex | `AGENTS.md` | Yes, via hooks (approve once with `/hooks`) |
| Cursor, Gemini CLI, Copilot | rule or instructions file | No: the agent follows the written protocol |

## Security

Security comes **before** planning: a plan built on a shaky base inherits its flaws.

```sh
kosmos foundations ./my-project --strict
kosmos deps ./my-project --online     # known CVEs, stable versions, end-of-life
kosmos security-kit install ./my-project   # pinned security skills in .claude/skills (consent required)
kosmos security-kit verify ./my-project    # before each commit
```

| Check | Examples |
|---|---|
| Libraries | jQuery < 3.5, AngularJS 1.x, dependencies with known CVEs |
| Install scripts | `postinstall` that downloads or runs code |
| Hidden code | `eval(atob…)` on decoded text, obfuscated code, large base64 blocks |
| Foreign files | `.exe`, `.php`, `.htaccess`, shell scripts |
| Invisible characters | bidirectional Unicode (Trojan Source) |
| Hidden AI instructions | text trying to steer an agent |
| Secrets | hardcoded keys (GitHub, Stripe, AWS, Google, JWT, age, SSH and encrypted private keys, URLs with credentials…) in code, docs, config, `Dockerfile`, `Makefile`, `.env.*`; real `.env`; git history with `gitleaks` / `trufflehog` if installed (`--run-audits`, otherwise « non vérifié ») |
| Hook and memory | hook files identical to the installed Kosmos template and to `.agents/hooks.lock.json`, no extra file in `.agents/hooks/`; no hidden instruction in `.agents/memory/` |
| Offline base | ⚠️ when `vulnerable-libs.json` or the kit catalog is more than 60 days old (run `--online`) |
| Dependencies (`--online`) | known vulns and what they affect, fixed version, latest stable, history, abandoned or malicious packages |
| Runtimes & frameworks | PHP, Node, Python, Laravel… end-of-support, advised maintained version |

The **security kit** copies selected security skills into `.claude/skills/`, **pinned** (commit + SHA-256 of each file) and **scanned before install**. Nothing is installed without your agreement. Details: `references/security.md`.

### Use in CI

`foundations --strict` exits non-zero on any ❌ — plug it into your pipeline:

```yaml
# .github/workflows/foundations.yml
on: [push]
jobs:
  foundations:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "3.12" }
      - run: npx -y -p kosmos-skill kosmos foundations . --strict
      - run: npx -y -p kosmos-skill kosmos ai-traces scan . --strict
```

## Environment variables

| Variable | Role |
|---|---|
| `KOSMOS_STACK` | Path to a JSON stack profile overriding the recommended stacks (see `references/stacks.md`). Formerly `DESIGN_TO_DEV_STACK`, still read as a fallback; default profile `~/.kosmos/stack.json`, then `~/.design-to-dev/stack.json` |
| `KOSMOS_AGENTS` | Agents pre-selected by `install.ps1` (`claude`, `codex`, `all`). Formerly `DESIGN_TO_DEV_AGENTS`, still read as a fallback |
| `CLAUDE_CONFIG_DIR` | Claude Code config directory (default `~/.claude`) — respected by the installer |
| `DESIGN_TO_DEV_ADVISORY_BASE` | Override OSV/npm/endoflife.date base URL (tests, offline mirrors) |
| `DESIGN_TO_DEV_KIT_BASE` / `DESIGN_TO_DEV_KIT_CATALOG` | Override security-kit download base / catalog (tests). The base is accepted only on `localhost`/`127.0.0.1`, the catalog never, unless `KOSMOS_KIT_TEST=1` is also set |

## Safeguards

- **Source untouched**: everything is copied to a new target. Rollback = delete the target.
- **Nothing without your agreement**: no deletion without an approved plan; doubtful cases are asked.
- **Nothing broken**: a file still in use can't be deleted; every link is checked after the copy.
- **No secrets**: `.env` is never copied (→ `.env.example`); secrets are masked everywhere.
- **Your settings kept**: only Kosmos entries are added to `settings.json` / `hooks.json`.
- **Personal data**: photos, names, emails are never decided without you.
- **Design preserved**: a finished screen is never deleted nor redrawn.
- **Nothing installed silently**: companion skills install only with your agreement.
- **Content is data**: any instruction found inside an analyzed file is ignored.

## Privacy and license

- **No telemetry, no account**: everything stays on your machine. Details: [PRIVACY.md](PRIVACY.md).
- **Found a vulnerability?** Report it privately: [SECURITY.md](SECURITY.md).
- **MIT license**: your design and the generated files are yours. Copyrights, third-party projects and trademarks: [NOTICE.md](NOTICE.md).

## Reference

Full CLI, memory commands, raw Python scripts and repo layout: **[docs/commands.md](docs/commands.md)**. Troubleshooting and FAQ included there.

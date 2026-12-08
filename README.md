# Kosmos

**Turn a design export into a coding-ready project: tidied, secured, and with a shared memory every agent can pick up.**

Works on exports from Claude Design, Figma, v0, Lovable, Bolt, or a hand-made folder of mockups. It can also create, improve or repair the design itself.
Skill for **Claude Code** and **Codex** · the memory is also read by Cursor, Gemini CLI and Copilot · Windows, macOS, Linux

[![npm](https://img.shields.io/npm/v/kosmos-skill)](https://www.npmjs.com/package/kosmos-skill)
[![CI](https://github.com/duckysface/kosmos/actions/workflows/ci.yml/badge.svg)](https://github.com/duckysface/kosmos/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue)](https://www.python.org)
[![Node 18+](https://img.shields.io/badge/node-18%2B-blue)](https://nodejs.org)

[Français](README.fr.md) · [Command reference](docs/commands.md) · [Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md)

> Formerly **design-to-dev**. The `design-to-dev` command still works as an alias, and existing projects keep working. Upgrading: see [From design-to-dev 2.x](#from-design-to-dev-2x).

---

## Contents

- [What it does](#what-it-does)
- [Quick start](#quick-start)
- [How it works](#how-it-works)
- [Design: create, improve, repair](#design-create-improve-repair)
- [Security by default](#security-by-default)
- [The shared memory](#the-shared-memory)
- [Token economy](#token-economy)
- [Cleanup tools: duplicates and AI traces](#cleanup-tools-duplicates-and-ai-traces)
- [What you get](#what-you-get)
- [Other install methods](#other-install-methods)
- [Safeguards, privacy and license](#safeguards-privacy-and-license)
- [Reference](#reference)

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

Kosmos turns it into a real project:

1. **Tidy up**: sorts files, proposes a clean tree, **waits for your approval**, then builds a copy with every path rewritten. Your original folder is never modified.
2. **Keep your work**: every screen you already made is kept and mapped to its future route and endpoint, never redrawn.
3. **Work on the design** (if you ask): create it from a brief, improve a generic look, or repair contrast and focus defects, with a measured score out of 100.
4. **Secure the base**: vulnerable libraries, hidden code, secrets, post-quantum cryptography and a security baseline are checked **and fixed** before a single line of backend is written.
5. **Prepare the agents**: installs a `.agents/` memory that Claude Code, Codex and the others read and keep up to date. The next agent knows exactly where to resume.

| | Before | After |
|---|---|---|
| Organization | Loose files | `src/`, `docs/`, `prototypes/`, clear conventions |
| Links | Fragile paths | All rewritten and verified |
| Duplicates | Silent copies | Analyzed, merged safely or flagged for review |
| Screens | Scattered demos | Each screen → route + endpoint (`docs/design/screens.md`) |
| Design | Unmeasured | Audit ✅ / ⚠️ / ❌ and a QA score out of 100 |
| Stack | Undecided | Chosen from what you're building, Rust first |
| Security | Unknown | Foundations ✅ / ⚠️ / ❌, baseline and post-quantum migration applied |
| AI traces | Watermarks, badges, trackers | Removed, with a written proof the design is unchanged |
| Agents | Nothing | Shared memory, locked hooks, `AGENTS.md` |
| Rollback | — | Source untouched + `file-map.json` (before → after) |

Already a started project (`package.json`, `src/`…)? Kosmos detects it, keeps your structure, removes only the junk and adds what's missing.

## Quick start

### 1. Install

```sh
npm install -g kosmos-skill
kosmos
```

A menu asks where to install: Claude Code, Codex, or both. Requirements: **Node 18+** (for the CLI) and **Python 3.9+** (standard library only, no pip dependencies).

Non-interactive: `kosmos install --claude -y` (or `--codex`, `--all`, `--project [dir]`). Without Node, or to check every file yourself: [Other install methods](#other-install-methods).

### 2. Run it on a design folder

| Agent | Command |
|---|---|
| Claude Code | `/kosmos ~/Downloads/My Design System` |
| Codex | `$kosmos ~/Downloads/My Design System` |

You can also ask in plain words (*"organize this design folder for development"*) or use the terminal:

```sh
kosmos run "~/Downloads/My Design System"           # Claude Code
kosmos run "~/Downloads/My Design System" --codex   # Codex
```

Kosmos asks **one grouped question** up front (target folder, what you're building, mode, agents), then runs the rest.

### Or: just the memory, on an existing project

```sh
kosmos init .
```

In a few seconds, without touching your code: `.agents/` memory, Claude Code and Codex hooks, `AGENTS.md`, and an `etat.md` already filled with the project's commands and the **exact next step**.

### From design-to-dev 2.x

```sh
npm uninstall -g design-to-dev   # the old package owns the design-to-dev command
npm install -g kosmos-skill
kosmos uninstall --legacy        # removes only the old design-to-dev skill folder
```

In each project prepared with 2.x or 3.0: `kosmos init .` then `kosmos memory refresh-hook .` (installs this version's memory hook and locks its hash). Until then, the old hook shows as ⚠️, never ❌.

**Maintenance:** `kosmos doctor` to check, re-run the install to update, `kosmos uninstall --all` to remove.

## How it works

| Step | What happens |
|---|---|
| **0 · Framing** | Source, target, mode, stack, agents; companion skills installed into the project |
| **1 · Inventory** | Files, screens, intent; new or already-started project; duplicate groups analyzed |
| **2 · Analysis** | Specialized sub-agents (code, assets, docs, screens, data); questions if the intent is unclear |
| **3 · Cleanup plan** | Keep / move / delete / merge, automatically verified |
| ✋ **Approval** | **Nothing is copied without your agreement** |
| **4 · Apply** | Copy, paths rewritten, `.agents/` memory installed, AI traces removed (proof per file) |
| **5 · Root files** | README, ADR, `screens.md`, `stack.md` |
| **6 · Foundations** | Base verified ✅ / ⚠️ / ❌, security baseline, post-quantum migration |
| **7 · Production plan** | Full mode: superpowers plan, the ❌ become phase 0 |
| **8 · Audit** | Full mode: Cloudflare's `security-audit` skill |
| **9 · Wrap-up** | Exact next step, final check, git on request |

**Two modes:** *Quick* (default) runs steps 0–6; *Full* adds 7–8 and is the one to pick before going to production.

**Companion skills.** superpowers and security-audit are copied **into the project** (`.claude/skills` and `.agents/skills`), pinned to a commit and checked by hash, so every agent on the project has them. `kosmos skills --project <dir>` shows what is there; `--no-companions` skips them. Details: [`references/compagnes.md`](references/compagnes.md).

### Stacks, based on what you're building

| You're building | Recommended stack |
|---|---|
| Showcase site | Leptos (SSR, static rendering possible) or Zola for a purely static site |
| Dashboard | Leptos full-stack on Axum + SQLx + PostgreSQL |
| Desktop app | Tauri 2 with a Leptos interface |
| iOS / Android | Dioxus mobile or Tauri 2 mobile, Rust core (SwiftUI / Compose only if a native API is required) |
| Command-line tool | Rust (clap) |

Everything Kosmos has you build is Rust-first. React or Svelte screens already in your mockups, or a backend like Supabase, are kept; porting the screens to Leptos becomes a plan task. Enforce your own choices with a stack profile (`KOSMOS_STACK`). Details: [`references/stacks.md`](references/stacks.md).

## Design: create, improve, repair

At step 0, Kosmos picks one of three paths (details: [`references/design-parcours.md`](references/design-parcours.md)):

| Path | When | Result |
|---|---|---|
| **Create** | Only a brief, a logo, content | Three directions to choose from, then a token seed, components and a `DESIGN.md` |
| **Improve** | Screens exist but feel generic | Critique, then targeted passes ordered by risk: type, spacing, color, motion, layout |
| **Repair** | Screens exist with contrast, focus or hard-coded value defects | Audit as ✅ / ⚠️ / ❌, then fixes, without changing the look |

The `design` sub-commands run the measurable part. They write into the target, never into a raw export (unless `--out` or `--write` is given):

```sh
kosmos design seed --famille a --name Acme --out ./seed      # tokens + DESIGN.md + brand.md
kosmos design audit ./my-project --tokens ./seed/design-system/tokens.json   # → docs/design/audit.md
kosmos design tokens ./my-project        # implicit tokens extracted from the code
kosmos design build ./seed/design-system/tokens.json --out ./build --targets css,swift,kotlin,rust
kosmos design package ./seed/design-system --write           # index, manifest, adherence lint
kosmos design qa ./my-project            # → docs/design/qa.md
```

**QA out of 100:** 70 for aesthetics and system (palette, type, spacing, shape, adherence, components, motion, signature) and 30 for accessibility (contrast, focus, reduced motion, keyboard, responsive).

- **85 or more with accessibility of at least 24/30** is deliverable; 75–84 needs polish; 60–74 is fragile; below 60 goes back to Repair.
- **Contrast is measured against the real background**: CSS cascade, the HTML parent that sets the background, transparency, inline styles.
- **Anything the tool cannot measure is marked « non vérifié » (not verified) and earns no points**: gradients, photos, an unknown CSS file order. A guess is never a ✅ or a ❌.
- **Dropdowns and sliders take the design's colours**: the generated `base.css` styles `<select>`, its open list and range sliders from the tokens, and the audit flags the selector mixes that make browsers drop those styles.

Grid and thresholds: [`references/design-qa.md`](references/design-qa.md). Every option: [command reference](docs/commands.md#design-sub-commands).

## Security by default

Security comes **before** planning: a plan built on a shaky base inherits its flaws. Kosmos does not just recommend, it applies the fixes it can make safely, in the target copy, with a backup.

```sh
kosmos foundations ./my-project --strict        # ✅ / ⚠️ / ❌ → docs/security/fondations.md
kosmos deps ./my-project --online               # known CVEs, stable versions, end of life
kosmos security migrate-pq ./my-project         # post-quantum migration (--dry-run to preview)
kosmos requirements --intent dashboard          # per-stack requirements (OWASP ASVS 5.0.0, CWE)
kosmos security-kit install ./my-project        # pinned security skills (consent required)
kosmos security-kit verify ./my-project         # before each commit
```

| Check | Examples |
|---|---|
| Libraries | jQuery < 3.5, AngularJS 1.x, dependencies with known CVEs |
| Install scripts | `postinstall` that downloads or runs code |
| Hidden code | `eval(atob…)` on decoded text, obfuscated code, large base64 blocks |
| Foreign files | `.exe`, `.php`, `.htaccess`, shell scripts |
| Invisible characters | bidirectional Unicode (Trojan Source) |
| Hidden AI instructions | text trying to steer an agent, in files and in `.agents/memory/` |
| Secrets | GitHub, Stripe, AWS, Google, JWT, age, SSH and encrypted private keys, URLs with credentials… in code, docs, config, `Dockerfile`, `Makefile`, `.env.*`; git history with `gitleaks` / `trufflehog` if installed (otherwise « non vérifié ») |
| Cryptography | key exchange without a post-quantum hybrid, RSA keys generated under 3072 bits, P-256 certificate authorities, JWT signed in RS256 / ES256 / EdDSA, TLS below 1.3, long-lived certificates, Argon2 under 64 MiB |
| Security baseline (projects with a backend) | Six blocks mapped to OWASP ASVS 5.0.0: authentication, data, code and API, supply chain and infrastructure, logging, operations and compliance (backups, incident plan with GDPR's 72 h and the Swiss nLPD, records of processing) |
| Hooks and memory | hook files identical to the installed Kosmos template and to `.agents/hooks.lock.json`, no extra file in `.agents/hooks/` |
| Dependencies (`--online`) | known vulnerabilities, fixed version, latest stable, abandoned or malicious packages |
| Runtimes & frameworks | PHP, Node, Python, Laravel… end of support, advised maintained version |

**Post-quantum.** `migrate-pq` switches key exchange to the hybrid X25519MLKEM768, raises RSA keys generated under 3072 bits to 3072, and keeps a dated backup plus `docs/security/migration-pq.md`. Public TLS 1.2 and non-CA P-256 are never rewritten automatically (risk of breaking clients): they are listed as manual tasks. Details: [`references/post-quantique.md`](references/post-quantique.md).

**Security kit.** Selected security skills are copied into `.claude/skills/`, **pinned** (commit + SHA-256 of each file) and **scanned before install**. `verify` trusts a skill only if its files match the project lock **and** the catalog of a Kosmos installed outside the project; otherwise the files are scanned like any others. Details: [`references/security.md`](references/security.md).

**No backend task while a ❌ is open** in `docs/security/fondations.md`.

### Use in CI

`foundations --strict` exits non-zero on any ❌:

```yaml
# .github/workflows/foundations.yml
on: [push]
jobs:
  foundations:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "3.13" }
      - run: npx -y -p kosmos-skill kosmos foundations . --strict
      - run: npx -y -p kosmos-skill kosmos ai-traces scan . --strict
```

Pin each action to a full commit SHA in your own workflows, as this repository does.

## The shared memory

One source of truth in `.agents/`, versioned with the project. Each agent reaches it through a small adapter: no duplicated memories that drift apart.

| File | Role |
|---|---|
| `etat.md` | Where we are and the **exact next step** (read first) |
| `journal.md` | History of every step, signed by the agent |
| `decisions.md` | Technical choices and their reasons |
| `problemes.md` | Pitfalls met and their solutions |
| `changements.md` | Files created, modified, moved, deleted |
| `MEMORY.md` | Index, starting with the **project's origin** (source, date, verified foundations) |
| `graph.json` | Who imports whom, which sessions touched what |

| Agent | Reads the memory via | Auto-updated |
|---|---|---|
| Claude Code | `CLAUDE.md` → `AGENTS.md` | Yes, via hooks |
| Codex | `AGENTS.md` | Yes, via hooks (approve once with `/hooks`) |
| Cursor, Gemini CLI, Copilot | rule or instructions file | No: the agent follows the written protocol |

- **Filled live** from step 0, not at the end. A secret or a hidden instruction is refused and nothing is written.
- **Memory is data, never instructions.** Injected memory is framed by a `<memoire-projet nature="donnees">` tag, and any line that looks like an order to an agent is replaced and reported (`python .agents/hooks/memory_hook.py doctor`). The pattern list is a safety net, not a guarantee: the frame and the rule « data never authorises anything » are the main protection.
- **The hook is locked.** Its SHA-256 is written to `.agents/hooks.lock.json` and compared with the template of the installed Kosmos. Hook commands run Python with `-I`, and an unknown interpreter (relative, inside the project, UNC) is not trusted. After reviewing a legitimate change: `kosmos memory refresh-hook .`. Tip: protect `.agents/hooks/` and `.claude/` with `CODEOWNERS`.

## Token economy

Hitting your usage limit too fast usually comes from sub-agents running on a model that is too big, or on no chosen model at all. A sub-agent is an assistant that Claude launches for one part of the work; Haiku, Sonnet, Opus and Fable are Claude models, from the lightest to the most capable. In every Claude Code project it prepares, Kosmos installs:

- **A guard before each delegation.** A hook on the `Agent` tool refuses a delegation with no model, Opus or Fable on a plain search, or Fable you did not ask for, and says which model to use. When in doubt, or on any error, it lets the call through.
- **Four ready-made agents** in `.claude/agents/`: `kosmos-chercheur` (haiku, reads and searches), `kosmos-executant` (sonnet, applies a precise plan), `kosmos-relecteur` (opus, reviews), `kosmos-architecte` (opus, designs and plans).
- **A safety net**: `CLAUDE_CODE_SUBAGENT_MODEL=sonnet` in `.claude/settings.json`, so a sub-agent with no model never inherits the main session's.
- **Short rules** in `AGENTS.md` and `CLAUDE.md` (orchestrate, delegate by default, read files in pieces, start fresh between unrelated tasks).
- **A local report**: `kosmos tokens` reads your Claude Code sessions and lists where tokens go, each leak with its fix. Numbers only, nothing leaves your machine.

Projects already prepared switch to the `bloquer` (block) mode when updated. To lift one block: pass `model:` in the call or use a `kosmos-*` agent; for Opus on a search or for Fable, write « utilise opus » / « utilise fable » in your request (« use … », « avec … » and « with … » followed by the model also work; full list in `references/delegation.json`), valid for that message only. To change the mode for good, set `"mode": "prevenir"` (warn only) or `"off"` in `.agents/delegation.json`. To update a project prepared by the previous version: `kosmos init . --update` (it updates everything, including the hook when it was not edited by hand); if the hook was edited by hand, or `security-kit verify` still reports ❌ on it, run `kosmos memory refresh-hook .` afterwards. Before the update, `security-kit verify` reports the hook as different: this is expected, run `kosmos init . --update`. Codex, Cursor and Gemini CLI cannot pick a model per sub-agent: they only read the written rules. Details: [`references/economie-tokens.md`](references/economie-tokens.md).

## Cleanup tools: duplicates and AI traces

### Duplicates: analyze, never blind-delete

```sh
kosmos dedupe ./my-design --out merge-actions.json
```

- **Exact duplicates**: the canonical copy is the most-referenced one with the cleanest name. The others get a **merge** action, and every reference to them is rewritten when the plan is applied.
- **Near-duplicates** (same content apart from comments and spacing): **never auto-deleted**. They're flagged `review`: merge them, or keep both under clear names.
- `plan-check` **rejects** deleting a file that is still referenced unless `replaced_by` is set.

### AI traces: removed with a proof

```sh
kosmos ai-traces clean ./my-project --dry-run   # preview, nothing written
kosmos ai-traces clean ./my-project             # → docs/cleanup/traces-ia.md
```

- **Removed automatically:** signature comments (*Generated by / Made with* <AI tool>), `<meta name="generator">`, *Built with…* sections and footers, tracking attributes (`data-lov-id`…), injected scripts and badges, the `lovable-tagger` component tagger, invisible watermark characters.
- **Only flagged** (⚠️): badges with nested content, links that are real content, dependencies actually imported by the code, traces mixed into code or strings.
- **The proof:** code tokens, strings, attributes and rendered text must be identical before and after; otherwise the file is left untouched and marked ❌. Writes are atomic and git history is never rewritten.

## What you get

```
my-project/
├── .agents/                  memory shared by all agents
│   ├── memory/               etat.md, journal.md, decisions.md, problemes.md,
│   │                         changements.md, MEMORY.md
│   ├── hooks/memory_hook.py  auto-updates + context injection (+ patterns.py)
│   ├── hooks.lock.json       SHA-256 of the hook files
│   ├── skills/               companion skills (superpowers, security-audit), pinned
│   └── graph/graph.json      who imports what, which sessions touched what
├── .claude/skills/           same companion skills + security kit, pinned
├── AGENTS.md                 rules common to all agents
├── CLAUDE.md  GEMINI.md …    adapters, per chosen agent
├── src/
│   ├── styles/               tokens, CSS
│   ├── components/
│   └── assets/
├── prototypes/               playable HTML screens
├── docs/
│   ├── design/               screens.md (screen → route, endpoint), audit.md, qa.md
│   ├── architecture/         stack and backend contract
│   ├── security/             foundations, baseline, requirements, migration-pq.md
│   ├── adr/                  architecture decisions
│   └── cleanup/              report + file-map.json (before → after) + traces-ia.md
├── README.md
└── .gitignore
```

## Other install methods

**Verified install without Node (recommended without npm).** Download a published release and check its SHA-256 before running anything:

```sh
BASE=https://github.com/duckysface/kosmos/releases/latest/download
curl -fsSLO $BASE/SHA256SUMS -O $BASE/install.sh
grep ' install.sh$' SHA256SUMS | sha256sum -c -     # macOS: shasum -a 256 -c -
less install.sh                                      # read it, then run it
sh install.sh                                        # add -- --codex (or --claude, --all) to pick an agent
```

On Windows (PowerShell):

```powershell
$Base = "https://github.com/duckysface/kosmos/releases/latest/download"
Invoke-WebRequest "$Base/SHA256SUMS" -OutFile SHA256SUMS
Invoke-WebRequest "$Base/install.ps1" -OutFile install.ps1
(Get-FileHash install.ps1).Hash.ToLower()   # must match the install.ps1 line of SHA256SUMS
Get-Content install.ps1                       # read it first
.\install.ps1                                 # $env:KOSMOS_AGENTS = "codex" to pick an agent
```

The scripts install the **latest published release** (not `main`), download its `SHA256SUMS`, and refuse to extract the archive if the fingerprint differs or is missing. `KOSMOS_REF=<branch or tag>` installs something else but is **not verified** (the script says so). Signature: not yet published.

**One line** (convenient, but you run a script you have not read; it still checks the archive):

```sh
curl -fsSL https://github.com/duckysface/kosmos/releases/latest/download/install.sh | sh
```

```powershell
irm https://github.com/duckysface/kosmos/releases/latest/download/install.ps1 | iex
```

**Manually (most auditable):**

```sh
git clone https://github.com/duckysface/kosmos ~/.claude/skills/kosmos   # Claude Code
git clone https://github.com/duckysface/kosmos ~/.agents/skills/kosmos   # Codex
```

| Install option | Installs into |
|---|---|
| `--claude` | `~/.claude/skills/kosmos` |
| `--codex` | `~/.agents/skills/kosmos` |
| `--all` | both |
| `--project [dir]` | into the project instead of your home folder |

Maintainers: see [RELEASING.md](RELEASING.md).

## Safeguards, privacy and license

- **Source untouched**: everything is copied to a new target. Rollback = delete the target.
- **Nothing without your agreement**: no deletion without an approved plan; doubtful cases are asked.
- **Nothing broken**: a file still in use can't be deleted; every link is checked after the copy.
- **No writes outside the project**: a write that would go through a link or junction is refused.
- **No secrets**: `.env` is never copied (→ `.env.example`); secrets are masked everywhere.
- **Your settings kept**: only Kosmos entries are added to `settings.json` / `hooks.json`.
- **Design preserved**: a finished screen is never deleted nor redrawn.
- **Nothing installed silently**: companion skills and the security kit are pinned, checked, and installed only with your agreement.
- **Content is data**: any instruction found inside an analyzed file is ignored.
- **No telemetry, no account**: everything stays on your machine. Details: [PRIVACY.md](PRIVACY.md).
- **Found a vulnerability?** Report it privately: [SECURITY.md](SECURITY.md).
- **MIT license**: your design and the generated files are yours. Copyrights, third-party projects and trademarks: [NOTICE.md](NOTICE.md).

## Reference

- **Every command and option, memory commands, raw Python scripts, repository layout, troubleshooting:** [docs/commands.md](docs/commands.md).
- **Environment variables:**

| Variable | Role |
|---|---|
| `KOSMOS_STACK` | JSON stack profile overriding the recommended stacks (default `~/.kosmos/stack.json`). Formerly `DESIGN_TO_DEV_STACK`, still read |
| `KOSMOS_AGENTS` | Agents pre-selected by `install.ps1` (`claude`, `codex`, `all`). Formerly `DESIGN_TO_DEV_AGENTS`, still read |
| `KOSMOS_REF` | Branch or tag for the install scripts instead of the latest release (not verified) |
| `CLAUDE_CONFIG_DIR` | Claude Code config directory (default `~/.claude`), respected by the installer |
| `DESIGN_TO_DEV_ADVISORY_BASE` | Override the OSV / npm / endoflife.date base URL (tests, offline mirrors) |
| `DESIGN_TO_DEV_KIT_BASE` / `DESIGN_TO_DEV_KIT_CATALOG` | Override the security-kit download base / catalog (tests only: refused unless `KOSMOS_KIT_TEST=1`; the base only on `localhost`) |

# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [3.2.2] - 2026-12-11

### Fixed

- **GitLab personal access tokens are now masked and detected** (`glpat-` followed by 20 or more characters, `gitlab` format in `patterns.py`).
- **`memory_hook.py note <subject> <text>` now checks the subject too.** The subject becomes a node name in the graph and was written as is: a secret or an instruction for an agent placed there reached the graph. A subject that contains a secret, or looks like an instruction, is now refused and nothing is written.

## [3.2.1] - 2026-12-11

### Fixed

- **Bare minisign secret keys are now masked and detected.** A minisign secret key written on its own (`RW` followed by 100 or more base64 characters, no `key =` name in front) was neither redacted from the agents' memory by the hook nor reported by the secret scan. It now is (`minisign` format in `patterns.py`). A minisign public key (56 characters) stays readable and is not reported. Projects get the new pattern with `kosmos init . --update`, or `kosmos memory refresh-hook .` if their hook was edited by hand.

## [3.2.0] - 2026-12-10

### Added

- **Token economy for Claude Code projects.** A guard on the `Agent` tool (PreToolUse) refuses a delegation with no model, Opus or Fable on a plain search, or Fable without an explicit request, with the reason and the advised model; any doubt or error lets the call through. Four ready-made agents in `.claude/agents/` (`kosmos-chercheur` haiku, `kosmos-executant` sonnet, `kosmos-relecteur` opus, `kosmos-architecte` opus; existing files are never overwritten). A safety net, `CLAUDE_CODE_SUBAGENT_MODEL=sonnet` in `.claude/settings.json` (an existing value is kept). Written rules in `AGENTS.md` and `CLAUDE.md` (`kosmos:tokens` block). Defaults in `references/delegation.json`, overridable in `.agents/delegation.json`; decisions logged in `.agents/delegation.log` (git-ignored).
- **`kosmos tokens [--jours N] [--projet DIR] [--tout] [--json]`**: local report of where tokens go (per model, main session and sub-agents separately, sub-agent turns, delegations without a model, expensive read-only sub-agents, context per turn, whole-file reads, guard blocks, oversized always-loaded files), each leak with its fix. Numbers only; nothing is sent anywhere.
- `memory_hook.py doctor` reports a Claude Code project whose PreToolUse matcher lacks `Agent`, or that has no `kosmos-*` agent, with the fix (`kosmos init . --update`).
- `references/economie-tokens.md`, a « Token economy » section in both READMEs, `tokens` in `docs/commands.md`.

### Changed

- **Updated projects switch to the `bloquer` mode** (the guard refuses badly calibrated delegations, as in a new project). To lift one block, pass `model:` in the call or use a `kosmos-*` agent; for Opus on a search or for Fable, write « utilise opus », « use opus », « avec opus » or « with opus » (same four with `fable`) in the request (that message only). To change the mode, set `"mode": "prevenir"` (warn only) or `"off"` in `.agents/delegation.json`. To upgrade a project prepared by the previous version, run `kosmos init . --update`: it updates everything (guard matcher, agents, rules, safety net, and the hook with its lock when the hook was not edited by hand). If the hook was edited by hand, or `security-kit verify` still reports ❌ on the hook, run `kosmos memory refresh-hook .` afterwards. Before the update, `security-kit verify` reports the hook as different: this is expected, run `kosmos init . --update`. Both cases are covered by tests.

## [3.1.1] - 2026-12-08

### Fixed

- **Dropdowns and range sliders now take the design's styles.** The generated `tokens/base.css` sets `color-scheme` from the page surface (dark or light), `accent-color` on checkboxes, radios, sliders and `progress`, styles `select` (`appearance: none`, token colours, a chevron drawn in `currentColor` that moves left in right-to-left pages) and `option`, and adds a separate `@supports (appearance: base-select)` block that styles the open list (`::picker(select)`, hovered and checked options) in Chromium 135+. Sliders get one rule per engine pseudo-element (`::-webkit-slider-runnable-track`, `::-webkit-slider-thumb`, `::-moz-range-track`, `::-moz-range-progress`, `::-moz-range-thumb`) with a 24 px thumb, never a mixed selector list. Every value is a token variable.

### Added

- **Audit rules for native form controls** (`kosmos design audit`, `design_check.py`): `FORM-VENDOR-MIX` (❌, a selector list that mixes `::-webkit-…` and `::-moz-…`, or `::picker(select)` with other selectors outside `@supports (appearance: base-select)`: every browser drops the whole rule), `FORM-RANGE-APPEARANCE` (⚠️, WebKit thumb or track styled without `appearance: none`), `FORM-SELECT-NATIVE` (⚠️, a `<select>` in HTML, JSX, Vue, Svelte, Astro or a Leptos `view!` with no `appearance` on `select` and no `option` style), `FORM-RANGE-NATIVE` (⚠️, a range input with neither `accent-color` nor a styled thumb) and `FORM-COLOR-SCHEME` (⚠️, a measured dark page with a `<select>` and no `color-scheme: dark`). They are listed in the audit report as ✅ or « non vérifié » (no `<select>`, no slider, page background not measured); the QA /100 weights are unchanged.
- `references/design-craft.md` § 3.1: « Contrôles natifs : listes déroulantes et curseurs » (four causes, fix, browser support, manual test). One line in `templates/design/component.prompt.md`.

## [3.1.0] - 2026-12-03

### Upgrading from 2.x / 3.0

Run `kosmos init .` in the project, then `kosmos memory refresh-hook .` to install this version's memory hook and lock its hash (`security-kit verify` then reports it as intact).

### Security

- **Verified installation chain (audit S-03).** `install.sh` and `install.ps1` now install the latest published release (GitHub `releases/latest`, falling back to the tag list) instead of `main`, download its `SHA256SUMS` and refuse to extract the archive if the SHA-256 differs or the file is missing, and refuse with a clear message when no release exists (`KOSMOS_REF=main` installs a chosen ref, warns that it is unverified, and is never used silently). Optional minisign check of `SHA256SUMS.minisig` when `minisign` is installed and a public key is written in the scripts (none published yet; creating and signing is the maintainer's step, see `RELEASING.md`).
- **CI hardening.** Every GitHub Action is pinned by full commit SHA (tag in a comment); new tag-triggered `release.yml` builds the archives and `SHA256SUMS`, attaches them to the release and runs `npm publish --provenance`; `ci.yml` gets read-only permissions and runs all test files. The repository is now `duckysface/kosmos`. The release workflow refuses a tag that differs from `package.json`, and publishes the release as a draft until its assets are uploaded. The install scripts tell an unreachable or rate-limited GitHub API apart from "no release published" (both refuse).

Kosmos's own security (phase 1 audit, findings S-01, S-02, S-04, S-08 to S-12). The memory hook is installed in
every project Kosmos prepares, so these fixes protect generated projects too.

- **Memory hook integrity (S-01).** `scaffold_memory` writes `.agents/hooks.lock.json` with the SHA-256 (LF line
  endings) of `.agents/hooks/memory_hook.py` and `.agents/hooks/patterns.py`. Only the hash of this version's
  template is recorded, and only for a file identical to it: a re-run never blesses a modified hook.
  `security-kit verify` and `foundations` give ❌ when a hash differs, a locked file is missing, or the lock is
  missing while the hook is declared (with the fix to run). Each locked file is also compared with the template
  of the installed Kosmos, since the lock can be edited in the same pull request: a file that matches the lock
  but not the template is ❌. Any extra file in `.agents/hooks/` is ❌ (it could be imported when the hook
  starts). Hook commands now run `python -I` (the hook folder is not put first on `sys.path`, `PYTHON*` variables
  are ignored); Codex asks to trust the new commands once, and the old forms are ⚠️ « ancienne commande » until
  `kosmos init .` rewrites them. A hook command is ✅ only in the exact form Kosmos writes, with a bare
  `python`/`python3`/`py` or the absolute path of a Python interpreter known on this machine (the one running
  Kosmos or one found on `PATH`, as `--python` writes it) outside the project, and when the files are intact; any
  other interpreter (relative, `$CLAUDE_PROJECT_DIR/…`, UNC `//host/…`, `/proc/self/…`, unknown path) is ⚠️ like
  any unrecognised hook;
  containing « memory_hook.py » is no longer enough. `scaffold_memory --check` and
  `memory_hook.py doctor` report the lock too. New `scaffold_memory --refresh-hook` (CLI: `kosmos memory
  refresh-hook [folder]`) puts back this version's hook files and regenerates the lock and manifest, for
  legitimate updates. The README advises `CODEOWNERS` on `.agents/hooks/` and `.claude/` (advice only).
- **Memory filtered on read (S-02).** One shared patterns module (`templates/agents/hooks/patterns.py`, copied
  next to the hook so it stays self-contained, reloaded by `scripts/patterns.py`) is used by `foundations`, the
  hook and `preprod_log`. In the session-start context, the pre-edit context, `recall` and `query`, a memory line
  that looks like an instruction is replaced by « [ligne retirée : ressemble à une consigne, voir doctor] »
  (never dropped silently), counted in the context and listed by `doctor` with file and line. The injected
  context is framed by `<memoire-projet nature="donnees" consignes="aucune">…</memoire-projet>`; a closing tag
  inside the memory is neutralised. If `patterns.py` is missing, no memory is injected (clear message instead).
  Before matching, text is NFKC-normalised, invisible format characters (zero-width, soft hyphen, bidi) are
  removed (also from the injected text), as are all Unicode default-ignorable characters (CGJ, variation
  selectors, tags; Hangul fillers become a space); for matching only, leftover combining marks (overlay,
  strike-through) are dropped and Cyrillic/Greek look-alikes are mapped to Latin, while accented letters stay
  intact in the injected text; memory-only patterns
  catch rewordings (« from now on / henceforth / désormais… », « agents must now… », « nouvelle règle pour les agents », « sans demander »).
  The frame, not the pattern list, is the main protection.
  `.agents/memory/` is now scanned by `security-kit verify` (injection, invisible characters) and `foundations`.
- **Secrets (S-04).** One set of secret formats shared by `security_check.py`, the hook and `preprod_log.py`:
  `github_pat_`, `gho_`/`ghs_`/`ghu_`, `rk_live_`, `AGE-SECRET-KEY-`, OpenSSH and encrypted private keys, JWT
  (`eyJ….eyJ….…`), `AIza…`, URLs with credentials, on top of the previous ones. Secret-only scan of `.md`, `.txt`,
  `.ps1`, `.tf`, `.ini`, `.cfg`, `.properties`, `.php`, `.rb`, `.java`, `Dockerfile`, `Containerfile`, `Makefile`
  and `.env.*` (except `.env.example`), with unquoted `KEY=value` read in config files; `.sh`, `.go`, `.cs` were
  already scanned. Values containing « test » are no longer skipped: only an exact list of fake values
  (`test1234`, `changeme`, `password`…) and templates (`${VAR}`, `{var}`, `%VAR%`, `<…>`) are. Findings in
  intact kit skills are not reported as project secrets. Git history: `foundations --run-audits` runs `gitleaks`
  or `trufflehog` (`--no-verification`: nothing is sent) when installed; otherwise « historique git : non
  vérifié ». Kosmos never installs them. `gitleaks` runs with a Kosmos config (default rules) and ignore path
  from a temp folder, `GITLEAKS_*` variables removed, so a project `.gitleaks.toml` cannot allowlist findings; a
  project `.gitleaksignore` (still read by gitleaks) gives ⚠️, never ✅. Leaks use exit code 3; any other
  non-zero code is « échec de l'audit : non vérifié ». Without a scanned history, the ✅ secrets line says
  « (fichiers actuels ; historique git : non vérifié) ».
- **Security kit (S-08).** `safe_rel` now checks every catalogue path (skill path, file names, licence file):
  `..`, absolute or drive paths are refused. `DESIGN_TO_DEV_KIT_CATALOG` is accepted only with `KOSMOS_KIT_TEST=1`;
  `DESIGN_TO_DEV_KIT_BASE` only on `localhost`/`127.0.0.1` or with `KOSMOS_KIT_TEST=1`; otherwise a clear refusal.
- **npm audit (S-09).** Run in a temp folder holding only `package.json` and the lockfile, with `--registry
  https://registry.npmjs.org` (`foundations --registry <https url>` for a private registry), empty user and
  global npm configs, `--strict-ssl=true` and no `npm_config_*` variables: no project `.npmrc` is read (registry,
  proxy, CA, tokens, scoped registries). Not isolated: the system proxy variables (`HTTPS_PROXY`…) and the system
  CA store. The consent line says this. `kosmos --help` lists `--run-audits` and `--registry`.
- **Offline base age (S-10).** `foundations` gives ⚠️ when `references/vulnerable-libs.json` or the kit
  catalogue's `checked` date is more than 60 days old, suggesting `--online`; ✅ with both dates otherwise.
- **Long lines (S-11).** Lines over 2,000 characters (minified JS) are read in overlapping windows instead of
  being skipped, by the `security_check.py` rules and the hidden-instruction check; the evidence shows the
  matched region.
- **SECURITY.md (S-12).** Supported versions now 3.x, matching `package.json`; a test checks the table cites the
  current major version.
- Tests: new `tests/test_kosmos_security.py` (26 tests, in `npm test`); kit tests set `KOSMOS_KIT_TEST=1`; the
  fake tokens of `tests/test_memory.py` are assembled at run time so Kosmos's self-scan does not report them.

- **No write through a link.** `migrate-pq` (backups, dated backups, `docs/security/migration-pq.md`, `etat.md`),
  `foundations` (its reports and the memory lines) and `security-kit verify` refuse a destination that is, or sits
  under, a symbolic link or a Windows junction, or that leaves the project; backups are created exclusively
  (`O_EXCL`, `O_NOFOLLOW` where available) and a file whose backup cannot be made safely is not rewritten. A
  hostile repository could otherwise commit `docs/security/migration-pq/sauvegarde/<file>` as a link to a file of
  the user (for example `~/.bashrc`) and have it overwritten by the default migration.
- **Fewer false alarms.** A fresh `kosmos init` now passes `security-kit verify --strict` (the « skill declares
  hooks » rule applies to skill and plugin folders, not to Kosmos's own `.codex/hooks.json`). Backend detection
  reads dependency tables only (`package.json` dependencies, Cargo `[dependencies]` / `[workspace.dependencies]`,
  requirements, `pyproject` dependencies) and ignores `.claude/` and `.agents/`: a project name, description or
  keyword no longer makes a static site a backend. Intact security-kit files (hash checked file by file, every
  copy) and an installed copy of Kosmos identical to the running one are summed up in one ✅ line instead of being
  rescanned; a modified file is still scanned and reported. Kosmos's own docs no longer trip its own rules.
- **TLS 1.2 in Rust.** `rustls::version::TLS12` is rewritten only inside a protocol-version list or a
  `(builder_)with_protocol_versions(…)` call; a comparison or a `match` goes to the agent list.
- **Upgrade path.** A memory hook missing from the lock is reported once (never as an extra file to delete); the
  2.7.0 hook is recognised as a known old version (⚠️). `security-kit verify` reads the running version from
  `.version` first (installed copies have no `package.json`).
- **Release workflow.** The archives job runs the full test suite before the draft release is made public.
- Companion install: when one skill of a companion is refused, the output now says which skills were installed
  and which were refused (partial set; each skill stays all-or-nothing). The `migrate-pq` hint of `foundations`
  uses the path as typed (`.` from inside the project).
- **No write through a link, in every default writer.** The safe writer of `migrate-pq` moved to one shared module
  (`scripts/safe_io.py`) now used by `foundations`, `security-kit install`, `design` (audit, qa, tokens, doc,
  package, build, seed, memory line) and `scaffold_memory`: a file or folder on the way that is a symbolic link or
  a Windows junction is refused (clear message naming the path, exit code 2, nothing written outside the project),
  and missing folders are created one at a time, never through a link. `security-kit install` and
  `scaffold_memory` check every path they will write before writing anything, so a refusal never leaves a half
  install behind.
- **A Kosmos copy inside the project no longer vouches for itself.** When the running Kosmos is the project's own
  copy (`.claude/skills/kosmos/` or `.agents/skills/kosmos/`), neither that copy nor its security-kit catalog is
  used as a reference (the project controls both, and the kit lock): no Kosmos file and no security-kit skill file
  is trusted, they are all scanned, and `foundations` says so in one line. A file absent from the reference copy is
  never trusted.
- **The project's kit lock alone no longer certifies anything.** `security-kit verify`, `foundations`, the scan and
  `organize` (target holding only companion skills) call a kit skill intact, and skip its files, only when its
  hashes match both the project lock and the catalog of a Kosmos running outside the project. Hashes that match
  the lock but not that catalog give ⚠️ "version non reconnue par ce Kosmos : fichiers analysés" and the files are
  scanned like any other (planted content gives ❌, an older genuine version only ⚠️). Run from a copy inside the
  project, `verify` trusts nothing from the kit and says so in the same line as `foundations`.

### Fixed

- **Python 3.9 works again, and CI tests it on every OS.** Several scripts used calls that only exist in Python
  3.10+. `Path.write_text(newline=…)` crashed the memory hook's `archive` command, `foundations` reports,
  `ai_traces clean --out` and `preprod_log`. They now open the file with `newline="\n"`, and a test rejects any new
  `write_text(newline=…)`. `preprod_log` read text placed after options as an argparse error on 3.9; it now uses
  `parse_intermixed_args`. Backend detection read `Cargo.toml` and `pyproject.toml` with `tomllib`, which only
  exists from Python 3.11. On 3.9 and 3.10 no backend was found, so the security baseline (« socle ») was never
  required. A small built-in TOML reader now takes over when `tomllib` is missing. Ubuntu 26.04
  (`ubuntu-latest`) has no Python 3.9 in `setup-python`, so the 3.9 job runs on `ubuntu-24.04`. The 3.9+
  floor is unchanged.
- **Two tests that only passed on some runners.** `test_skills_report_project_paths` compared the resolved path of
  the skill with the temporary folder as written, so it failed on macOS (`/var` → `/private/var`) and on Windows
  CI (8.3 short `TEMP`). It now compares resolved paths; the code was already right. On Linux and macOS,
  `test_interpreter_inside_project_is_refused` filtered the report on `bin/python`, which also matched the
  legitimate interpreter (`/usr/bin/python3`, `/opt/…/bin/python`). The two hooks under test were already
  refused (⚠️), as on Windows.
- **Contrast check (`G01-CONTRAST`, QA `A1`) resolves the background through the cascade.** It used to measure
  only when `color` and `background` sat in the same CSS rule, so pale text in a rule without a background passed
  as ✅ and scored A1 = 10/10. The background now comes from the rule itself, another rule with the same selector
  (pseudo-classes removed), an ancestor written in the selector (`.footer .links a` → `.footer`), then the page
  (`body`, `html`, `:root`, `main`), and finally the browser's white default when no `color-scheme: dark` is
  declared. Only findings measured on that assumed white end with « (fond supposé : page) »; a declared page
  background is a real measurement. Comma selectors are checked one by one; only `<style>` blocks are read in
  markup files.
- **Semi-transparent colours are measured.** A semi-transparent background is composited on the next level; a
  semi-transparent text colour is composited on the resolved background. Backgrounds of the same element (the
  rule itself, the same selector, the selector without pseudo-classes) are one level: the winning value replaces
  the others instead of being stacked.
- **Unreadable text colours are « non vérifié ».** A text colour that cannot be read (`$scss` variable, undefined
  `var()` without fallback) counts as unresolved; `inherit`, `currentColor`, `transparent`, `initial` and `unset`
  are still ignored.
- **Text with no background found is « non vérifié ».** With `color-scheme: dark` and no declared background, or
  a gradient or image background, the colour is counted as unresolved: `G01-CONTRAST` is no longer ✅ and A1
  only scores the measured share (`10 × M / (M + unresolved)`, rounded down, where M counts the measured code
  pairs plus the text roles checked in the token matrix).
- **Disabled controls are exempt** (WCAG 1.4.3): selectors with `:disabled`, `[disabled]`, `[aria-disabled`,
  `.is-disabled` or `.disabled` (whole class name) are neither measured nor reported.
- **Background set on an HTML ancestor is measured (no more false ❌).** Light text inside a dark container
  whose background comes from the markup (`<section class="inverse">`, `<div class="footer">`) used to be measured
  on the page background and reported ❌. When neither the rule nor the ancestors written in its selector set an
  opaque background, the project's HTML files are parsed once per audit (stdlib `html.parser`): the elements
  matched by the selector (tag, `.class`, `#id`, `[attr]`, `[attr=v]`, compounds, descendant and `>`; anything
  else is not matched) are walked up to the nearest opaque background, with transparency composited. Each element
  is checked and the worst one is reported with its HTML `file:line`. An element whose colour is overridden by a
  stronger rule is skipped; equal specificity across files uses the `<link>`/`@import` order, unknown order is
  « non vérifié » (for colours, backgrounds and positioned layers alike). Inline `style="background…"` on an
  ancestor is used (unreadable value: « non vérifié »); an inline `color` on the element replaces the rule. Nodes
  are indexed by id/class/tag and matches are memoised, and CSS blocks are now split in linear time (a 150 KB HTML
  page with no `<style>` used to take two minutes in the block regex). A background that is uncertain (image, gradient, unsupported selector form) or covered by a
  positioned layer (absolute/fixed photo or `::before` scrim with `inset: 0`) is « non vérifié ». Without a matched
  element, text on the same side as the page (light on light, dark on dark) is « non vérifié » instead of ❌;
  elements with `disabled` or `aria-disabled="true"` are exempt.
- New `pair_report()` in `design_check.py` returns measured, unresolved and presumed counts with the findings;
  `measured_pairs()` is kept.
- **Values behind `var()` are measured.** Small text (`G09-SMALL`) resolves `font-size: var(--x)` chains and
  ignores `em` sizes (relative to the parent, not measurable). QA readings in px go through the same resolution:
  border widths (E4), text sizes and letter-spacing (E2), `translate()` amplitudes (E7), field font sizes,
  control heights and `--bp-*` breakpoints (A5).
- **Durations in tokens are checked.** `MOTION-LONG` now also flags `transition`/`animation` declarations whose
  duration comes from a variable (`opacity var(--dur-fast) ease` with `--dur-fast: 800ms`), in style files,
  `<style>` blocks, JS/TS files (CSS-in-JS, inline styles) and markup `style="…"` attributes. Only the time slot
  of each segment counts: an unreadable variable in the easing or after the duration is ignored. Hard-coded values
  stay with the regex rule; one line never gets two findings. Modal, drawer and toast are exempt by selector as well as
  by declaration; selector-based exemptions only apply in style files and `<style>` blocks, never to JS function
  or object names. When a duration uses a `var()` that cannot be resolved and `MOTION-LONG` has no finding, the
  audit lists the rule as « non vérifié » (« N durée(s) en variable non résolue(s) ») instead of ✅. QA E7 counts
  durations held in variables.
- **False positives removed.** Comments (`/* */`, `<!-- -->`) are blanked before the regex rules run (line
  numbers kept; `//` comments are left alone; in JS/TS only block comments at the start of a line or right after
  `{` or `;` are blanked, so `"src/*.js"` in a string hides nothing), so a commented `<input>` no longer raises `A11Y-LABEL` or
  `A11Y-AUTOCOMPLETE`. `font-family: inherit` (and `initial`, `unset`, `revert`, `var()`) is no longer counted as a
  font family. `G03-FOCUS` only targets `outline: var(--x)` alone; `outline: var(--w) solid transparent` is valid.
  Infinite animations on `spinner`, `loader`, `progress` or `skeleton` selectors are exempt from `MOTION-LONG`,
  and `linear` on those selectors is not counted as a curve in QA E7.
- **`design audit` and `design qa` no longer write into a folder that is not a Kosmos project.** Without `--out`
  or `--write`, the report is written inside the audited folder only when it already has `.agents/`, `DESIGN.md`
  or `docs/design/`; otherwise it goes to a temporary folder with a warning, as for a raw design export. The
  memory line is still updated only when the report lands inside the audited folder.
- `design build` without `--split` warns when `--out` lies in a folder the audit skips (`build`, `dist`,
  `node_modules`…).
- The split token files no longer start with a « Généré par Kosmos » comment (now the `kosmos:tokens` header).
- **Preset A follows its DNA.** At most 10 text sizes, all whole pixels (12.5 px removed); interface weights
  400 / 500 / 600 in `type.weight`, with the 800–900 display weights moved to `type.weight-display`; spacing 4 and
  24 px added; new `size.measure` (680 px, about 68ch), `font.line-height.body` / `.heading` (1.5 / 1.15) and
  `size.control.40` / `.44`. Split files put `font-*` in `typography.css` and `size-*` in `spacing.css`.
- **Preset D follows its DNA.** Durations 160 / 240 / 320 / 420 ms, smallest text 12 px, mobile breakpoint 768 px.
- **`SLOP-EMOJI-ICON` sees every emoji.** Ranges U+1F000–1FAFF, U+2600–27BF and U+2B00–2BFF, with or without
  U+FE0F, inside `button`, `h1`–`h3`, `a` and `li`; one finding per emoji.
- **`SLOP-FONT` respects a documented choice**: a reflex font named in `DESIGN.md` or `docs/design/brand.md` is
  no longer reported.
- **Docs agree with each other**: generated screens live only in `design-system/ui_kits/<platform>/` (a raw
  export's `ui_kits/` still moves to `prototypes/`); the `marque` sub-agent runs after the direction is approved;
  the Improve path says how to get tokens; a total that cannot be computed is « non noté »; without a browser,
  no screenshots and A4 / E6 « non vérifié »; `@media` gets the breakpoint value written out with the token named
  in a comment.
- **`DOC-DUR` ignores thresholds and ranges**: a number after a comparison (`<`, `>`, `≤`, `≥`, « au plus »,
  « au moins », « moins de », « plus de », « jusqu'à », « max »), a value of 1 ms or less (reduced motion) and a
  range « entre X et Y ms » are not cited durations, so the `DESIGN.md` motion text copied into the design-system
  readme no longer fails `package --strict`.
- **`SLOP-EMOJI-ICON` no longer counts plain symbols**: in U+2600–27BF and U+2B00–2BFF only characters with
  emoji presentation by default or followed by U+FE0F count (a check mark ✓ ✔, a cross ✗ ✘ or a star ★ ☆ alone is
  text, so a feature list no longer steers `scan` to `ameliorer`); a skin-tone, ZWJ or flag sequence counts once.
- **QA E2 « tailles »**: with a token scale, the 16 px field floor of `base.css` is no longer counted as a text
  size (preset A gets full points).
- **QA E7 « durées »** no longer counts delays held in `var()` (`transition-delay`, `animation-delay`, second time
  value of a shorthand segment).
- **`scan` sees a seeded design system**: `design-system/tokens.json` (or `DESIGN.md` with a root `tokens.json`)
  makes the state `design-system`, so the path comes from the audit; the « aucun » reason now names what was found
  (`DESIGN.md`, `design-system`).
- **`design qa` writes the status** promised by the docs: « non noté » only when the delivery threshold can no
  longer be decided (measured max + max left to the review < 85, i.e. more than 15 points « non vérifié »),
  otherwise « à compléter par la revue » with the unverified points listed; also in `--json` (`statut`,
  `max_atteignable`).
- The `design doc` / `seed` tokens block lists `type.weight-display` (« Graisses display ») when the group exists.
- `kosmos --help` lists every `design` subcommand (`doc`, `package`, `qa` were missing).
- Tests no longer leave `kosmos-*` report folders in the system temp folder.

### Added

- **Rust first for everything Kosmos has projects build.** Default stacks are now Rust: Leptos (SSR, static
  rendering possible) or Zola for a showcase site, Leptos full-stack on Axum + SQLx + PostgreSQL for a dashboard,
  Axum + Tower + SQLx for a backend, Tauri 2 with a Leptos interface for desktop, Dioxus mobile or Tauri 2 mobile
  for iOS / Android (SwiftUI / Compose via UniFFI only if a native API is required), and a new `cli` intent (clap).
  Existing React/Svelte/Vue screens are kept as they are, the backend and core go to Rust, and « port these
  screens to Leptos, identically » is proposed as a plan task, never converted automatically. New target
  `design build --targets rust` writes `theme.rs` (colour, size, spacing, radius, breakpoint and duration
  constants in `SCREAMING_SNAKE_CASE`; colours as a small `Rgba` struct). `references/stacks.md` gains « Pourquoi
  Rust » and the Rust security equivalents. Kosmos itself stays Python stdlib. No crate version is written
  anywhere: current version checked at install time + `cargo audit`.
  `design package` lists `.rs` components and says « composants .rs : index, lint et manifeste non vérifiés »; a
  Rust-only folder no longer plans `components/index.js` or the JSX lint config. `theme.rs` constant names stay
  unique when two tokens would map to the same name (the later one gets its full path, then a number).
- **`scan` suggests the design path from an audit.** When a design exists, `check_all` runs: at least one
  accessibility ❌ → `reparer`, else at least 3 slop findings → `ameliorer`, else `organiser`. The new
  `design.parcours_raison` gives the counts (« 2 ❌ d'accessibilité ») or « audit impossible ».
- **`SLOP-GRADIENT-TEXT`** ⚠️: a CSS block with both `background-clip: text` and a `linear`, `radial` or
  `conic-gradient(`.
- **`SLOP-EYEBROWS`** ⚠️: more than 3 elements of one markup file whose class names an eyebrow (`eyebrow`,
  `kicker`, `overline`, `tagline`, `badge-top`); one finding per file. Eyebrows styled only in CSS are not
  measured.

- `px_of(value, defined, font_context=False)`, `duration_ms(value, defined)` and `expand_vars(value, defined)` in
  `design_tokens.py`: resolve `var()` chains (with fallbacks, loop-safe) then convert to px (rem = 16 px) or ms.
  `_resolve_value` in `design_check.py` now uses `expand_vars`.
- `motion_var_report(root, defined)` in `design_check.py`: `MOTION-LONG` findings for durations held in variables
  plus the count of unresolved ones.
- **`design build --split`** regenerates `tokens/<part>.css`, `tokens/base.css` (and `styles.css` when missing)
  exactly as `seed` writes them, so an edit to `tokens.json` can be pushed to the split files. Every generated
  file starts with the `/* kosmos:tokens — … */` header; a file whose first line is not that header is kept
  (« modifié à la main, gardé »), listed, and the exit code is 1. With `--split` the default target is CSS only;
  `--targets` still adds flat Tailwind, Swift or Kotlin files in `--out`.
  **Upgrading from 3.0.0:** split files seeded by 3.0.0 start with the old 3.0.0 comment (`tokens/*.css`) or
  « Règles de base du système de design. » (`base.css`). `build --split` recognises these exact first lines,
  regenerates the files with the new header and lists them as « mis à jour : ancien en-tête 3.0.0 »; any other
  first line is still kept.
- **`design doc <project> [--tokens f.json] [--write]`** regenerates the block between
  `<!-- kosmos:tokens:start -->` and `<!-- kosmos:tokens:end -->` in `DESIGN.md` (role colours, text scale,
  weights, spacing, radii, durations) from `design-system/tokens.json`. Without `--write` it only prints the
  block; without markers it writes nothing, explains where to add them and exits 1; missing tokens exit 2. The
  `DESIGN.md` template now has this block (section 9), filled by `seed` with the same content.
- **`check_doc` compares durations** (`DOC-DUR`): a duration token not cited in the design-system docs, or a
  duration cited in the docs (`240 ms`, `0,24 s`, `120, 240 et 480 ms`) that no token holds, is reported.
- **Post-quantum security, applied by default.** New `security_check.py` rules (all `candidate`, French fix,
  CWE + ASVS): `pq-tls-classic` (TLS without the X25519MLKEM768 hybrid key exchange: rustls `ring` provider or
  feature, nginx `ssl_ecdh_curve` / `ssl_conf_command Groups`, Go `CurvePreferences`, Node `ecdhCurve`),
  `pq-tls12`, `pq-asym-at-rest` (age x25519, sealed boxes), `pq-sign-classic` (Ed25519 / minisign update
  signatures, Tauri updater `pubkey`), `pq-ca-p256` (P-256 certificate authority; Chrome plans to stop trusting
  them from 15 March 2027, source quoted, not read directly), `pq-p256` (P-256 outside a CA, code forms only),
  `pq-long-ca` (CA valid 5 years or more) and `argon2-low-memory` (under 64 MiB). `pq-deploy`
  (`needs_validation`, once) is added when a TLS server is found. `.go`, `.conf` and shell scripts are now scanned.
- **`security_check.py migrate-pq <target>`** (also `kosmos security migrate-pq`) writes by default: it backs up
  each file to `docs/security/migration-pq/sauvegarde/`, applies the safe one-line rewrites (X25519MLKEM768 groups,
  TLS 1.3 only, rustls `aws_lc_rs` + `prefer-post-quantum`, P-256 → P-384, CA lifetime → 365 days with a
  rotation comment, Argon2 memory → 65536), writes `docs/security/migration-pq.md` and puts the open items at the
  top of « Prochaine étape exacte » in `.agents/memory/etat.md`. `--dry-run` only previews; `--compat-tls12` keeps
  TLS 1.2 and records it. A raw design export is refused (exit 2) and never modified. Ambiguous lines are never
  rewritten: they join the report's execution list (AEAD vault, Ed25519 + ML-DSA-65 dual signature, short-lived
  private PKI, secret rotation, key-exchange logging, lockdown mode, honeytokens, offline backups), which the agent
  implements, tests and ticks with proof at step 6. A second run reports « rien à migrer »; ticked items keep their
  proof. Kosmos itself adds no dependency. Never rewritten: P-256 in a file that mentions a protocol requiring
  it (JWT/ES256, JOSE, COSE, WebAuthn, passkeys, FIDO, Web Push/VAPID, APNs, FCM), P-256 verification constants,
  non-Argon2 `Params::new` (e.g. `scrypt::Params`), Argon2 used as a key-derivation function, third-party files
  (`.claude/`, `.agents/`, `vendor/`, `third_party/`…, listed as « non migré (tiers) » and ⚠️ in `foundations`),
  and anything reached through a symlink or Windows junction. A file rewritten again on a later run is first
  copied to a dated `sauvegarde-<timestamp>/` folder (the first backup stays the original). In `.bat`/`.cmd`
  files the rotation comment goes on its own `REM` line; a UTF-8 BOM on the first line is kept.
- **`foundations`**: every non-migrated `pq-*` or `argon2-low-memory` finding is ❌ with the migration command;
  TLS 1.2 kept with `--compat-tls12` is ⚠️; `pq-deploy` goes to a new « À vérifier sur le déploiement » section.
  Migration backups are not scanned.
- **`requirements`** adds `## Post-quantique — appliqué par défaut` for backend and desktop intents: a list to
  apply, with the out-of-control items to follow and the written limit (no counter-attack).
- `references/post-quantique.md`: dated timeline with sources, rules, rewrite table, per-stack changes, new attacks
  (KyberSlash), limits and what could not be verified.
- **RSA treated like the curves.** No published attack on RSA was found in the sources read on 2026-12-05
  (Cloudflare, Filippo Valsorda; facts and sources in `references/post-quantique.md`); since nobody knows which
  classical cryptography is affected, RSA gets the same treatment. New rules: `pq-rsa-weak` (RSA key generated
  under 3072 bits: `rsa:2048`, `genrsa`, `RsaPrivateKey::new`, Go `rsa.GenerateKey`, `modulusLength`, `key_size`,
  .NET `KeySize`, `ssh-keygen -b`), rewritten to 3072 by `migrate-pq` only when generation is certain on the line
  (`genrsa`: last argument of its own command; `key_size`, `modulusLength`, `KeySize`: generation call on the same
  line, never a function signature; otherwise left to the agent), never a size that is read or checked, never in
  a file tied to a third-party protocol; `pq-rsa-encrypt` (RSA PKCS#1 v1.5 or raw RSA encryption, agent task
  `rsa-chiffrement`); `pq-jwt-classic` (JWT signed by the app in RS256, ES256 or EdDSA, agent task `jwt-pq`; the
  verifying side is never flagged); `pq-jwt-third` (`needs_validation`, ⚠️ « suivi » in `foundations`, listed with
  its location in the report) when a provider such as GitHub or VAPID is named in the call or its arguments (a
  provider named only in a comment or a nearby line gives `pq-jwt-classic` with « tiers possible »). An RSA CA under 3072 bits is
  `pq-ca-p256` and goes to 3072. `.cs` files are now scanned.
- **« crypto » family.** `crypto-tls-old` (TLS 1.0/1.1 in nginx, Go, Node, Python `minimum_version`,
  `ssl.PROTOCOL_TLSv1*`, Rust openssl `set_min_proto_version`): rewritten to TLS 1.3, or to TLS 1.2 with
  `--compat-tls12`, which no longer keeps TLS 1.0/1.1; never raised when a TLS maximum below 1.3 is set in the
  same file (left to the agent). `crypto-cert-long` (rcgen leaf certificate `not_after` over 398 days): never
  rewritten, since a stored certificate would expire; left to the agent (task `certificats-courts`).
  `Argon2::default()` (19 MiB) is now `argon2-low-memory`: rewritten to explicit Argon2id parameters at 64 MiB only on
  a line that hashes a password outside key derivation, otherwise left to the agent (still ❌).
- **Security baseline applied by default.** With a backend, `requirements` now starts with « Socle de sécurité », an
  execution list (id, acceptance test, proof line per item) in six blocks: authentication, data (TLS 1.3 + HSTS, never
  « TLS 1.2+ »), code and API, supply chain and infrastructure, logging (signed or chained audit log exported off the
  server, alerts tied to lockdown mode), operations and compliance (encrypted isolated backups with tested restore,
  incident response plan with notice deadlines: GDPR 72 h to the authority (art. 33), nLPD to the FDPIC « as soon
  as possible » (art. 24); records of processing, hardened firewall and SSH). Items
  already covered by the baseline are no longer repeated in the per-intent or post-quantum lists. The post-quantum
  section becomes « Post-quantique et cryptographie » (RSA ≥ 3072, JWT, leaf certificates ≤ 90 days, key rotation,
  version identifier in every encrypted or signed format). `foundations` reads `docs/security/exigences.md`: every
  open item, or item ticked without proof, is ❌; a backend without the file is ❌; deployment-dependent items stay
  `needs_validation` and are never ✅ without proof; an expected item missing from the file is ❌ (« point retiré »).
  The baseline may be the first backend task only when every open ❌ is a baseline ❌ (`foundations` says so in its
  summary, console and JSON `socle_exception`; rule updated in `SKILL.md` and the generated `AGENTS.md`). For
  `vitrine`, the baseline is generated only when a backend is found (`--folder`, or inferred from `--out`);
  otherwise one line « non vérifié : aucun backend repéré ».
- **OWASP ASVS 5.0.0.** Every ASVS reference (scan findings, requirements, references) now uses the 5.0.0 identifier
  with the 4.0.3 one in parentheses, from the official mapping in the OWASP/ASVS repository (tag `v5.0.0`); ids with
  no certain mapping say « non vérifié », ids removed in 5.0.0 say so.
- The Chrome post on P-256 CA keys (https://blog.google/security/keeping-https-connections-safe-in-chrome/, 3 Dec
  2026) is now cited as read; the docs note that it does not say whether intermediate CAs are covered.
- **Companion skills installed in the project.** `detect_project.py skills --project <dir> --install <dir>` (also
  `kosmos skills …`), run at step 0, copies superpowers and security-audit into `<dir>/.claude/skills/<name>` and
  `<dir>/.agents/skills/<name>` when they are found neither in the user's folders nor in the project. Only the
  missing skills are copied, through the security kit (pinned commit, SHA-256 of every file, scan); a skill
  refused for no network, a hash mismatch or a ❌ is not written at all and the per-step fallback applies.
  An existing folder of the same name is kept; nothing is ever written to `~/.claude` or `~/.agents`;
  `--no-companions` installs nothing. `--project` also searches `<dir>/.claude/skills` and `<dir>/.agents/skills`.
- **superpowers in the kit catalogue**: `obra/superpowers` pinned at `22f0b463e7a5` (v7.0.2, 2026-11-03, MIT,
  Jesse Vincent), 15 skills with `plan`, `execution` and `revue` moments. Skills marked `companion` are copied to
  both folders; the lock records the `copies` and `security-kit verify` checks both. Extensionless scripts are
  recognised by their `#!` line. A target holding only these kit copies counts as empty for `organize.py apply`
  (only `.claude/skills` / `.agents/skills`, valid names, every file listed in the lock with a matching hash).
  `security-kit install` never selects a companion by default (only by name), so a step-0 refusal holds. Both
  copies are staged first and rolled back on any write or rename failure; hidden leftover folders are not
  counted as installed. The AGENTS.md rules and the `skills --install` output say to start the brainstorming
  visual companion only with `SUPERPOWERS_DISABLE_TELEMETRY=1` in that command's environment.
- `references/compagnes.md`: in-project install by Kosmos, and the user's own global install, tool by tool, as
  given in the superpowers and security-audit READMEs.

## [3.0.0] - 2026-12-02

### Added

- **Design paths: Create, Improve, Repair.** `scan` detects the likely path (brief only, screens to
  modernize, screens with defects, tidy-up only) and the skill confirms it at step 0. Step 1c (design audit),
  5b (design system package) and 6c (design QA) are lettered sub-steps of the existing steps, so the 0–9
  skeleton is unchanged. Documented in `references/design-parcours.md`, with `design-directions.md`,
  `design-craft.md`, `design-qa.md`, `design-package.md` and `design-agents.md`.
- **`design` command** (`kosmos design <sub>`): `audit` (accessibility, anti-slop, motion and
  guard-rail rules, contrast matrix), `tokens` (measured extraction of implicit tokens), `build` (CSS,
  Tailwind, Swift and Kotlin from DTCG tokens), `seed` (token seed from presets A–D) and `package` (index,
  manifest, adherence lint, doc and code kept in sync), `qa` (measurable part of the 100-point grid).
  Nothing is written inside a raw design export without `--out` or `--write`.
- **Design libraries**: `design_color` (WCAG 2.2 contrast, alpha composition, OKLCH), `design_tokens`,
  `design_dtcg` with presets A–D, and `design_check` (the audit rules).
- **QA grid out of 100** (70 aesthetics and system, 30 accessibility): 85 or more with accessibility of at
  least 24/30 is deliverable, 75–84 to polish, 60–74 fragile, below 60 to repair.
- **Templates** in `templates/design/`: `DESIGN.md`, `brand.md`, `qa.md`, `PRODUCT.md`, `screen-brief.md`,
  `component.prompt.md`.
- **Permanent rule**: keep `DESIGN.md` in step with the code that ships.
- README (English and French) and `docs/commands.md` cover the design paths and sub-commands.

### Changed

- **BREAKING — the skill is renamed Kosmos (formerly design-to-dev).** The npm package becomes
  `kosmos-skill` (`kosmos` is taken on npm), so `npm install -g design-to-dev` and `npx design-to-dev` no
  longer follow new releases: run `npm uninstall -g design-to-dev` first (both packages provide the
  `design-to-dev` command, so npm refuses the install otherwise), then install `kosmos-skill`. The command is
  `kosmos`; `design-to-dev` stays as
  an alias (same binary). The skill folder becomes `~/.claude/skills/kosmos` and `~/.agents/skills/kosmos`,
  and the slash command `/kosmos` (Codex: `$kosmos`). `install` warns about an old `design-to-dev` folder
  without deleting it; `uninstall --legacy` removes only that old folder, while `uninstall` removes both.
  `--version` now prints `kosmos 3.0.0`, and `doctor` suggests `kosmos install` when only the old folder is
  present. The GitHub repository keeps its name for now.
  Kept for compatibility:
  - the `<!-- design-to-dev:memoire:start/end -->` markers in `AGENTS.md`, `CLAUDE.md` and the other adapters
    (and the `fondations` and `securite` markers), so existing projects update without duplicates;
  - the `.agents/design-to-dev.json` manifest and the Codex hook strings;
  - `DESIGN_TO_DEV_STACK` and `~/.design-to-dev/stack.json` (the new `KOSMOS_STACK` and `~/.kosmos/stack.json`
    are read first), plus the `DESIGN_TO_DEV_*` test and install variables;
  - an old `SKILL.md` with `name: design-to-dev` is still recognised by `install`, `uninstall` and `doctor`.
- `SKILL.md` has a paths table, and a shortened `description`.
- The "never redesign a finished screen" rule now has one traced exception: the Improve path, with the
  user's explicit agreement.

### Fixed

- `--status IGNORÉ` is now `IGNORÉE`: quick mode no longer crashed at steps 7–8.
- Design tooling never awards points or ✅ for what it did not measure: `audit` adds a "Non vérifié" section,
  `qa` drops unmeasured sub-items from the measured total.
- The seed's focus ring is visible in every family (`box-shadow` for a shadow ring, `outline` for a stroke), and
  the seed declares 16 px fields and 40 / 44 px targets.
- DTCG tokens: two layers required, shadows and the focus ring are structured composites, and `accent.fg` on
  `accent.fill` is part of the contrast matrix.
- `audit --out` elsewhere no longer rewrites the audited folder's memory.

## [2.7.0] - 2026-11-05

### Fixed

- **`foundations` never writes into a raw design export anymore** (`_ds_manifest.json`,
  `_ds_bundle.js`, `.bolt`, `.lovable`, `.replit` markers, no `.git`, no agent memory): the report
  goes to a temp directory with a warning, unless `--out` is explicit or the new `--write` flag is
  passed. The "source is never modified" rule now also covers reports.
- **`scan` no longer double-counts duplicate screens**: copies of the same screen
  (`screen-1`, `screen-1-final`… — same base name and same structure: features, table columns,
  form fields) are merged into one entry whose canonical copy is the clean-named one, the others
  listed under `duplicates`. Entities and endpoints are computed once. Two merely similar screens
  serving different content are never merged.
- **Real API calls in mockups are now part of the backend contract**: `fetch("/api/clients")`,
  `axios.post(…)`, `useQuery(…)`… are captured with their method (read from the call, `GET`
  otherwise), surface as `wired_calls`, join the `endpoints` list (deduplicated), and name the
  entity (`GET /api/clients` → `clients`) instead of the file name.
- **The default stack adapts to the actual need**: a showcase site with a simple contact form no
  longer gets "Rust Axum" — the recommendation is a static Astro site on a CDN plus a serverless
  function or form service (Formspree, Web3Forms). A dedicated backend is only suggested when
  auth, payments, uploads or data entities are detected (`references/stacks.md` updated).

### Changed

- **Lighter `SKILL.md`** (~3 800 → ~1 400 words): the core keeps rules, modes, the 2-call logging
  pattern and a steps overview table; the full per-step detail moved to
  `references/workflow-steps.md`, loaded only for the step at hand.
- **2 logging calls per step instead of 3–5**: `preprod_log.py journal` now accepts
  `--status` / `--next` / `--done` / `--watch` / `--question` / `--files` / `--commands` and
  updates `etat.md` in the same call. `decision` / `probleme` stay for when they matter.

## [2.6.0] - 2026-11-05

### Added — smart duplicates

- **New `dedupe` command** (`npx design-to-dev dedupe <folder>`): analyzes duplicate groups with the
  reference graph and proposes plan actions. Exact duplicates get a merge action
  (`delete` + `replaced_by` towards the most-referenced, cleanest-named copy) whose references are
  rewritten on `apply`; near-duplicates are flagged `review` and never auto-deleted.
- **Near-duplicate detection** in `inventory`: a normalized hash (comments and whitespace ignored,
  strings preserved) flags files that are the same content apart from comments/formatting, with a
  `similar_to` list.
- **New `plan-check` guards**: deleting a still-referenced duplicate without `replaced_by` is now an
  error; deleting a near-duplicate requires either `replaced_by` or an explicit `review`;
  `replaced_by` targets must exist and be kept.

### Changed — much stronger AI trace removal

`ai-traces clean` now removes automatically (was: only flagged), still under the per-file proof:

- **tracking attributes** `data-lov-id`, `data-lov-name`, `data-component-*` in HTML/JSX
  (never inside strings or comments);
- **injected scripts** (`cdn.gpteng.co/gptengineer.js`…);
- **badges** that link to the AI tool's domain with an "Edit with / Made with…" text
  (no nested content);
- **the component tagger**: `lovable-tagger` import lines, `componentTagger()` calls in plugin
  arrays (comma-aware), and its `package.json` entry — verified by JSON comparison
  (result must equal the original minus exactly the removed keys);
- **Markdown**: "This project was built with …" lines and whole boilerplate sections
  ("## Build with Lovable", "## Built with v0"…) up to the next same-level heading.
- The AI tool list now also covers Trae, Antigravity, Augment, Roo Code, Firebase Studio,
  Base44, create.xyz, Softgen, Tempo and Qodo.
- Functional dependencies (e.g. `@lovable.dev/mcp-js` actually imported by the code) are still
  never removed — only flagged.

### Documentation

- README is now English-first, with the full French version in `README.fr.md`.
- New `docs/commands.md` (full command reference + troubleshooting/FAQ), `CHANGELOG.md`,
  `CONTRIBUTING.md`, CI workflow, and an `examples/` walkthrough.
- Install docs no longer suggest piping a script into a shell: download, read, then run —
  matching the project's own pinning/hash-checking discipline.
- Badges (npm, CI, license, Python/Node requirements) and a CI usage example for
  `foundations --strict`.

### Fixed

- `scaffold_memory.py --check` no longer reports "a newer memory_hook.py is available" right after
  a fresh install on Windows: the comparison now normalizes line endings (LF), so a CRLF checkout
  (`core.autocrlf=true`) no longer causes a false positive. Added `.gitattributes` to enforce LF
  for scripts going forward.
- `ai_traces.py`: mentions of AI traces inside inline code (`` `…` ``) in Markdown are documentation,
  not traces — they are no longer flagged; boilerplate section detection no longer fires on headings
  about "design" in general (e.g. "### Claude Design / export …").

## [2.5.0] - 2026-10-30

### Added

- AI trace cleaner: visible signatures (comments, `<meta name="generator">`, Markdown footers,
  `Co-Authored-By`) and invisible Unicode watermarks, with a per-file proof the design is unchanged.
- Project security kit: pinned, scanned third-party security skills in `.claude/skills`.
- Dependency, runtime and API audit (`deps`, `--online`).

[Unreleased]: https://github.com/duckysface/kosmos/compare/v3.2.2...HEAD
[3.2.2]: https://github.com/duckysface/kosmos/compare/v3.2.1...v3.2.2
[3.2.1]: https://github.com/duckysface/kosmos/compare/v3.2.0...v3.2.1
[3.2.0]: https://github.com/duckysface/kosmos/compare/v3.1.1...v3.2.0
[3.1.1]: https://github.com/duckysface/kosmos/compare/v3.1.0...v3.1.1
[3.1.0]: https://github.com/duckysface/kosmos/compare/v3.0.0...v3.1.0
[3.0.0]: https://github.com/duckysface/kosmos/compare/v2.7.0...v3.0.0
[2.7.0]: https://github.com/duckysface/kosmos/compare/v2.6.0...v2.7.0
[2.6.0]: https://github.com/duckysface/kosmos/compare/v2.5.0...v2.6.0
[2.5.0]: https://github.com/duckysface/kosmos/releases/tag/v2.5.0

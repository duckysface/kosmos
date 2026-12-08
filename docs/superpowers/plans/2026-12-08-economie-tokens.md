# Économie de tokens — plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Kosmos installe dans chaque projet un garde-fou qui arrête les délégations mal dimensionnées, quatre sous-agents à modèle fixé, des consignes d'hygiène, et fournit `kosmos tokens` pour mesurer le gaspillage.

**Architecture:** Un module pur `delegation.py`, copié à côté du hook mémoire et verrouillé comme lui, décide d'une délégation : il laisse passer, refuse ou avertit. `memory_hook.py` l'appelle sur `PreToolUse` / `Agent`. `scaffold_memory.py` installe le module, le matcher, la variable d'environnement, les agents et les consignes. `scripts/token_report.py` lit les transcripts locaux et n'affiche que des nombres.

**Tech Stack:** Python 3.9+ (bibliothèque standard seulement), Node pour `bin/cli.js`, tests `unittest` lancés par `npm test`.

**Spec:** `docs/superpowers/specs/2026-12-08-economie-tokens-design.md`. Les chiffres de départ et le script de référence sont dans `docs/superpowers/specs/2026-12-08-economie-tokens-mesure.py`.

## Global Constraints

- Python 3.9+, stdlib seulement. Aucune dépendance ajoutée. CI : ubuntu, windows, macos × 3.9, 3.13.
- Le garde-fou ne casse jamais une session : toute exception ou entrée inattendue → laisser passer (pas de sortie, code 0).
- Sortie « refuser », sur stdout, code 0 : `{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "<raison>"}}`.
- Mode `prevenir` : pas de refus. La même raison part en `additionalContext` via `hookSpecificOutput`.
- Modes : `bloquer` (défaut, projets neufs ET projets mis à jour), `prevenir`, `off`.
- Modèle conseillé par type de tâche : `recherche` → `haiku`, `execution` → `sonnet`, `relecture` → `opus`, `conception` → `opus`. `fable` seulement sur demande de l'utilisateur.
- `.claude/settings.json` reçoit `"env": {"CLAUDE_CODE_SUBAGENT_MODEL": "sonnet"}` sans écraser une valeur existante. `CLAUDE_CODE_SUBAGENT_MODEL_FORCE` n'est jamais posé.
- Tout fichier de `.agents/hooks/` est dans `HOOK_FILES` et couvert par `.agents/hooks.lock.json`. `kosmos security-kit verify .` reste vert sur un projet neuf.
- Le rapport n'affiche jamais le texte d'un prompt, d'une réponse ou d'un résultat d'outil. Les chemins de projet sont réduits au nom du dossier.
- Aucun envoi réseau, aucune télémétrie.
- Docs : README.fr.md en français simple (contrôlé par `tests/test_design_docs.py`), README.md en anglais. Aucune trace d'IA dans les fichiers (`python -X utf8 scripts/ai_traces.py scan .` : pas de nouveau constat).
- Commits : `git add` avec des chemins explicites, jamais `.superpowers/`. Trailer `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

1. Entrée de hook malformée (stdin vide, `tool_input` non dict, `model` non chaîne), transcript illisible ou absent → la délégation passe, aucune trace d'erreur sur stdout. Test en tâche 2.
2. Transcript de plusieurs dizaines de Mo → seule la fin est lue (256 Kio au plus), le hook reste rapide. Test en tâche 1.
3. `.agents/delegation.json` invalide (JSON cassé, mauvais types, mode inconnu) → valeurs par défaut, garde-fou actif, une ligne dans `doctor`. Test en tâche 1.
4. `model` passé sur l'appel d'un agent défini avec son propre modèle (par exemple `fable` sur `kosmos-chercheur`) → c'est le modèle de l'appel qui est jugé. Test en tâche 1.
5. Détection de tâche indépendante de la casse, des accents et de la langue (« Recherche », « search the web ») ; un mot d'action ou de jugement l'emporte sur un mot de recherche. Test en tâche 1.
6. `kosmos tokens` sur une machine sans transcripts, ou avec des lignes corrompues → message clair, code 0. Test en tâche 4.

---

### Task 1: Module de décision `delegation.py` et table de référence

**Files:**
- Create: `references/delegation.json`
- Create: `templates/agents/hooks/delegation.py`
- Create: `tests/test_delegation.py` (à ajouter au script `test` de `package.json`, après `tests/test_memory.py`)

**Interfaces:**
- Produces, dans `templates/agents/hooks/delegation.py` :
  - `DEFAULTS: dict`. Copie exacte du contenu de `references/delegation.json`. Un test vérifie l'égalité.
  - `load_config(root: Path) -> tuple[dict, list[str]]` : fusionne `DEFAULTS` et `<root>/.agents/delegation.json`.
    - Pour les listes de mots : surcharge clé par clé et union.
    - Retourne aussi les problèmes rencontrés (fichier invalide, mode inconnu → mode par défaut).
  - `agent_models(root: Path, config_home: Path) -> dict[str, str | None]` : lit le `model:` du frontmatter des `*.md` dans `<root>/.claude/agents/` et `<config_home>/agents/`.
    - Le projet l'emporte sur le dossier utilisateur.
    - `inherit` ou une clé absente → `None`.
  - `last_user_text(transcript_path: str, max_bytes: int = 262144) -> str` : texte du dernier message `user` qui n'est pas un résultat d'outil, cherché dans la fin du fichier. Toute erreur → `""`.
  - `task_kind(subagent_type: str, description: str, prompt: str, cfg: dict) -> str` : renvoie `recherche`, `execution`, `relecture` ou `conception`.
  - `decide(tool_input: dict, user_text: str, cfg: dict, models: dict) -> dict | None` : `None` pour laisser passer, sinon `{"action": "deny"|"warn", "reason": str, "kind": str, "suggested": str}`.

- [ ] **Step 1: Écrire `references/delegation.json`**

Clés et valeurs exactes :
- `version` : 1.
- `mode` : `"bloquer"`.
- `modeles` : `{"recherche": "haiku", "execution": "sonnet", "relecture": "opus", "conception": "opus"}`.
- `chers` : `["opus", "fable"]`.
- `sur_demande` : `["fable"]`.
- `agents_lecture` : `["Explore", "web-fetch", "claude-code-guide", "kosmos-chercheur"]`.
- `agents_modele_propre` : `["Explore", "Plan", "fork"]`.
- `mots_recherche`, `mots_action`, `mots_jugement` : listes FR et EN, en minuscules et sans accents.
  - `mots_recherche` contient au moins : cherche, trouve, lis, liste, resume, verifie, explore, inventaire, search, find, look up, read, fetch, summarize, list.
  - `mots_action` contient au moins : implemente, corrige, ecris, modifie, refactor, ajoute, cree, implement, fix, write, edit, build, apply.
  - `mots_jugement` contient au moins : relis, revue, audite, juge, critique, review, audit, design, architecture, plan.
- `levee` : `["utilise fable", "use fable", "avec fable", "with fable", "utilise opus", "use opus", "avec opus", "with opus"]`.

- [ ] **Step 2: Écrire les tests qui échouent (`tests/test_delegation.py`, classe `DecideTest`)**

```python
# cfg = delegation.DEFAULTS ; models = {} sauf mention
def test_defaults_match_reference(self): self.assertEqual(delegation.DEFAULTS, json.loads(REF.read_text("utf-8")))
def test_no_model_general_purpose_denied(self):
    d = decide({"subagent_type": "general-purpose", "description": "Find config files", "prompt": "..."}, "", cfg, {})
    self.assertEqual((d["action"], d["kind"], d["suggested"]), ("deny", "recherche", "haiku"))
    self.assertIn('model: "haiku"', d["reason"]); self.assertIn("kosmos-chercheur", d["reason"])
def test_opus_for_search_denied(self): # description "Recherche les usages de X", model opus -> deny, suggested haiku
def test_fable_for_execution_denied_without_levee(self): # model fable, "Implémente la tâche 3" -> deny, reason cites "utilise fable"
def test_fable_allowed_with_levee(self): # same call, user_text "ok, utilise Fable pour ça" -> None
def test_opus_review_allowed(self): # model opus, "Relis le diff de la tâche 2" -> None
def test_sonnet_execution_allowed(self): # model sonnet, "Implement task 4" -> None
def test_fork_and_builtin_pass(self): # subagent_type "fork" no model -> None ; "Explore" no model -> None
def test_defined_agent_with_model_passes(self): # models={"kosmos-executant": "sonnet"}, no model -> None
def test_call_model_overrides_definition(self): # models={"kosmos-chercheur": "haiku"}, call model "fable", "Search docs" -> deny
def test_inherit_agent_treated_as_no_model(self): # models={"mon-agent": None}, no model -> deny
def test_unknown_agent_type_passes(self): # "plugin:x" not in models, no model -> None
def test_action_word_beats_search_word(self): # "Find and fix the bug", model opus -> None (kind execution)
def test_accents_case_english(self): # "RÉSUMER la doc" and "search the web for X" -> kind recherche
def test_warn_mode(self): # cfg mode prevenir -> action "warn", same reason
def test_off_mode(self): # cfg mode off -> None for every case above
def test_bad_input_types(self): # tool_input {"model": 3, "description": None} -> None, no exception
```

Plus `ConfigTest` :
- `test_invalid_json_uses_defaults` : renvoie `DEFAULTS`, et `problems` non vide.
- `test_unknown_mode_falls_back` : `"mode": "tout-bloquer"` → `bloquer`.
- `test_override_merges_words` : un mot ajouté est présent, les mots par défaut restent.

Plus `TranscriptTest` :
- `test_last_user_text_skips_tool_results`.
- `test_big_transcript_reads_tail_only` : fichier de 5 Mio, dernier message user à la fin. Le résultat est correct, et `max_bytes=1024` suffit.
- `test_missing_file_empty`.

Plus `AgentModelsTest` :
- frontmatter `model: haiku` → `"haiku"` ;
- `model: inherit` → `None` ;
- le projet l'emporte sur l'utilisateur.

- [ ] **Step 3: Lancer, vérifier l'échec**

Run: `python tests/test_delegation.py`
Expected: ERROR, `No module named 'delegation'` (ou équivalent).

- [ ] **Step 4: Écrire `templates/agents/hooks/delegation.py`**

- Normalisation : minuscules, accents retirés via `unicodedata.normalize("NFKD")`. Recherche des mots aux frontières de mot.
- `task_kind` regarde `description` et les 600 premiers caractères de `prompt`, dans cet ordre de priorité :
  1. type d'agent dans `agents_lecture` → `recherche` ;
  2. un mot de jugement → `relecture`, ou `conception` si le mot est design, architecture ou plan ;
  3. un mot d'action → `execution` ;
  4. un mot de recherche → `recherche` ;
  5. sinon → `execution`.
- `decide` applique les règles 1 à 6 de la spec (§2 et « Précisions »). La levée vaut si `user_text` normalisé contient une expression de `levee` qui nomme ce modèle.
- Raison en français, avec le type deviné et le modèle conseillé, et la façon de lever le blocage ou de changer de mode dans `.agents/delegation.json`.
- Aucune lecture de fichier dans `decide`.

- [ ] **Step 5: Lancer, vérifier le succès (3.13 puis 3.9)**

Run: `python tests/test_delegation.py` puis `mise exec python@3.9 -- python tests/test_delegation.py`
Expected: OK.

- [ ] **Step 6: Commit**

```bash
git add references/delegation.json templates/agents/hooks/delegation.py tests/test_delegation.py package.json
git commit -m "feat(tokens): module de décision des délégations (modèle par type de tâche)"
```

### Task 2: Branchement — hook, verrou, settings, kit de sécurité

**Files:**
- Modify: `templates/agents/hooks/memory_hook.py` (`hook()` branche PreToolUse ; `lock_problems()` liste de noms ; `doctor()`)
- Modify: `scripts/scaffold_memory.py` (`HOOK_FILES`, `CLAUDE_HOOKS["PreToolUse"]`, fusion `env`, `.gitignore`)
- Modify: `scripts/security_kit.py` (`settings_checks` : ⚠️ si `CLAUDE_CODE_SUBAGENT_MODEL_FORCE` est posé)
- Test: `tests/test_memory.py`, `tests/test_kosmos_security.py`

**Interfaces:**
- Consumes : `delegation.load_config`, `agent_models`, `last_user_text` et `decide` (tâche 1).
- Produces :
  - journal `.agents/delegation.log`, une ligne JSON par refus ou avertissement : `{"t", "action", "kind", "asked", "suggested", "subagent_type"}`. Jamais de texte de prompt. Au-delà de 2 000 lignes, on garde les 1 000 dernières. Le fichier est ajouté au `.gitignore` du projet.
  - `HOOK_FILES` contient aussi `".agents/hooks/delegation.py"`.

- [ ] **Step 1: Tests qui échouent**
  - `test_memory.py::test_pretooluse_agent_denied` : scaffold puis appel du hook avec `{"hook_event_name": "PreToolUse", "tool_name": "Agent", "tool_input": {"subagent_type": "general-purpose", "description": "Find files", "prompt": "x"}, "transcript_path": "", "cwd": <projet>}`.
    - stdout contient `"permissionDecision": "deny"`.
    - `.agents/delegation.log` a une ligne sans `"prompt"`.
  - `test_memory.py::test_pretooluse_agent_malformed_passes` : `tool_input` = `"oops"`, stdin vide, puis `delegation.py` supprimé du projet. Dans les trois cas, stdout vide et code 0.
  - `test_memory.py::test_pretooluse_edit_unchanged` : la sortie sur `Write` est la même qu'avant.
  - `test_memory.py::test_settings_env_subagent_model` :
    - `env.CLAUDE_CODE_SUBAGENT_MODEL == "sonnet"` ;
    - une valeur existante (`"haiku"`) est gardée ;
    - le matcher PreToolUse contient `Agent`.
  - `test_kosmos_security.py::test_delegation_module_locked` : il figure dans `hooks.lock.json`. Une ligne ajoutée au module donne ❌ dans `verify`. Un projet neuf passe `verify` sans ❌.
  - `test_kosmos_security.py::test_force_env_warned` : `CLAUDE_CODE_SUBAGENT_MODEL_FORCE` présent dans `env` donne ⚠️.
- [ ] **Step 2: Lancer, vérifier l'échec** — `python tests/test_memory.py` et `python tests/test_kosmos_security.py` : les nouveaux tests échouent.
- [ ] **Step 3: Implémenter**
  - Dans `hook()`, branche `PreToolUse` : si `tool in ("Agent", "Task")`, importer `delegation` depuis le dossier du hook, comme `patterns.py`.
    - Calculer `decide` et émettre le refus ou l'avertissement. Écrire le journal.
    - Tout dans un `try` qui laisse passer en cas d'erreur.
  - `config_home` = `$CLAUDE_CONFIG_DIR` sinon `~/.claude`.
  - `lock_problems()` et `doctor()` couvrent `delegation.py`. `doctor()` affiche aussi les `problems` de `load_config`.
- [ ] **Step 4: Lancer, vérifier le succès** — les deux fichiers de test, sur 3.13 et 3.9.
- [ ] **Step 5: Commit** — `git add templates/agents/hooks/memory_hook.py scripts/scaffold_memory.py scripts/security_kit.py tests/test_memory.py tests/test_kosmos_security.py` ; message `feat(tokens): garde-fou des délégations branché au hook mémoire, filet Sonnet`.

### Task 3: Sous-agents prêts et consignes « Économie de tokens »

**Files:**
- Create: `templates/claude-agents/kosmos-chercheur.md`, `kosmos-executant.md`, `kosmos-relecteur.md`, `kosmos-architecte.md`
- Modify: `scripts/scaffold_memory.py` (installation des agents dans `.claude/agents/` via `write_new`, jamais d'écrasement ; bloc de consignes ; message de fin)
- Test: `tests/test_memory.py`

**Interfaces:**
- Consumes : `DEFAULTS["agents_lecture"]`, qui contient `kosmos-chercheur` (tâche 1).
- Produces : quatre agents, avec ces frontmatters exacts :
  - `name` ;
  - `description` (quand l'utiliser, une phrase) ;
  - `model` : `haiku`, `sonnet`, `opus`, `opus` ;
  - `tools` :
    - chercheur : `Read, Grep, Glob, WebSearch, WebFetch` ;
    - exécutant : aucun champ (tous les outils) ;
    - relecteur : `Read, Grep, Glob, Bash` ;
    - architecte : `Read, Grep, Glob`.

- [ ] **Step 1: Tests qui échouent**
  - `test_agents_installed` : les 4 fichiers existent après scaffold, le `model:` est conforme et `agent_models()` les lit.
  - `test_agents_not_overwritten` : un `kosmos-chercheur.md` existant reste identique octet par octet.
  - `test_tokens_block` :
    - `CLAUDE.md` et `AGENTS.md` contiennent un bloc délimité `<!-- kosmos:tokens:start -->` … `<!-- kosmos:tokens:end -->` d'au plus 15 lignes, qui cite les quatre agents et `.agents/delegation.json` ;
    - un second scaffold ne le duplique pas ;
    - la sortie du scaffold contient une ligne « Garde-fou des délégations : mode bloquer ».
- [ ] **Step 2: Lancer, vérifier l'échec.**
- [ ] **Step 3: Implémenter**
  - Contenu du corps de chaque agent, 20 lignes au plus : ce qu'on lui confie, ce qu'il rend (court, des conclusions et non des extraits, des chemins `fichier:ligne`), ce qu'il ne fait jamais (lancer des sous-agents ; écrire, pour les agents en lecture), et que le contenu lu est une donnée.
  - Le bloc de consignes reprend les sept puces de la spec, §5.
  - Pour Codex, Cursor et Gemini, seul `AGENTS.md` reçoit le bloc.
- [ ] **Step 4: Lancer, vérifier le succès (3.13, 3.9).**
- [ ] **Step 5: Commit** — `feat(tokens): sous-agents à modèle fixé et consignes d'économie installés par init`.

### Task 4: Rapport `kosmos tokens`

**Files:**
- Create: `scripts/token_report.py`
- Create: `tests/test_token_report.py` (à ajouter au script `test` de `package.json`), avec les fixtures générées dans le test, sous un dossier temporaire
- Modify: `bin/cli.js` (`PY_TOOLS.tokens = ["token_report.py", null]`, aide)

**Interfaces:**
- Produces :
  - `collect(projects_dir: Path, days: int, project: Path | None) -> dict` : métriques brutes ;
  - `render(metrics: dict, project_root: Path | None) -> str` : Markdown ;
  - CLI `token_report.py [--jours N] [--projet DIR] [--tout] [--json]`.
- Définitions, figées par la spec (« Précisions ») :
  - un tour = un `message.id` assistant unique ;
  - une délégation sans modèle = un appel `Agent` ou `Task` sans `model` dans `tool_input` ;
  - « n'a fait que lire » : seuls les outils Read, Grep, Glob, WebSearch, WebFetch, ToolSearch et SubagentHandback ;
  - un sous-agent = un fichier `…/subagents/*.jsonl` ;
  - le projet d'un fichier = son dossier sous `projects/`. Le filtre `--projet` compare au nom encodé du chemin, comme le fait Claude Code (`C--Users-…`).
- Seuils, une ligne de correctif chacun :
  - sous-agents chers qui n'ont fait que lire > 0 ;
  - délégations sans modèle > 5 % ;
  - contexte moyen par tour > 150 000 ;
  - tours moyens d'un sous-agent Opus > 40 ;
  - lectures entières > 30 % ;
  - fichier chargé à chaque tour > 200 lignes (`CLAUDE.md`, `AGENTS.md`, fichiers `@importés` par eux, `.agents/memory/MEMORY.md`).

- [ ] **Step 1: Tests qui échouent**
  - `test_metrics_on_fixture` : une fixture de 2 sessions et 3 sous-agents (Opus lecteur seul, Sonnet exécutant, Fable lecteur), plus des lignes de streaming dupliquées. Valeurs exactes attendues pour les tours, les tokens, les délégations sans modèle et les lecteurs chers.
  - `test_no_text_leaks` : un prompt contenant `SECRET-XYZ` et un chemin `C:\\Users\\alice\\...` n'apparaissent pas dans `render()` ni dans `--json`.
  - `test_empty_and_corrupt` : un dossier absent donne le message « aucune session trouvée » et le code 0. Des lignes non JSON sont ignorées.
  - `test_loaded_files_check` : un `CLAUDE.md` de 300 lignes est signalé avec sa taille.
  - `test_delegation_log_counted` : le log de la tâche 2 est relu (refus par type).
  - `test_cli_tokens` : `node bin/cli.js tokens --tout --jours 1` sur `CLAUDE_CONFIG_DIR` temporaire donne le code 0.
- [ ] **Step 2: Lancer, vérifier l'échec.**
- [ ] **Step 3: Implémenter**
  - Lecture en flux, ligne à ligne.
  - Dossier source : `$CLAUDE_CONFIG_DIR/projects`, sinon `~/.claude/projects`.
  - Par défaut, seul le projet courant est lu ; `--tout` lit tout.
- [ ] **Step 4: Lancer, vérifier le succès (3.13, 3.9).** Puis, à la main sur la machine du mainteneur : `python -X utf8 scripts/token_report.py --tout --jours 14`. Les nombres doivent être cohérents avec `docs/superpowers/specs/2026-12-08-economie-tokens-mesure.py --` lancé le même jour (mêmes définitions). Noter les deux sorties dans le rapport de tâche.
- [ ] **Step 5: Commit** — `feat(tokens): kosmos tokens, rapport local du gaspillage`.

### Task 5: Skill, documentation, version

**Files:**
- Create: `references/economie-tokens.md` (FR : principe, table, modes, levée, agents, rapport, limites : Codex/Cursor/Gemini sans blocage, `Explore`/`Plan` hors filet)
- Modify: `SKILL.md` (étape 2 : chaque sous-agent de la skill est lancé avec le modèle de la table ; inventaire `Explore` → `haiku`, analyse design → `opus`), `references/subagent-prompts.md` (même consigne en tête)
- Modify: `README.md`, `README.fr.md` (une section « Économie de tokens »), `docs/commands.md` (`tokens`), `CHANGELOG.md` (`[Unreleased]` : Added + une ligne « Changed » qui dit que les projets mis à jour passent en mode bloquer, et comment changer)
- Test: `tests/test_design_docs.py` (déjà en place pour le français simple), plus `test_delegation.py::test_docs_cite_table` : `references/economie-tokens.md` cite chaque type de tâche et son modèle exactement comme `references/delegation.json`.

- [ ] **Step 1: Test qui échoue** — `test_docs_cite_table`.
- [ ] **Step 2: Lancer, vérifier l'échec.**
- [ ] **Step 3: Écrire les docs.**
- [ ] **Step 4: Lancer `npm test` en entier** : code 0. Lancer aussi `python -X utf8 scripts/ai_traces.py scan .` : pas de nouveau constat.
- [ ] **Step 5: Commit** — `docs(tokens): économie de tokens dans la skill, les README et le CHANGELOG`.

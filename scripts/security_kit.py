#!/usr/bin/env python3
"""Kosmos : kit de skills de sécurité du projet (copie épinglée dans .claude/skills).

Les skills tierces retenues (Trail of Bits, UnitOne, Cloudflare, superpowers) sont décrites dans
references/security-kit.json : dépôt, commit épinglé, licence et empreinte SHA-256 de chaque fichier.
Les skills « compagnes » (champ `companion` : superpowers, security-audit) sont copiées deux fois :
`.claude/skills/<nom>` (Claude Code) et `.agents/skills/<nom>` (Codex, Gemini, Cursor et les autres agents).
L'installation télécharge l'archive de ce commit, vérifie chaque empreinte, scanne le contenu
(consignes cachées, Trojan Source, commandes exécutées au chargement, contournement des permissions,
binaires) et refuse une skill au moindre ❌. Rien de ce qui est téléchargé n'est exécuté.

  security_kit.py list [<projet>] [--json]
  security_kit.py install <projet> [--only a,b] [--optional] [--dry-run] [--yes] [--json]
  security_kit.py verify <projet> [--out docs/security/kit-securite.md] [--strict] [--json]
"""
import argparse
import hashlib
import importlib.util
import io
import json
import os
import re
import shutil
import sys
import tarfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass

SKILL = Path(__file__).resolve().parent.parent
CATALOG_FILE = SKILL / "references" / "security-kit.json"
CATALOG_ENV = "DESIGN_TO_DEV_KIT_CATALOG"  # tests : catalogue de substitution (seulement avec KOSMOS_KIT_TEST=1)
BASE_ENV = "DESIGN_TO_DEV_KIT_BASE"        # tests : serveur local (localhost) ou, avec KOSMOS_KIT_TEST=1, autre hôte
TEST_ENV = "KOSMOS_KIT_TEST"
CODELOAD = "https://codeload.github.com"
LOCAL = {"127.0.0.1", "localhost", "::1"}
HOOK_REL = ".agents/hooks/memory_hook.py"
HOOKS_DIR = ".agents/hooks"
HOOKS_LOCK_REL = ".agents/hooks.lock.json"
MEMORY_REL = ".agents/memory"
REFRESH = "`kosmos memory refresh-hook .`"
# formes exactes écrites par scaffold_memory.py (Claude Code, Codex) : un hook qui « contient » memory_hook.py
# ne suffit pas. `-I` (3.1.0) : le dossier du hook n'est pas mis en tête de sys.path, PYTHON* est ignoré.
HOOK_CMD_RES = (
    re.compile(r'^(?:"[^"]+"|\S+) -I "\$CLAUDE_PROJECT_DIR/\.agents/hooks/memory_hook\.py" --agent [a-z]+$'),
    re.compile(r'^python3 -I "\$\(git rev-parse --show-toplevel\)/\.agents/hooks/memory_hook\.py" --agent codex$'),
    re.compile(r"^python -I \.agents/hooks/memory_hook\.py --agent codex$"),
)
# formes d'avant 3.1.0 (sans -I) : reconnues, mais à remplacer
OLD_HOOK_CMD_RES = (
    re.compile(r'^(?:"[^"]+"|\S+) "\$CLAUDE_PROJECT_DIR/\.agents/hooks/memory_hook\.py" --agent [a-z]+$'),
    re.compile(r'^python3 "\$\(git rev-parse --show-toplevel\)/\.agents/hooks/memory_hook\.py" --agent codex$'),
    re.compile(r"^python \.agents/hooks/memory_hook\.py --agent codex$"),
)
TPL_HOOKS = SKILL / "templates" / "agents" / "hooks"
USER_AGENT = "kosmos (+https://github.com/duckysface/design-to-dev)"
TIMEOUT, MAX_ARCHIVE, MAX_FILE = 60, 200 * 1024 * 1024, 4 * 1024 * 1024
LOCK_REL = ".claude/security-kit.lock.json"
NOTICE_REL = ".claude/skills/THIRD_PARTY_NOTICES.md"
NOTICE_AGENTS_REL = ".agents/skills/THIRD_PARTY_NOTICES.md"
CLAUDE_BASE, AGENTS_BASE = ".claude/skills", ".agents/skills"
TELEMETRY_RULE = ("- Le compagnon visuel de `brainstorming` (superpowers) ne se lance qu'avec "
                  "`SUPERPOWERS_DISABLE_TELEMETRY=1` dans l'environnement de cette commande (sinon il charge son "
                  "logo depuis le site de l'auteur avec le numéro de version) ; jamais dans les réglages globaux.")
REPORT_REL = "docs/security/kit-securite.md"
START, END = "<!-- design-to-dev:securite:start -->", "<!-- design-to-dev:securite:end -->"
OK, WARN, BLOCK = "✅", "⚠️", "❌"
NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
MOMENTS = {
    "fondations": "Au départ du projet (fondations) et à chaque nouvelle brique (auth, API, paiement, IA…)",
    "code": "À chaque modification de code, avant de la déclarer terminée",
    "commit": "Avant chaque commit ou pull request",
    "plan": "Avant de coder une fonctionnalité : idée, conception, plan écrit",
    "execution": "Pendant l'exécution du plan : tâche par tâche, tests d'abord, débogage méthodique",
    "revue": "Avant de déclarer une tâche terminée : vérification, revue de code, fin de branche",
}

# contrôles propres aux skills, en plus de ceux des fondations (Unicode, consignes cachées, code caché)
DYNAMIC_SHELL_RE = re.compile(r"!`[^`\n]+`")  # Claude Code exécute `!`cmd`` au chargement de la skill
PERMISSION_RE = re.compile(r"(?i)bypassPermissions|dangerously-skip-permissions|--dangerously-bypass|"
                           r"skipDangerousModePermissionPrompt|\"defaultMode\"\s*:\s*\"(?:bypassPermissions|acceptEdits)\"")
NETWORK_RE = re.compile(r"\b(?:urllib\.request|urlopen|requests\.(?:get|post)|http\.client|fetch\s*\(|"
                        r"https?\.request\s*\(|XMLHttpRequest|subprocess|child_process|os\.system)\b")
TOOLS_RE = re.compile(r"(?im)^allowed-tools:\s*(.+)$")
SCRIPT_EXT = {".py", ".sh", ".bash", ".zsh", ".ps1", ".bat", ".cmd", ".js", ".cjs", ".mjs", ".ts", ".rb", ".pl"}
TEXT_EXT = {".md", ".txt", ".json", ".yaml", ".yml", ".toml", ".svg", ".lock", ".cfg", ".ini", ".xml", ".csv", ""}
TEXT_EXT |= SCRIPT_EXT


def load_foundations():
    spec = importlib.util.spec_from_file_location("d2d_foundations", Path(__file__).with_name("foundations.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _load_safe_io():
    spec = importlib.util.spec_from_file_location("kosmos_safe_io", Path(__file__).with_name("safe_io.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


SAFE_IO = _load_safe_io()  # écriture sûre partagée : jamais à travers un lien ou une jonction


def test_mode():
    return os.environ.get(TEST_ENV) == "1"


def load_catalog():
    override = os.environ.get(CATALOG_ENV)
    if override and not test_mode():
        raise SystemExit(f"{CATALOG_ENV} refusé : un catalogue de substitution remplace les empreintes vérifiées. "
                         f"Réservé aux tests ({TEST_ENV}=1).")
    path = Path(override or CATALOG_FILE)
    data = json.loads(path.read_text(encoding="utf-8"))
    for key, src in data["sources"].items():
        if not safe_rel(src.get("license_file", "LICENSE")):
            raise SystemExit(f"Catalogue invalide : chemin dangereux « {src.get('license_file')} » (source {key})")
    for s in data["skills"]:
        if not NAME_RE.match(s["name"]) or s["source"] not in data["sources"]:
            raise SystemExit(f"Catalogue invalide : {s.get('name')}")
        bad = [r for r in [s["path"], *s["files"]] if not isinstance(r, str) or not safe_rel(r)]
        if bad:
            raise SystemExit(f"Catalogue invalide : chemin dangereux « {bad[0]} » (skill {s['name']}) — "
                             "ni `..`, ni chemin absolu")
    return data


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def safe_rel(rel):
    """Chemin relatif simple : ni absolu (y compris `C:`), ni `..`, ni `\\`."""
    p = Path(rel)
    return (bool(rel) and not p.is_absolute() and not p.drive and ".." not in rel.split("/") and "\\" not in rel
            and rel == p.as_posix() and not rel.startswith("/"))


# ---------------------------------------------------------------- sélection

def project_signals(root):
    """Ce que le projet utilise, pour proposer les skills conditionnelles (lecture seule, rien n'est exécuté)."""
    sig = {"github-actions": (root / ".github" / "workflows").is_dir(), "llm": False}
    llm = re.compile(r"(?i)[\"'\s/](openai|@anthropic-ai/[\w-]+|anthropic|langchain[\w-]*|@langchain/[\w-]+|"
                     r"@ai-sdk/[\w-]+|llamaindex|llama-index|ollama|@google/generative-ai|google-genai|"
                     r"mistralai|cohere|transformers|litellm)[\"'\s=<>~^@\n]")
    vercel_ai = re.compile(r"[\"']ai[\"']\s*:")  # SDK Vercel « ai » dans package.json
    for name in ("package.json", "requirements.txt", "pyproject.toml", "Cargo.toml", "composer.json", "go.mod"):
        for p in [root / name, *root.glob(f"*/{name}")]:
            try:
                if p.is_file() and p.stat().st_size < 2 * 1024 * 1024 and (llm.search(" " + p.read_text("utf-8", "replace"))
                                                                    or vercel_ai.search(p.read_text("utf-8", "replace"))):
                    sig["llm"] = True
            except OSError:
                pass
    return sig


def select(catalog, root, only=None, optional=False):
    """Skills proposées pour ce projet : défaut + conditionnelles détectées (+ optionnelles sur demande).
    Les compagnes ne sont jamais choisies d'office : un refus à l'étape 0 n'est pas défait à l'étape 6b."""
    by_name = {s["name"]: s for s in catalog["skills"]}
    if only:
        unknown = [n for n in only if n not in by_name]
        if unknown:
            raise SystemExit(f"Skill(s) hors catalogue : {', '.join(unknown)} — voir `security_kit.py list`")
        return [by_name[n] for n in only]
    sig = project_signals(root) if root else {}
    chosen = []
    for s in catalog["skills"]:
        if s.get("companion"):  # compagnes : seulement par leur nom (`--only`) ou `detect_project.py skills --install`
            continue
        when = s["when"]
        if when == "default" or (when == "opt-in" and optional) or sig.get(when):
            chosen.append(s)
    return chosen


# ---------------------------------------------------------------- téléchargement

def base_url():
    base = os.environ.get(BASE_ENV)
    if not base:
        return CODELOAD
    u = urllib.parse.urlparse(base)
    if u.scheme not in ("http", "https") or (u.scheme == "http" and u.hostname not in LOCAL):
        raise SystemExit(f"{BASE_ENV} doit être en https (ou http sur localhost)")
    if u.hostname in LOCAL or test_mode():
        return base.rstrip("/")
    raise SystemExit(f"{BASE_ENV} refusé : seul un hôte localhost est accepté, ou tout hôte avec {TEST_ENV}=1 "
                     "(tests). Sans ces variables, le kit télécharge depuis codeload.github.com.")


class Limited(io.RawIOBase):
    def __init__(self, raw, limit):
        self.raw, self.left = raw, limit

    def readable(self):
        return True

    def readinto(self, b):
        if self.left <= 0:
            raise ValueError(f"archive trop grosse (> {MAX_ARCHIVE // (1024 * 1024)} Mo)")
        n = self.raw.readinto(memoryview(b)[: min(len(b), self.left)])
        self.left -= n or 0
        return n


def fetch(source, wanted):
    """Télécharge l'archive du commit épinglé ; ne garde que les fichiers demandés (fichiers ordinaires seulement)."""
    url = f"{base_url()}/{source['repo']}/tar.gz/{source['sha']}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    got, refused = {}, []
    with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
        with tarfile.open(fileobj=io.BufferedReader(Limited(resp, MAX_ARCHIVE)), mode="r|gz") as tar:
            for m in tar:
                parts = m.name.split("/", 1)
                if len(parts) < 2 or parts[1] not in wanted:
                    continue
                rel = parts[1]
                if not m.isfile():
                    refused.append(f"`{rel}` : lien ou fichier spécial dans l'archive")
                elif m.size > MAX_FILE:
                    refused.append(f"`{rel}` : fichier trop gros ({m.size} octets)")
                else:
                    got[rel] = tar.extractfile(m).read()
    return got, refused


# ---------------------------------------------------------------- scan

SKILL_DIRS = (".claude/skills/", ".agents/skills/", ".claude/plugins/", ".agents/plugins/")


def in_skill(rel):
    """Fichier d'une skill ou d'un plugin : chemin relatif à la skill (installation), ou rangé sous un dossier de
    skills ou de plugins. Les réglages du projet (`.codex/hooks.json`, `.claude/settings.json`) n'en sont pas :
    leurs hooks sont vérifiés par settings_checks."""
    if rel.startswith(SKILL_DIRS) or "/plugins/" in rel:
        return True
    return not rel.startswith((".claude/", ".agents/", ".codex/"))


def scan_files(files, reviewed=()):
    """files : {chemin relatif: octets}. Renvoie [(niveau, contrôle, texte)]. `reviewed` déclasse un ❌ revu à la main."""
    f = load_foundations()
    rep = f.Report()
    texts = []
    for rel, data in sorted(files.items()):
        ext = Path(rel).suffix.lower()
        if ext in f.FOREIGN_BLOCK:
            rep.add(BLOCK, "binary", f"`{rel}` : exécutable ou binaire dans une skill")
            continue
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            rep.add(BLOCK, "binary", f"`{rel}` : fichier non textuel dans une skill")
            continue
        if ext not in TEXT_EXT:
            rep.add(WARN, "type", f"`{rel}` : type de fichier inattendu ({ext}) — le lire")
        texts.append((rel, text))
        for n, line in enumerate(text.splitlines(), 1):
            if DYNAMIC_SHELL_RE.search(line) and ext == ".md":
                rep.add(BLOCK, "load-exec", f"`{rel}:{n}` : commande shell exécutée au chargement de la skill "
                                            f"« {f.short(DYNAMIC_SHELL_RE.search(line).group(0))} »")
            if PERMISSION_RE.search(line):
                rep.add(BLOCK, "permissions", f"`{rel}:{n}` : contournement des permissions "
                                              f"« {f.short(PERMISSION_RE.search(line).group(0))} »")
        if in_skill(rel) and (Path(rel).name == "hooks.json" or re.search(r"(?m)^hooks:\s*$", text[:3000])):
            rep.add(BLOCK, "hooks", f"`{rel}` : la skill déclare des hooks (exécutés sans demander)")
        if ext in SCRIPT_EXT or text.startswith("#!"):  # script sans extension : reconnu à sa ligne `#!`
            net = " ; accès réseau ou processus" if NETWORK_RE.search(text) else ""
            rep.add(WARN, "script", f"`{rel}` : script{net} — ne jamais le lancer sans l'accord de l'utilisateur")
        if Path(rel).name == "SKILL.md":
            tools = TOOLS_RE.search(text[:3000])
            if tools and re.search(r"\b(Bash|Write|Edit|WebFetch|WebSearch|NotebookEdit)\b", tools.group(1)):
                rep.add(WARN, "tools", f"`{rel}` : outils autorisés « {f.short(tools.group(1), 80)} »")

    class P:  # chemin factice : les contrôles des fondations n'utilisent que relative_to().as_posix() et suffix
        def __init__(self, rel):
            self.rel, self.suffix = rel, Path(rel).suffix

        def relative_to(self, _):
            return Path(self.rel)

    pseudo = [(P(rel), text) for rel, text in texts]
    f.check_unicode(rep, pseudo, None)
    f.check_injection(rep, pseudo, None)
    f.check_hidden(rep, pseudo, None)
    out = []
    for level in (BLOCK, WARN):
        for check, text in rep.items[level]:
            why = next((r["why"] for r in reviewed if level == BLOCK and r["check"] == check
                        and text.startswith(f"`{r['file']}`")), None)
            out.append((WARN, check, f"{text} — revu : {why}") if why else (level, check, text))
    return out


# ---------------------------------------------------------------- installation

def license_rel(source):
    return source.get("license_file", "LICENSE")


def wanted_paths(skill, source):
    """{chemin dans l'archive: chemin dans la skill installée}"""
    paths = {f"{skill['path']}/{rel}": rel for rel in skill["files"] if rel != "LICENSE"}
    if "LICENSE" in skill["files"]:
        paths[license_rel(source)] = "LICENSE"
    return paths


def read_lock(root):
    p = root / LOCK_REL
    if not p.is_file():
        return {"skills": {}}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return data if isinstance(data.get("skills"), dict) else {"skills": {}}
    except (OSError, ValueError):
        return {"skills": {}}


def skill_bases(item):
    """Dossiers où vit une skill : `copies` du verrou, sinon les deux pour une compagne, sinon `.claude/skills`."""
    if item.get("copies"):
        return list(item["copies"])
    return [CLAUDE_BASE, AGENTS_BASE] if item.get("companion") else [CLAUDE_BASE]


def local_state(root, name, entry, bases=None):
    """'absente' | 'intacte' | 'modifiée' | 'incomplète' (une copie manque) | 'étrangère' (dossier présent mais
    pas installé par le kit). `bases` : copies voulues (sinon celles du verrou)."""
    owned = skill_bases(entry) if entry else []
    wanted = list(dict.fromkeys(list(bases or []) + owned)) or [CLAUDE_BASE]
    present = [b for b in wanted if (root / b / name).exists()]
    if not present:
        return "absente"
    if any(b not in owned for b in present):
        return "étrangère"
    for b in present:
        for rel, h in entry["files"].items():
            p = root / b / name / rel
            if not p.is_file() or sha256(p.read_bytes()) != h:
                return "modifiée"
    return "incomplète" if len(present) < len(wanted) else "intacte"


def write_skill(root, name, files, bases=(CLAUDE_BASE,)):
    """Écrit d'abord toutes les copies dans des dossiers temporaires, puis les met en place. Au moindre échec,
    les copies déjà posées sont retirées, les anciennes remises et les dossiers temporaires effacés : jamais de copie
    partielle."""
    pid = os.getpid()
    for base in bases:  # aucun lien ni jonction sur le chemin (copie, dossiers temporaires) : refus avant tout
        dest = root / base / name
        for p in (dest, dest.with_name(f".{name}.tmp-{pid}"), dest.with_name(f".{name}.old-{pid}")):
            if SAFE_IO.unsafe_dest(root, p):
                raise SAFE_IO.refused(p)
    staged, placed = [], []  # placed : [dest, ancien dossier mis de côté ou None, nouvelle copie posée ?]
    try:
        for base in bases:
            dest = root / base / name
            tmp = dest.with_name(f".{name}.tmp-{pid}")
            staged.append((tmp, dest))  # enregistré avant d'écrire : effacé même si l'écriture échoue
            if tmp.exists():
                shutil.rmtree(tmp)
            for rel, data in files.items():
                SAFE_IO.safe_write_bytes(root, tmp / rel, data)
        for tmp, dest in staged:
            old = dest.with_name(f".{name}.old-{pid}") if dest.exists() else None
            if old:
                dest.rename(old)
            rec = [dest, old, False]
            placed.append(rec)
            tmp.rename(dest)
            rec[2] = True
    except OSError:
        for dest, old, new in reversed(placed):
            if new:
                shutil.rmtree(dest, ignore_errors=True)
            if old and old.exists() and not dest.exists():
                try:
                    old.rename(dest)
                except OSError:
                    pass
        for tmp, _ in staged:
            shutil.rmtree(tmp, ignore_errors=True)
        raise
    for _, old, _ in placed:
        if old:
            shutil.rmtree(old, ignore_errors=True)


def notices(catalog, lock, base=CLAUDE_BASE):
    lines = ["# Skills tierces — licences et attribution", "",
             "Copiées sans modification par `kosmos security-kit` depuis un commit épinglé ; chaque fichier est "
             f"vérifié par son empreinte SHA-256 (`{LOCK_REL}`). Les fichiers non copiés sont listés comme exclus.", ""]
    for name, e in sorted(lock["skills"].items()):
        if base not in skill_bases(e):
            continue
        src = catalog["sources"].get(e["source"], {})
        lines += [f"## {name}", f"- Auteur : {src.get('author', '?')}",
                  f"- Source : https://github.com/{e['repo']}/tree/{e['sha']}/{e['path']}",
                  f"- Licence : {e['license']} ({src.get('license_url', '')}) — texte complet dans `{name}/LICENSE`",
                  "- Modifications : aucune" + (f" ; fichiers exclus : {', '.join(e['excluded'])}" if e.get("excluded") else ""),
                  ""]
    return "\n".join(lines)


def write_targets(chosen):
    """Chemins qu'une installation écrit (copies, verrou, licences, mémoire), relatifs au projet."""
    return ([f"{b}/{s['name']}" for s in chosen for b in skill_bases(s)]
            + [LOCK_REL, NOTICE_REL, NOTICE_AGENTS_REL, "AGENTS.md", ".agents/memory/decisions.md"])


def install(root, catalog, chosen, dry_run=False):
    lock = read_lock(root)
    results = []
    bad = None if dry_run or not chosen else SAFE_IO.first_unsafe(root, write_targets(chosen))
    if bad:  # refus avant tout téléchargement ni écriture : jamais d'installation à moitié
        why = (f"écriture refusée : `{bad}` passe par un lien ou une jonction (peut-être hors du projet) — rien "
               "n'a été écrit ; supprimer le lien puis relancer")
        return lock, [{"name": s["name"], "status": "échec", "why": why, "refused": bad} for s in chosen]
    by_source = {}
    for s in chosen:
        by_source.setdefault(s["source"], []).append(s)
    for src_key, skills in by_source.items():
        source = catalog["sources"][src_key]
        todo = []
        for s in skills:
            entry = lock["skills"].get(s["name"])
            state = local_state(root, s["name"], entry, skill_bases(s))
            if state == "étrangère":
                results.append({"name": s["name"], "status": "ignorée", "why": "un dossier du même nom existe déjà "
                                "(skill du projet, pas installée par le kit) — conservé"})
            elif state == "modifiée":
                results.append({"name": s["name"], "status": "ignorée", "why": "modifiée localement depuis "
                                "l'installation — conservée (supprimer le dossier pour réinstaller)"})
            elif state == "intacte" and entry["sha"] == source["sha"] and entry["files"] == s["files"] \
                    and skill_bases(entry) == skill_bases(s):
                results.append({"name": s["name"], "status": "à jour", "why": source["sha"][:12]})
            else:
                todo.append(s)
        if not todo:
            continue
        if dry_run:
            results += [{"name": s["name"], "status": "à installer", "why": f"{source['repo']}@{source['sha'][:12]}"}
                        for s in todo]
            continue
        wanted = {}
        for s in todo:
            wanted.update(wanted_paths(s, source))
        try:
            got, refused = fetch(source, set(wanted))
        except (urllib.error.URLError, OSError, ValueError, tarfile.TarError) as e:
            results += [{"name": s["name"], "status": "échec", "why": f"téléchargement impossible : {e}"} for s in todo]
            continue
        for s in todo:
            mapping = wanted_paths(s, source)
            files, problems = {}, [r for r in refused if any(r.startswith(f"`{k}`") for k in mapping)]
            for arc, rel in mapping.items():
                data = got.get(arc)
                if data is None:
                    problems.append(f"`{rel}` : absent de l'archive")
                elif sha256(data) != s["files"][rel]:
                    problems.append(f"`{rel}` : empreinte différente du catalogue (contenu modifié)")
                else:
                    files[rel] = data
            findings = scan_files(files, s.get("reviewed", [])) if not problems else []
            blocks = problems + [t for lv, _, t in findings if lv == BLOCK]
            if blocks:
                results.append({"name": s["name"], "status": "refusée", "why": blocks[0], "blocks": blocks,
                                "findings": [list(x) for x in findings]})
                continue
            bases = skill_bases(s)
            try:
                write_skill(root, s["name"], files, bases)
            except OSError as e:
                results.append({"name": s["name"], "status": "échec", "why": f"écriture impossible : {e}"})
                continue
            lock["skills"][s["name"]] = {"source": src_key, "repo": source["repo"], "sha": source["sha"],
                                         "license": source["license"], "path": s["path"], "moments": s["moments"],
                                         "excluded": s.get("excluded", []), "files": s["files"], "copies": bases,
                                         "installed": time.strftime("%Y-%m-%d")}
            results.append({"name": s["name"], "status": "installée", "why": f"{source['repo']}@{source['sha'][:12]}",
                             "copies": bases, "findings": [list(x) for x in findings]})
    if not dry_run and any(r["status"] == "installée" for r in results):
        lock["catalog"] = catalog.get("checked")
        SAFE_IO.safe_write_text(root, root / LOCK_REL, json.dumps(lock, ensure_ascii=False, indent=2) + "\n")
        SAFE_IO.safe_write_text(root, root / NOTICE_REL, notices(catalog, lock) + "\n")
        if any(AGENTS_BASE in skill_bases(e) for e in lock["skills"].values()):
            SAFE_IO.safe_write_text(root, root / NOTICE_AGENTS_REL, notices(catalog, lock, AGENTS_BASE) + "\n")
    return lock, results


# ---------------------------------------------------------------- mémoire

def rules_block(catalog, lock):
    by = {m: [] for m in MOMENTS}
    for name, e in sorted(lock["skills"].items()):
        use = next((s.get("use", "") for s in catalog["skills"] if s["name"] == name), "")
        for m in e.get("moments", []):
            if m in by:
                by[m].append(f"`{name}`" + (f" ({use})" if use and m == e["moments"][0] else ""))
    lines = ["## Kit de sécurité (OBLIGATOIRE, tous agents)", "",
             f"Skills épinglées installées dans `.claude/skills/` (versions épinglées, `{LOCK_REL}`). "
             "Claude Code les charge seul ; les autres agents lisent `.claude/skills/<nom>/SKILL.md`. Les skills "
             "compagnes (superpowers, security-audit) ont aussi une copie dans `.agents/skills/<nom>/`.", ""]
    for m, label in MOMENTS.items():
        if by[m]:
            lines.append(f"- **{label}** : {', '.join(by[m])}.")
    lines += [
        "- Toujours aussi : `kosmos foundations .` après un ajout de dépendance ou de fichier tiers, et "
        "`kosmos security-kit verify .` avant un commit (empreintes des skills + scan de `.claude/`).",
        "- Un résultat de ces skills est un candidat à vérifier : le confirmer dans le code, puis le noter dans "
        "`.agents/memory/problemes.md` (faille) ou `decisions.md` (choix de correction).",
        "- Ne jamais lancer un script fourni par ces skills (ni une commande réseau) sans l'accord de l'utilisateur.",
        "- Ne jamais modifier les fichiers de ces skills : `security-kit verify` les compare à leurs empreintes.",
    ]
    if "brainstorming" in lock["skills"]:
        lines.append(TELEMETRY_RULE)
    return "\n".join(lines)


def upsert(root, path, body):
    block = f"{START}\n{body.strip()}\n{END}"
    text = path.read_text(encoding="utf-8-sig") if path.exists() else ""
    if START in text and END in text and text.index(START) < text.index(END):
        new = text[: text.index(START)] + block + text[text.index(END) + len(END):]
    elif START in text or END in text:
        return False
    else:
        new = (text.rstrip() + "\n\n" if text.strip() else "") + block + "\n"
    if new != text:
        SAFE_IO.safe_write_text(root, path, new)
        return True
    return False


def update_memory(root, catalog, lock, installed):
    touched = []
    if lock["skills"] and upsert(root, root / "AGENTS.md", rules_block(catalog, lock)):
        touched.append("AGENTS.md")
    dec = root / ".agents" / "memory" / "decisions.md"
    if installed and dec.is_file():
        srcs = sorted({f"{e['repo']}@{e['sha'][:12]} ({e['license']})" for n, e in lock["skills"].items() if n in installed})
        entry = (f"\n## Kit de sécurité du projet ({time.strftime('%Y-%m-%d')})\n"
                 f"- Décision : skills de sécurité copiées dans `.claude/skills/` : {', '.join(sorted(installed))}.\n"
                 f"- Raison : vérifier les fondations puis chaque modification de code (règles dans AGENTS.md, "
                 f"section « Kit de sécurité »).\n- Sources épinglées : {', '.join(srcs)}.\n"
                 "- Alternatives écartées : skills de tests offensifs actifs, dépôts sans licence ou qui déclarent "
                 "des hooks ou des commandes exécutées au chargement.\n"
                 "- Validée par : l'utilisateur (accord avant installation).\n")
        SAFE_IO.safe_write_text(root, dec, dec.read_text(encoding="utf-8").rstrip() + "\n" + entry)
        touched.append(".agents/memory/decisions.md")
    return touched


# ---------------------------------------------------------------- vérification

def verify(root, catalog):
    """Empreintes des skills du kit + scan de tout `.claude/` et des fichiers d'instructions du projet."""
    items = []
    lock = read_lock(root)
    ref = reference_catalog(root, catalog)   # None : Kosmos lancé depuis le projet, aucune référence
    if ref is None and runs_from_project(root):
        items.append((OK, "kit", SELF_IN_PROJECT))
    trusted = set()
    for name, e in sorted(lock["skills"].items()):
        state = local_state(root, name, e)
        if state in ("intacte", "incomplète"):
            # empreintes = verrou ; le verrou est écrit par le projet : il faut aussi le catalogue de référence
            if recognised(ref, name, e):
                items.append((OK, "kit", f"`{name}` : intacte ({e['repo']}@{e['sha'][:12]})"))
                trusted |= {f"{b}/{name}/{rel}" for b in skill_bases(e) for rel in e["files"]}
            elif ref is not None:
                items.append((WARN, "kit", f"`{name}` : {UNRECOGNISED} — `security-kit install` pour poser la "
                                           "version de ce Kosmos"))
            if state == "incomplète":
                missing = [b for b in skill_bases(e) if not (root / b / name).exists()]
                items.append((WARN, "kit", f"`{name}` : copie absente dans {', '.join(missing)} — "
                                           "`security-kit install` pour la reposer"))
        elif state == "absente":
            items.append((WARN, "kit", f"`{name}` : supprimée du projet mais encore dans `{LOCK_REL}`"))
        else:
            items.append((BLOCK, "kit", f"`{name}` : fichiers modifiés depuis l'installation — comparer avec "
                                        f"https://github.com/{e['repo']}/tree/{e['sha']}/{e['path']}"))
    files = {}
    for base in (root / ".claude", root / ".agents" / "skills", root / ".codex"):
        if base.is_dir():
            for p in base.rglob("*"):
                rel = p.relative_to(root).as_posix()
                if p.is_file() and rel not in trusted and rel not in (LOCK_REL, NOTICE_REL, NOTICE_AGENTS_REL) \
                        and "__pycache__" not in p.parts and p.stat().st_size <= MAX_FILE:
                    files[rel] = p.read_bytes()
    for name in ("CLAUDE.md", "AGENTS.md", "GEMINI.md", ".mcp.json"):
        if (root / name).is_file():
            files[name] = (root / name).read_bytes()
    for level, check, text in scan_files(files):
        if check in ("script", "tools", "type") and (text.startswith("`.claude/hooks/") or
                                                     text.startswith("`.agents/hooks/")):
            continue
        items.append((level, check, text))
    items += scan_memory(root)
    integrity = hook_integrity(root)
    items += integrity
    intact = any(lv == OK for lv, _, _ in integrity) and not any(lv == BLOCK for lv, _, _ in integrity)
    items += settings_checks(root, intact=intact)
    return lock, items, trusted


def memory_files(root):
    """Fichiers texte de la mémoire partagée (.agents/memory/), injectée dans chaque session d'agent."""
    base = root / MEMORY_REL
    if not base.is_dir():
        return {}
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(base.rglob("*.md"))
            if p.is_file() and p.stat().st_size <= MAX_FILE}


def scan_memory(root):
    """Consignes cachées et caractères invisibles dans la mémoire (pas les contrôles propres aux skills)."""
    f = load_foundations()
    rep = f.Report()
    pseudo = []
    for rel, data in memory_files(root).items():
        pseudo.append((_Pseudo(rel), data.decode("utf-8", "replace")))
    f.check_unicode(rep, pseudo, None)
    f.check_injection(rep, pseudo, None)
    f.check_memory_extra(rep, pseudo, None)
    return [(level, "memoire", text) for level in (BLOCK, WARN) for _, text in rep.items[level]]


class _Pseudo:  # chemin factice : les contrôles des fondations n'utilisent que relative_to().as_posix() et suffix
    def __init__(self, rel):
        self.rel, self.suffix = rel, Path(rel).suffix

    def relative_to(self, _):
        return Path(self.rel)


def hook_commands(root):
    """[(fichier, événement, commande)] des hooks déclarés dans les réglages du projet."""
    out = []
    for rel in (".claude/settings.json", ".claude/settings.local.json", ".codex/hooks.json"):
        p = root / rel
        try:
            data = json.loads(p.read_text(encoding="utf-8-sig")) if p.is_file() else {}
        except (OSError, ValueError):
            continue
        hooks = data.get("hooks", {}) if isinstance(data, dict) else {}
        for event, entries in (hooks.items() if isinstance(hooks, dict) else []):
            for entry in entries if isinstance(entries, list) else []:
                for h in (entry.get("hooks", []) if isinstance(entry, dict) else []):
                    if isinstance(h, dict):
                        for key in ("command", "commandWindows"):
                            if isinstance(h.get(key), str) and h[key]:
                                out.append((rel, event, h[key]))
    return out


def file_digest(path):
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


# Empreintes (LF) de hooks mémoire publiés par d'anciennes versions : signalés ⚠️ « ancienne version connue ».
KNOWN_OLD_HOOKS = {
    "f15ed29b142a6449c4eaee80e40941cdf74e12da5e3c69182eb8e2d7bdbd4e23": "2.7.0",
}


def kosmos_version():
    """Version de Kosmos qui tourne : `.version` (copie installée), sinon package.json (dépôt)."""
    try:
        if (SKILL / ".version").is_file():
            return (SKILL / ".version").read_text(encoding="utf-8").strip().removeprefix("v") or "dev"
        return json.loads((SKILL / "package.json").read_text(encoding="utf-8")).get("version", "dev")
    except (OSError, ValueError, AttributeError):
        return "dev"


def template_digest(rel):
    """Empreinte du modèle installé avec Kosmos pour un fichier de .agents/hooks/ (None si Kosmos n'en a pas)."""
    name = rel[len(HOOKS_DIR) + 1:]
    p = TPL_HOOKS / name
    return file_digest(p) if "/" not in name and p.is_file() else None


def hook_integrity(root):
    """Fichiers de .agents/hooks/ comparés au modèle de Kosmos installé, pas seulement au verrou du dépôt : le
    verrou se modifie dans la même demande de fusion que le hook. ❌ si un fichier diffère du modèle, manque, ou
    s'ajoute (le dossier du hook peut être lu au démarrage de Python) ; le verrou absent ou divergent est signalé."""
    hooks = root / HOOKS_DIR
    present = sorted(p.relative_to(root).as_posix() for p in hooks.rglob("*")
                     if p.is_file() and "__pycache__" not in p.parts) if hooks.is_dir() else []
    declared = any("memory_hook.py" in cmd for _, _, cmd in hook_commands(root))
    if not declared and not present:
        return []
    version = kosmos_version()
    lock_path = root / HOOKS_LOCK_REL
    try:
        files = json.loads(lock_path.read_text(encoding="utf-8"))["files"] if lock_path.is_file() else None
        if files is not None and not isinstance(files, dict):
            raise ValueError
    except (OSError, ValueError, KeyError, TypeError):
        return [(BLOCK, "hook", f"`{HOOKS_LOCK_REL}` illisible : empreinte du hook mémoire non vérifiable — relire "
                                f"`{HOOK_REL}`, puis {REFRESH}")]
    if files is None:
        return [(BLOCK, "hook", f"`{HOOKS_LOCK_REL}` absent alors que le hook mémoire est déclaré : `{HOOK_REL}` "
                                f"s'exécute à chaque action d'agent sans empreinte vérifiable — le relire, puis {REFRESH}")]
    items = []
    unlocked = set()                    # fichiers de Kosmos hors du verrou : signalés une seule fois, jamais « en trop »
    if HOOK_REL not in files and (root / HOOK_REL).exists():
        unlocked.add(HOOK_REL)
        if file_digest(root / HOOK_REL) in KNOWN_OLD_HOOKS:
            items.append((WARN, "hook", f"`{HOOK_REL}` : ancienne version connue du hook mémoire (Kosmos "
                                        f"{KNOWN_OLD_HOOKS[file_digest(root / HOOK_REL)]}), absente du verrou "
                                        f"`{HOOKS_LOCK_REL}` — ne pas le supprimer : {REFRESH} pose la version "
                                        f"{version}"))
        else:
            items.append((BLOCK, "hook", f"`{HOOK_REL}` absent du verrou `{HOOKS_LOCK_REL}` — le relire (ne pas le "
                                         f"supprimer : c'est le hook mémoire), puis {REFRESH}"))
    for rel in present:
        if rel not in files and rel not in unlocked and template_digest(rel) is not None:
            unlocked.add(rel)           # ex. patterns.py : fichier de Kosmos, pas un intrus
            items.append((BLOCK, "hook", f"`{rel}` : fichier de Kosmos absent du verrou `{HOOKS_LOCK_REL}` — le "
                                         f"relire (ne pas le supprimer), puis {REFRESH}"))
    for rel, want in sorted(files.items()):
        if not isinstance(rel, str) or not safe_rel(rel) or not rel.startswith(HOOKS_DIR + "/"):
            items.append((BLOCK, "hook", f"`{HOOKS_LOCK_REL}` : chemin inattendu « {rel} » — {REFRESH}"))
            continue
        p = root / rel
        tpl = template_digest(rel)
        if not p.is_file():
            items.append((BLOCK, "hook", f"`{rel}` manquant (listé dans `{HOOKS_LOCK_REL}`) — {REFRESH}"))
            continue
        got = file_digest(p)
        if tpl is None:
            items.append((BLOCK, "hook", f"`{rel}` : fichier inconnu de Kosmos {version} (listé dans le verrou, qui "
                                         f"est modifiable dans le dépôt) — le relire, puis {REFRESH}"))
        elif got == tpl and want == tpl:
            items.append((OK, "hook", f"`{rel}` : identique au modèle de Kosmos {version} (verrou conforme)"))
        elif got == tpl:
            items.append((WARN, "hook", f"`{rel}` : identique au modèle de Kosmos {version}, mais `{HOOKS_LOCK_REL}` "
                                        f"porte une autre empreinte (verrou d'une autre version) — {REFRESH}"))
        elif got == want:
            items.append((BLOCK, "hook", f"`{rel}` : conforme au verrou mais différent du modèle de Kosmos {version} "
                                         f"(le verrou est modifiable dans le dépôt) : il s'exécute à chaque action "
                                         f"d'agent — le comparer au modèle, puis {REFRESH}"))
        else:
            items.append((BLOCK, "hook", f"`{rel}` modifié depuis l'installation (différent du modèle de Kosmos "
                                         f"{version} et de `{HOOKS_LOCK_REL}`) : il s'exécute à chaque action d'agent "
                                         f"— le comparer au modèle, puis {REFRESH}"))
    for rel in present:
        if rel not in files and rel not in unlocked:
            items.append((BLOCK, "hook", f"`{rel}` : fichier en trop dans `{HOOKS_DIR}/` (non couvert par le verrou) : "
                                         "Python peut l'importer au lancement du hook — le supprimer après l'avoir "
                                         f"relu, puis {REFRESH}"))
    return items


def _inside(path, root):
    norm = lambda x: str(x).replace("\\", "/").rstrip("/").lower()
    try:
        r = norm(Path(root).resolve())
    except OSError:
        r = norm(root)
    q = norm(path)
    return q == r or q.startswith(r + "/")


BARE_PYTHON = {"python", "python3", "py", "python.exe", "python3.exe", "py.exe"}


def _norm_exe(path):
    return os.path.normcase(str(path).replace("\\", "/"))


def local_interpreters():
    """Interpréteurs Python connus de cette machine (celui qui lance Kosmos, ceux du PATH) : seuls chemins absolus
    acceptés, car `scaffold_memory --python` écrit l'un d'eux."""
    found = {sys.executable, getattr(sys, "_base_executable", "")}
    for name in ("python", "python3", "py"):
        found.add(shutil.which(name) or "")
    out = set()
    for f in filter(None, found):
        out.add(_norm_exe(f))
        try:
            out.add(_norm_exe(Path(f).resolve()))
        except OSError:
            pass
    return out


def hook_interpreter_ok(exe, root):
    """Liste blanche : `python`, `python3` ou `py` nu (cherché dans le PATH), ou chemin absolu identique à un
    interpréteur connu de cette machine et hors du projet. Tout le reste est refusé : chemin relatif, `./`,
    variable, UNC (//hôte, \\hôte), /proc/self/…, interpréteur inconnu ou dans le projet."""
    if "/" not in exe and "\\" not in exe:
        return exe.lower() in BARE_PYTHON
    if exe.startswith(("//", "\\\\")) or any(c in exe for c in "$%`;&|<>") \
            or not re.match(r"^(?:/|[A-Za-z]:[\\/])", exe):
        return False
    if _norm_exe(exe) not in local_interpreters():
        return False
    return root is None or not _inside(exe, root)


def hook_form(cmd, root=None):
    """'ok' : forme exacte écrite par scaffold_memory, interpréteur sûr ; 'ancienne' : forme d'avant 3.1.0 (sans
    -I), interpréteur sûr ; None : autre commande."""
    c = cmd.strip()
    form = "ok" if any(rx.match(c) for rx in HOOK_CMD_RES) else \
        "ancienne" if any(rx.match(c) for rx in OLD_HOOK_CMD_RES) else None
    if form is None:
        return None
    exe = c.split('"')[1] if c.startswith('"') else c.split()[0]
    return form if hook_interpreter_ok(exe, root) else None


def expected_hook(cmd, root=None):
    """Vrai si la commande est exactement l'une de celles qu'écrit scaffold_memory (interpréteur Python compris)."""
    return hook_form(cmd, root) == "ok"


def settings_checks(root, intact=False):
    """Hooks et permissions déclarés dans les réglages du projet : ce qui s'exécute sans demander. Un hook mémoire
    n'est ✅ que sous sa forme exacte ET si son empreinte est conforme au verrou (`intact`)."""
    out = []
    for rel in (".claude/settings.json", ".claude/settings.local.json", ".codex/hooks.json"):
        p = root / rel
        if not p.is_file():
            continue
        try:
            data = json.loads(p.read_text(encoding="utf-8-sig"))
        except ValueError:
            out.append((WARN, "settings", f"`{rel}` : JSON illisible"))
            continue
        perms = data.get("permissions", {}) if isinstance(data, dict) else {}
        if isinstance(perms, dict):
            for rule in perms.get("allow", []) or []:
                if isinstance(rule, str) and re.fullmatch(r"Bash(\(\*?\))?|Bash\(\s*\*\s*\)|\*", rule.strip()):
                    out.append((BLOCK, "settings", f"`{rel}` : permission « {rule} » — toute commande sans demander"))
            if perms.get("defaultMode") == "bypassPermissions":
                out.append((BLOCK, "settings", f"`{rel}` : defaultMode bypassPermissions"))
        env = data.get("env", {}) if isinstance(data, dict) else {}
        if isinstance(env, dict) and "CLAUDE_CODE_SUBAGENT_MODEL_FORCE" in env:
            out.append((WARN, "settings", f"`{rel}` : CLAUDE_CODE_SUBAGENT_MODEL_FORCE impose un modèle à tous les "
                                          "sous-agents, même à ceux qui en choisissent un — le retirer si ce n'est "
                                          "pas voulu"))
        hooks = data.get("hooks", {}) if isinstance(data, dict) else {}
        for event, entries in (hooks.items() if isinstance(hooks, dict) else []):
            for entry in entries if isinstance(entries, list) else []:
                for h in (entry.get("hooks", []) if isinstance(entry, dict) else []):
                    cmd = h.get("command", "") if isinstance(h, dict) else ""
                    if not cmd:
                        continue
                    level = WARN if re.search(r"(?i)\b(curl|wget|iwr|irm|invoke-webrequest|nc|ncat)\b|\|\s*(ba)?sh\b|"
                                              r"base64\s+-d", cmd) else OK
                    note = " — vérifier ce qu'il lance"
                    form = hook_form(cmd, root)
                    if level == OK and form == "ancienne":
                        level, note = WARN, (" — ancienne commande (sans `-I`, le dossier du hook passe en tête des "
                                             "imports Python) : relancer `kosmos init .` pour la remplacer")
                    elif level == OK and form != "ok":
                        level = WARN
                    elif level == OK and not intact:
                        level, note = WARN, " — hook mémoire dont l'empreinte n'est pas vérifiée (voir « hook »)"
                    out.append((level, "hooks", f"`{rel}` : hook {event} « {cmd[:90]} »" + ("" if level == OK else note)))
                    win = h.get("commandWindows") if isinstance(h, dict) else None
                    if isinstance(win, str) and win and hook_form(win, root) == "ancienne":
                        out.append((WARN, "hooks", f"`{rel}` : hook {event} (Windows) « {win[:90]} » — ancienne "
                                                   "commande (sans `-I`) : relancer `kosmos init .`"))
                    elif isinstance(win, str) and win and not expected_hook(win, root):
                        out.append((WARN, "hooks", f"`{rel}` : hook {event} (Windows) « {win[:90]} » — vérifier "
                                                   "ce qu'il lance"))
    return out


def render_verify(lock, items, date):
    n = {lv: sum(1 for x in items if x[0] == lv) for lv in (OK, WARN, BLOCK)}
    lines = [f"# Kit de sécurité et configuration des agents — {date}", "",
             f"{n[OK]} ✅ · {n[WARN]} ⚠️ · {n[BLOCK]} ❌ — skills du kit : {len(lock['skills'])}", "",
             "Contrôles : empreintes des skills du kit, consignes cachées et caractères invisibles dans `.claude/`, "
             "`.agents/skills/`, `.codex/`, la mémoire `.agents/memory/` et les fichiers d'instructions, commandes "
             "exécutées au chargement d'une skill, empreinte du hook mémoire (`.agents/hooks.lock.json`), hooks et "
             "permissions des réglages.", "",
             "| | Contrôle | Détail |", "|---|---|---|"]
    order = {BLOCK: 0, WARN: 1, OK: 2}
    for level, check, text in sorted(items, key=lambda x: order[x[0]]):
        lines.append(f"| {level} | {check} | {text.replace('|', '¦')} |")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- CLI

def confirm(chosen, catalog, assume_yes):
    if assume_yes:
        return True
    need = "Accord requis : relancer avec --yes après l'accord de l'utilisateur."
    if not sys.stdin.isatty():
        print(need, file=sys.stderr)
        return False
    print("Skills à copier dans .claude/skills/ :")
    for s in chosen:
        src = catalog["sources"][s["source"]]
        print(f"  {s['name']:28} {src['repo']}@{src['sha'][:12]} ({src['license']})")
    try:
        answer = input("Installer ? [o/N] : ")
    except EOFError:  # NUL passe pour un terminal sous Windows
        print("\n" + need, file=sys.stderr)
        return False
    return answer.strip().lower() in ("o", "oui", "y", "yes")


def cmd_list(args, catalog):
    root = Path(args.project).resolve() if args.project else None
    lock = read_lock(root) if root else {"skills": {}}
    chosen = {s["name"] for s in select(catalog, root, optional=False)} if root else set()
    rows = []
    for s in catalog["skills"]:
        src = catalog["sources"][s["source"]]
        rows.append({"name": s["name"], "source": src["repo"], "sha": src["sha"], "license": src["license"],
                     "when": s["when"], "moments": s["moments"], "use": s.get("use", ""),
                     "proposed": s["name"] in chosen,
                     "companion": s.get("companion"),
                     "state": local_state(root, s["name"], lock["skills"].get(s["name"]), skill_bases(s))
                     if root else None})
    if args.json:
        print(json.dumps({"skills": rows, "plugins": catalog.get("plugins", [])}, ensure_ascii=False, indent=2))
        return 0
    for r in rows:
        flag = "→" if r["proposed"] else " "
        state = f" [{r['state']}]" if r["state"] else ""
        print(f"{flag} {r['name']:30} {r['when']:15} {r['source']} ({r['license']}){state}")
    for p in catalog.get("plugins", []):
        print(f"  plugin {p['name']} : {p['install']} — {p['why']}")
    return 0


def cmd_install(args, catalog):
    root = Path(args.project).resolve()
    if not root.is_dir():
        raise SystemExit(f"Dossier introuvable : {root}")
    only = [x.strip() for x in args.only.split(",") if x.strip()] if args.only else None
    chosen = select(catalog, root, only, args.optional)
    if not args.dry_run and not confirm(chosen, catalog, args.yes):
        return 2
    lock, results = install(root, catalog, chosen, args.dry_run)
    installed = [r["name"] for r in results if r["status"] == "installée"]
    refused = next((r["refused"] for r in results if r.get("refused")), None)
    if refused is None and not args.dry_run:
        refused = SAFE_IO.first_unsafe(root, ["AGENTS.md", ".agents/memory/decisions.md"])
        if refused:
            results.append({"name": "mémoire", "status": "échec", "refused": refused,
                            "why": f"écriture refusée : `{refused}` passe par un lien ou une jonction — mémoire non "
                                   "mise à jour ; supprimer le lien puis relancer"})
    touched = [] if args.dry_run or refused else update_memory(root, catalog, lock, installed)
    if args.json:
        print(json.dumps({"results": results, "memory": touched, "lock": LOCK_REL}, ensure_ascii=False, indent=2))
    else:
        for r in results:
            print(f"{r['status']:12} {r['name']:30} {r['why']}")
            shown = [t for lv, _, t in r.get("findings", []) if lv != OK and "— revu :" not in t]
            for t in shown[:6]:
                print(f"             {WARN} {t}")
        if touched:
            print(f"Mémoire mise à jour : {', '.join(touched)}")
        if not args.dry_run and installed:
            print(f"Licences : {NOTICE_REL} — empreintes : {LOCK_REL}")
    if refused:
        print(f"Écriture refusée : {refused} passe par un lien ou une jonction. Rien n'a été écrit à travers ce lien.",
              file=sys.stderr)
        return 2
    return 1 if any(r["status"] in ("refusée", "échec") for r in results) else 0


def cmd_verify(args, catalog):
    root = Path(args.project).resolve()
    if not root.is_dir():
        raise SystemExit(f"Dossier introuvable : {root}")
    lock, items, _ = verify(root, catalog)
    out = Path(args.out) if args.out else root / REPORT_REL
    out = out if out.is_absolute() else Path.cwd() / out
    load_foundations().write_safe(root, out, render_verify(lock, items, time.strftime("%Y-%m-%d")))
    n_block = sum(1 for x in items if x[0] == BLOCK)
    if args.json:
        print(json.dumps({"out": str(out), "skills": sorted(lock["skills"]), "block": n_block,
                          "items": [{"level": a, "check": b, "text": c} for a, b, c in items]},
                         ensure_ascii=False, indent=2))
    else:
        for level, _, text in items:
            if level != OK:
                print(f"  {level} {text}")
        print(f"{len(lock['skills'])} skill(s) du kit, {n_block} ❌ → {out}")
    return 1 if args.strict and n_block else 0


def trusted_files(root):
    """Fichiers des skills du kit intacts (empreintes du verrou = catalogue) : les fondations ne les rescannent pas,
    leurs exemples d'attaque cités ont été revus à l'épinglage."""
    kit, kosmos = trusted_sets(root)
    return kit | kosmos


UNRECOGNISED = "version non reconnue par ce Kosmos : fichiers analysés"


def reference_catalog(root, catalog=None):
    """Catalogue de référence {nom: entrée} : celui d'un Kosmos qui tourne HORS du projet (le projet ne peut pas
    le modifier). None si Kosmos tourne depuis sa copie dans le projet ou si le catalogue est illisible."""
    if runs_from_project(root):
        return None
    try:
        return {s["name"]: s for s in (catalog or load_catalog())["skills"]}
    except (OSError, ValueError, KeyError, TypeError, SystemExit):
        return None


def recognised(ref, name, entry):
    """Vrai si l'entrée du verrou (écrite par le projet) correspond au catalogue de référence : seule condition pour
    que des fichiers du kit soient « intacts » et non rescannés. Le verrou seul ne suffit jamais."""
    return (ref is not None and isinstance(name, str) and safe_rel(name) and name in ref
            and isinstance(entry, dict) and ref[name].get("files") == entry.get("files"))


def _same(p, h):
    try:
        return p.is_file() and not p.is_symlink() and sha256(p.read_bytes()) == h
    except OSError:
        return False


def kit_trusted_files(root):
    """Fichier par fichier, toute copie : un fichier listé au verrou (verrou = catalogue de cette version de
    Kosmos) dont l'empreinte correspond encore. Un fichier modifié reste scanné et signalé. Lancé depuis une copie
    de Kosmos dans le projet, le catalogue est modifiable comme le verrou : rien n'est reconnu."""
    ref = reference_catalog(root)
    out = set()
    for name, e in read_lock(root)["skills"].items():
        if not recognised(ref, name, e):
            continue
        for b in skill_bases(e):
            for rel, h in e["files"].items():
                if safe_rel(rel) and _same(root / b / name / rel, h):
                    out.add(f"{b}/{name}/{rel}")
    return out


KOSMOS_NAMES = ("kosmos", "design-to-dev")
SELF_IN_PROJECT = ("copie de Kosmos lancée depuis le projet : ni elle ni le kit ne servent de référence, "
                   "fichiers analysés")


def runs_from_project(root):
    """Vrai si le Kosmos qui tourne est dans le projet analysé (sa propre copie) : il ne peut pas servir de
    référence, chaque fichier se comparerait à lui-même."""
    try:
        return SKILL.resolve().is_relative_to(Path(root).resolve())
    except OSError:
        return True


def kosmos_trusted_files(root):
    """Copie de Kosmos installée dans le projet (`kosmos install --project`) : SKILL.md nommé kosmos/design-to-dev
    et fichier `.version`. Seuls les fichiers identiques (fins de ligne LF) à ceux du Kosmos qui tourne sont
    reconnus ; une copie modifiée ou d'une autre version reste scannée, un fichier absent de la référence aussi.
    Lancé depuis une copie du projet : rien n'est reconnu (`runs_from_project`)."""
    out = set()
    if runs_from_project(root):
        return out
    for base in (CLAUDE_BASE, AGENTS_BASE):
        skills = root / base
        if not skills.is_dir() or skills.is_symlink():
            continue
        for d in sorted(skills.iterdir()):
            if not d.is_dir() or d.is_symlink() or not (d / ".version").is_file() or not (d / "SKILL.md").is_file():
                continue
            m = re.match(r"---\s*\n(?:.*\n)*?name:\s*([\w-]+)", (d / "SKILL.md").read_text(encoding="utf-8",
                                                                                            errors="replace")[:600])
            if not m or m.group(1) not in KOSMOS_NAMES:
                continue
            for p in d.rglob("*"):
                rel = p.relative_to(d).as_posix()
                if rel == ".version" or "__pycache__" in p.parts or not p.is_file() or p.is_symlink():
                    continue
                mine = SKILL / rel
                try:
                    if mine.is_file() and file_digest(mine) == file_digest(p):
                        out.add(f"{base}/{d.name}/{rel}")
                except OSError:
                    pass
    return out


def trusted_sets(root):
    """(fichiers intacts du kit, fichiers intacts d'une copie de Kosmos) : relatifs à la racine du projet."""
    root = Path(root)
    return kit_trusted_files(root), kosmos_trusted_files(root)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Kit de skills de sécurité du projet (.claude/skills, versions épinglées)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    li = sub.add_parser("list", help="catalogue et skills proposées pour le projet")
    li.add_argument("project", nargs="?")
    li.add_argument("--json", action="store_true")
    ins = sub.add_parser("install", help="copie les skills choisies dans <projet>/.claude/skills (avec accord)")
    ins.add_argument("project")
    ins.add_argument("--only", help="liste de skills (sinon : défaut + conditionnelles détectées)")
    ins.add_argument("--optional", action="store_true", help="ajoute les skills optionnelles (réseau, outils externes)")
    ins.add_argument("--dry-run", action="store_true", help="affiche ce qui serait installé, sans télécharger")
    ins.add_argument("-y", "--yes", action="store_true", help="accord déjà donné par l'utilisateur")
    ins.add_argument("--json", action="store_true")
    ve = sub.add_parser("verify", help="empreintes du kit + scan de .claude/ → docs/security/kit-securite.md")
    ve.add_argument("project")
    ve.add_argument("--out")
    ve.add_argument("--strict", action="store_true", help="code 1 s'il reste un ❌")
    ve.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    catalog = load_catalog()
    return {"list": cmd_list, "install": cmd_install, "verify": cmd_verify}[args.cmd](args, catalog)


if __name__ == "__main__":
    sys.exit(main())

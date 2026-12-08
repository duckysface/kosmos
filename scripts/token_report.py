#!/usr/bin/env python3
"""Kosmos : rapport local du gaspillage de tokens, construit à partir des transcriptions de Claude Code.

Uniquement des nombres : aucun texte de conversation, de prompt ou de résultat d'outil n'est conservé ni affiché.

  token_report.py [--jours N] [--projet DIR] [--tout] [--json]

Définitions : un tour = un `message.id` assistant unique ; une délégation sans modèle = un appel Agent/Task sans
`model` ; un sous-agent = un fichier `…/subagents/*.jsonl` ; « n'a fait que lire » = seulement Read, Grep, Glob,
WebSearch, WebFetch, ToolSearch, SubagentHandback ; le projet d'un fichier = son dossier sous `projects/`.
"""
import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

READ_ONLY = {"Read", "Grep", "Glob", "WebSearch", "WebFetch", "ToolSearch", "SubagentHandback"}
USAGE_KEYS = (("entree", "input_tokens"), ("cache_lu", "cache_read_input_tokens"),
              ("cache_ecrit", "cache_creation_input_tokens"), ("sortie", "output_tokens"))
MAX_LOADED_LINES = 200
THRESHOLDS = {"sans_modele_pct": 5.0, "contexte": 150000, "tours_opus": 40, "lectures_entieres_pct": 30.0}
LOG_MAX_LINES = 5000
KNOWN_KINDS = ("recherche", "execution", "relecture", "conception")
KNOWN_ACTIONS = ("deny", "warn")


def encode_path(path):
    """Nom de dossier de Claude Code pour un chemin : tout caractère non alphanumérique devient « - »."""
    return re.sub(r"[^A-Za-z0-9]", "-", str(path))


def projects_dir():
    base = os.environ.get("CLAUDE_CONFIG_DIR")
    return (Path(base) if base else Path.home() / ".claude") / "projects"


def is_expensive(model):
    low = (model or "").lower()
    return "opus" in low or "fable" in low


def _int(v):
    return v if isinstance(v, int) and not isinstance(v, bool) else 0


def scan_file(path, sub):
    """Lit un transcript en flux : tours, tokens par modèle, outils, délégations, lectures. Rien d'autre n'est gardé."""
    seen_msgs, seen_tools = set(), set()
    turns, last_model = 0, None
    usage_by_model, tools = {}, {}
    deleg_total = deleg_no_model = reads = reads_whole = 0
    ctx = 0
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            m = d.get("message") if isinstance(d, dict) else None
            if not isinstance(m, dict) or d.get("type") != "assistant":
                continue
            mid, u, content = m.get("id"), m.get("usage"), m.get("content")
            if (mid is not None and not isinstance(mid, str)) or (u is not None and not isinstance(u, dict))                     or (content is not None and not isinstance(content, list)):
                continue
            u = u or {}
            model = m.get("model") if isinstance(m.get("model"), str) else "inconnu"
            if not (mid and mid in seen_msgs):
                if mid:
                    seen_msgs.add(mid)
                acc = usage_by_model.setdefault(model, {"tours": 0, "entree": 0, "cache_lu": 0, "cache_ecrit": 0,
                                                        "sortie": 0})
                acc["tours"] += 1
                for name, key in USAGE_KEYS:
                    acc[name] += _int(u.get(key))
                ctx += sum(_int(u.get(k)) for k in ("input_tokens", "cache_read_input_tokens",
                                                    "cache_creation_input_tokens"))
                turns += 1
                last_model = model
            for b in content or ():
                if not isinstance(b, dict) or b.get("type") != "tool_use":
                    continue
                bid = b.get("id")
                if isinstance(bid, str) and bid:
                    if bid in seen_tools:
                        continue
                    seen_tools.add(bid)
                name = b.get("name") if isinstance(b.get("name"), str) else ""
                inp = b.get("input") if isinstance(b.get("input"), dict) else {}
                tools[name] = tools.get(name, 0) + 1
                if name in ("Agent", "Task") and not sub:
                    deleg_total += 1
                    if not inp.get("model"):
                        deleg_no_model += 1
                if name == "Read":
                    reads += 1
                    if not inp.get("limit") and not inp.get("offset"):
                        reads_whole += 1
    return {"turns": turns, "ctx": ctx, "model": last_model, "usage": usage_by_model, "tools": tools,
            "deleg": deleg_total, "deleg_no_model": deleg_no_model, "reads": reads, "reads_whole": reads_whole}


def _line_count(path):
    with open(path, "rb") as fh:
        return sum(1 for _ in fh)


def _safe_file(path, root):
    """Fichier régulier, lien exclu, situé dans le projet."""
    try:
        if path.is_symlink() or not path.is_file():
            return False
        path.resolve().relative_to(root.resolve())
        return True
    except (OSError, ValueError):
        return False


def loaded_files(root):
    """Fichiers rechargés à chaque tour : CLAUDE.md, AGENTS.md, leurs @imports (un niveau) et MEMORY.md."""
    root = Path(root)
    names = ["CLAUDE.md", "AGENTS.md"]
    imports = []
    for n in names:
        p = root / n
        if not _safe_file(p, root):
            continue
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for ref in re.findall(r"(?<![\w@])@([\w./\\-]+)", text):
            ref = ref.replace("\\", "/")
            if ref.startswith("/") or ".." in ref.split("/") or ref in names or ref in imports:
                continue
            if _safe_file(root / ref, root):
                imports.append(ref)
    out = []
    for rel in names + imports + [".agents/memory/MEMORY.md"]:
        p = root / rel
        if not _safe_file(p, root):
            continue
        try:
            n = _line_count(p)
        except OSError:
            continue
        out.append({"fichier": rel, "lignes": n, "trop_long": n > MAX_LOADED_LINES})
    return out


def delegation_log(root):
    """Blocages du garde de délégation : décompte par genre et par action, lignes mal formées ignorées."""
    root = Path(root)
    folder, path = root / ".agents", root / ".agents" / "delegation.log"
    res = {"total": 0, "par_kind": {}, "par_action": {}}
    try:
        if folder.is_symlink() or path.is_symlink() or not path.is_file():
            return res
        with open(path, encoding="utf-8", errors="replace") as fh:
            for i, line in enumerate(fh):
                if i >= LOG_MAX_LINES:
                    break
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(d, dict):
                    continue
                res["total"] += 1
                for key, field, known in (("par_kind", "kind", KNOWN_KINDS), ("par_action", "action", KNOWN_ACTIONS)):
                    v = d.get(field)
                    if isinstance(v, str) and v:
                        v = v if v in known else "autre"
                        res[key][v] = res[key].get(v, 0) + 1
    except OSError:
        pass
    return res


def collect(projects, days, project=None):
    """Métriques brutes sur les transcripts modifiés depuis `days` jours ; `project` None = tous les projets."""
    projects = Path(projects)
    cut = time.time() - days * 86400
    wanted = None
    if project is not None:
        p = Path(project)
        wanted = {encode_path(p).lower(), encode_path(os.path.abspath(p)).lower()}
        try:
            wanted.add(encode_path(p.resolve()).lower())
        except OSError:
            pass
    usage = {"principal": {}, "sous_agents": {}}
    ctx_sum = {"principal": 0, "sous_agents": 0}
    files, proj_seen = 0, set()
    main_turns = sub_turns = deleg = deleg_nm = reads = reads_whole = sessions = 0
    sub_by_model, expensive_readers, readers = {}, 0, 0
    unreadable = high_ctx = 0
    try:
        pdirs = sorted(projects.iterdir()) if projects.is_dir() else []
    except OSError:
        pdirs, unreadable = [], 1
    for pdir in pdirs:
        try:
            if not pdir.is_dir() or (wanted is not None and pdir.name.lower() not in wanted):
                continue
            candidates = list(pdir.rglob("*.jsonl"))
        except OSError:
            unreadable += 1
            continue
        for f in candidates:
            try:
                if f.is_symlink() or not f.is_file() or f.stat().st_mtime <= cut:
                    continue
                sub = "subagents" in f.relative_to(pdir).parts[:-1]
                r = scan_file(f, sub)
            except OSError:
                unreadable += 1
                continue
            files += 1
            proj_seen.add(pdir.name)
            scope = "sous_agents" if sub else "principal"
            ctx_sum[scope] += r["ctx"]
            for model, acc in r["usage"].items():
                t = usage[scope].setdefault(model, {"tours": 0, "entree": 0, "cache_lu": 0, "cache_ecrit": 0,
                                                    "sortie": 0})
                for k, v in acc.items():
                    t[k] += v
            reads += r["reads"]
            reads_whole += r["reads_whole"]
            if sub:
                sub_turns += r["turns"]
                model = r["model"] or "inconnu"
                s = sub_by_model.setdefault(model, {"n": 0, "tours": 0})
                s["n"] += 1
                s["tours"] += r["turns"]
                if r["tools"] and set(r["tools"]) <= READ_ONLY:
                    readers += 1
                    if is_expensive(model):
                        expensive_readers += 1
            else:
                sessions += 1
                main_turns += r["turns"]
                if r["turns"] and r["ctx"] // r["turns"] > THRESHOLDS["contexte"]:
                    high_ctx += 1
                deleg += r["deleg"]
                deleg_nm += r["deleg_no_model"]
    ctx_avg = {"principal": ctx_sum["principal"] // main_turns if main_turns else 0,
               "sous_agents": ctx_sum["sous_agents"] // sub_turns if sub_turns else 0}
    opus = [s for m, s in sub_by_model.items() if "opus" in m.lower()]
    opus_n, opus_t = sum(s["n"] for s in opus), sum(s["tours"] for s in opus)
    for s in sub_by_model.values():
        s["tours_moyens"] = round(s["tours"] / s["n"], 1) if s["n"] else 0
    metrics = {
        "jours": days,
        "fichiers": files,
        "projets": len(proj_seen),
        "sessions": sessions,
        "sessions_contexte_eleve": high_ctx,
        "illisibles": unreadable,
        "tours": {"principal": main_turns, "sous_agents": sub_turns},
        "tokens": usage,
        "contexte_moyen_par_tour": ctx_avg,
        "delegations": {"total": deleg, "sans_modele": deleg_nm,
                        "pct": round(100.0 * deleg_nm / deleg, 1) if deleg else 0.0},
        "sous_agents": {"total": sum(s["n"] for s in sub_by_model.values()), "par_modele": sub_by_model,
                        "lecteurs": readers, "lecteurs_chers": expensive_readers,
                        "tours_moyens_opus": round(opus_t / opus_n, 1) if opus_n else 0},
        "lectures": {"total": reads, "entieres": reads_whole,
                     "pct": round(100.0 * reads_whole / reads, 1) if reads else 0.0},
    }
    if project is not None:
        metrics["fichiers_charges"] = loaded_files(project)
        metrics["journal_delegations"] = delegation_log(project)
    return metrics


def _n(v):
    return f"{int(v):,}".replace(",", " ")


def _sessions_section(m):
    t = m["tours"]
    d, sa, lec = m["delegations"], m["sous_agents"], m["lectures"]
    lines = [f"Période : {m['jours']} derniers jours. {m['fichiers']} fichiers lus, {m['projets']} projet(s), "
             f"{m['sessions']} session(s) principale(s).", "",
             "## Tours", "",
             f"- Tours (réponses uniques) : {_n(t['principal'])} en session principale, {_n(t['sous_agents'])} en sous-agents.",
             "- Contexte moyen par tour : "
             f"{_n(m['contexte_moyen_par_tour']['principal'])} tokens en session principale, "
             f"{_n(m['contexte_moyen_par_tour']['sous_agents'])} en sous-agents."]
    if m.get("sessions_contexte_eleve"):
        lines.append(f"- {_n(m['sessions_contexte_eleve'])} session(s) dépassent {_n(THRESHOLDS['contexte'])} tokens "
                     "de contexte moyen par tour.")
    for scope, title in (("principal", "Session principale"), ("sous_agents", "Sous-agents")):
        lines += ["", f"## Tokens par modèle : {title}", "", "| Modèle | Tours | Entrée | Cache lu | Cache écrit | Sortie |",
                  "|---|---:|---:|---:|---:|---:|"]
        rows = m["tokens"].get(scope, {})
        for model, a in sorted(rows.items(), key=lambda x: -(x[1]["cache_lu"] + x[1]["entree"])):
            lines.append(f"| {model} | {_n(a['tours'])} | {_n(a['entree'])} | {_n(a['cache_lu'])} | "
                         f"{_n(a['cache_ecrit'])} | {_n(a['sortie'])} |")
        if not rows:
            lines.append("| (aucun) | 0 | 0 | 0 | 0 | 0 |")
    lines += ["", "## Délégations", "",
              f"- Délégations : {_n(d['total'])}, dont {_n(d['sans_modele'])} sans modèle ({d['pct']} %).",
              f"- Sous-agents : {_n(sa['total'])}, dont {_n(sa['lecteurs'])} n'ont fait que lire "
              f"({_n(sa['lecteurs_chers'])} sur un modèle cher).",
              f"- Tours moyens d'un sous-agent Opus : {sa['tours_moyens_opus']}.",
              f"- Lectures entières de fichier : {_n(lec['entieres'])} sur {_n(lec['total'])} ({lec['pct']} %)."]
    if sa["par_modele"]:
        lines += ["", "| Modèle du sous-agent | Sous-agents | Tours moyens |", "|---|---:|---:|"]
        for model, s in sorted(sa["par_modele"].items(), key=lambda x: -x[1]["n"]):
            lines.append(f"| {model} | {_n(s['n'])} | {s['tours_moyens']} |")
    return lines


def render(metrics, project_root=None):
    m = metrics
    lines = ["# Rapport de tokens", ""]
    has_sessions = bool(m.get("fichiers"))
    if has_sessions:
        lines += _sessions_section(m)
    else:
        lines.append("Aucune session trouvée sur les %d derniers jours." % m.get("jours", 0))
    if m.get("illisibles"):
        lines += ["", f"{_n(m['illisibles'])} élément(s) illisible(s) ignoré(s)."]
    files = m.get("fichiers_charges")
    if files is not None:
        lines += ["", "## Fichiers chargés à chaque tour", ""]
        if files:
            for f in files:
                flag = f" : trop long (plus de {MAX_LOADED_LINES} lignes)" if f["trop_long"] else ""
                lines.append(f"- `{f['fichier']}` : {_n(f['lignes'])} lignes{flag}")
        else:
            lines.append("- Aucun fichier trouvé dans le projet.")
    j = m.get("journal_delegations")
    if j is not None and j["total"]:
        lines += ["", "## Blocages du garde de délégation", "", f"- Total : {_n(j['total'])}."]
        for k, v in sorted(j["par_kind"].items(), key=lambda x: -x[1]):
            lines.append(f"- Genre {k} : {_n(v)}")
        for k, v in sorted(j["par_action"].items(), key=lambda x: -x[1]):
            lines.append(f"- Action {k} : {_n(v)}")
    fixes = []
    if has_sessions:
        d, sa, lec = m["delegations"], m["sous_agents"], m["lectures"]
        if sa["lecteurs_chers"] > 0:
            fixes.append("Des sous-agents chers n'ont fait que lire : fixer `model: haiku` (ou sonnet) pour la recherche.")
        if d["total"] and d["pct"] > THRESHOLDS["sans_modele_pct"]:
            fixes.append("Plus de 5 % des délégations n'ont pas de modèle : toujours passer `model` à Agent/Task.")
        if max(m["contexte_moyen_par_tour"].values()) > THRESHOLDS["contexte"]:
            fixes.append("Contexte moyen par tour au-delà de 150 000 : ouvrir une session neuve ou utiliser /compact.")
        if m.get("sessions_contexte_eleve"):
            fixes.append("Repartir d'une session neuve entre deux tâches sans lien : la mémoire `.agents/` porte la reprise.")
        if sa["tours_moyens_opus"] > THRESHOLDS["tours_opus"]:
            fixes.append("Les sous-agents Opus font plus de 40 tours en moyenne : borner la tâche ou prendre un modèle moins cher.")
        if lec["total"] and lec["pct"] > THRESHOLDS["lectures_entieres_pct"]:
            fixes.append("Plus de 30 % des lectures sont entières : lire avec `offset` et `limit`, chercher avec Grep d'abord.")
    for f in files or ():
        if f["trop_long"]:
            if f["fichier"].endswith("MEMORY.md"):
                todo = "garder une ligne par souvenir et mettre le détail dans les fichiers de mémoire"
            else:
                todo = "déplacer le détail dans des fichiers dédiés sous `docs/` ou `.agents/memory/`, garder les règles et les renvois"
            fixes.append(f"`{f['fichier']}` dépasse {MAX_LOADED_LINES} lignes et est rechargé à chaque tour : {todo}.")
    lines += ["", "## À corriger", ""]
    lines += [f"- {x}" for x in fixes] or ["- Rien à signaler selon les seuils."]
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(prog="kosmos tokens", description="Rapport local du gaspillage de tokens.")
    ap.add_argument("--jours", type=int, default=14, help="fenêtre en jours (défaut 14)")
    ap.add_argument("--projet", default=None, help="dossier du projet (défaut : dossier courant)")
    ap.add_argument("--tout", action="store_true", help="lire tous les projets")
    ap.add_argument("--json", action="store_true", help="afficher les métriques en JSON")
    args = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    root = Path(args.projet) if args.projet else Path.cwd()
    metrics = collect(projects_dir(), max(args.jours, 0), None if args.tout else root)
    if args.tout:
        metrics["fichiers_charges"] = loaded_files(root)
        metrics["journal_delegations"] = delegation_log(root)
    if args.json:
        print(json.dumps(metrics, ensure_ascii=False, indent=2))
    else:
        sys.stdout.write(render(metrics, root))
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Kosmos : base de sécurité statique et exigences par stack.

Lecture seule : rien n'est exécuté. Chaque résultat est un CANDIDAT (motif repéré) ou
NEEDS_VALIDATION (contrôle invisible dans le code : à vérifier au déploiement). Aucune
sévérité n'est attribuée ici : seule une vérification humaine ou un audit complet
(skill security-audit) confirme une vulnérabilité.

  security_check.py scan <dossier> [--json] [--out findings.json]
  security_check.py foundations <cible> [--out docs/security/fondations.md] [--strict] [--run-audits] [--online]
                                [--registry <url>] [--json]
  security_check.py deps <cible> [--online] [--out docs/security/dependances.md] [--strict] [--json]
  security_check.py requirements --intent dashboard[,backend] [--inventory design-inventory.json] [--out exigences.md] [--folder <cible>]
  security_check.py migrate-pq <cible> [--dry-run] [--compat-tls12] [--json]

`migrate-pq` est la seule commande qui écrit dans le projet : elle applique par défaut la migration
post-quantique (sauvegarde d'abord, rapport docs/security/migration-pq.md) ; jamais dans un export brut.
"""
import argparse
import importlib.util
import json
import os
import re
import sys
from pathlib import Path

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass

SKIP_DIRS = {"node_modules", ".git", ".next", ".nuxt", ".svelte-kit", ".turbo", ".cache", "dist", "build", "out",
             "target", "coverage", "__pycache__", ".venv", "venv", "vendor", "Pods", "DerivedData", ".gradle"}
CODE_EXT = {".html", ".htm", ".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx", ".vue", ".svelte", ".astro", ".rs",
            ".py", ".swift", ".kt", ".dart", ".json", ".toml", ".yaml", ".yml", ".xml", ".plist", ".env", ".sql"}
MAX_READ = 1024 * 1024


def _load(name, filename):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(filename))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


PQ = _load("kosmos_pq_check", "pq_check.py")
PATTERNS = _load("kosmos_patterns", "patterns.py")  # secrets : mêmes formats que le hook mémoire et preprod_log
CODE_EXT |= PQ.EXTRA_EXT
# fichiers lus seulement pour les secrets (les règles de code n'y ont pas de sens : docs, config, autres langages)
SECRET_EXT = {".md", ".txt", ".sh", ".ps1", ".tf", ".tfvars", ".ini", ".cfg", ".conf", ".properties", ".go", ".php",
              ".rb", ".java", ".cs", ".env", ".yaml", ".yml", ".toml", ".json", ".xml"}
# clé=valeur sans guillemets reconnue dans ces fichiers de configuration (Dockerfile, .env.*, .ini…)
BARE_EXT = {".env", ".ini", ".cfg", ".conf", ".properties", ".sh", ".ps1", ".tfvars", ".yaml", ".yml", ".toml",
            ".dockerfile", ".makefile"}
NAMED = {"dockerfile": ".dockerfile", "containerfile": ".dockerfile", "makefile": ".makefile",
         "gnumakefile": ".makefile"}
WEB = ("vitrine", "dashboard", "backend")

# (id, titre, regex, extensions ou None, CWE, ASVS, correctif minimal)
RULES = [
    ("xss-sink", "Insertion de HTML brut (sink XSS)",
     r"\.innerHTML\s*=|\.outerHTML\s*=|dangerouslySetInnerHTML|v-html=|\{@html\s|set:html=|document\.write\(|insertAdjacentHTML\(",
     None, "CWE-79", "V1.2.3, V3.2.2 (4.0.3 : V5.3.3)", "Rendre en texte (textContent / interpolation échappée) ou assainir avec DOMPurify."),
    ("eval", "Exécution de code dynamique",
     r"\beval\s*\(|new\s+Function\s*\(|setTimeout\s*\(\s*[\"'`]", None, "CWE-95", "V1.3.2 (4.0.3 : V5.2.4)",
     "Supprimer eval/new Function ; parser les données (JSON.parse) au lieu de les exécuter."),
    ("sql-concat", "Requête SQL construite par concaténation",
     r"""(?i)(format!\s*\(\s*"[^"]*\b(select|insert|update|delete)\b|["'`]\s*(select|insert|update|delete)\b[^"'`]*["'`]\s*\+|`[^`]*\b(select|insert|update|delete)\b[^`]*\$\{)""",
     None, "CWE-89", "V1.2.4 (4.0.3 : V5.3.4)", "Requête paramétrée (sqlx::query!(..., $1) / .bind(), placeholders)."),
    ("cleartext-http", "URL en http:// (trafic en clair)",
     r"""["'`(]http://(?!localhost|127\.0\.0\.1|0\.0\.0\.0|\[::1\]|www\.w3\.org|schemas\.|ns\.adobe|purl\.org|xmlns)""",
     {".html", ".htm", ".js", ".mjs", ".jsx", ".ts", ".tsx", ".vue", ".svelte", ".astro", ".rs", ".swift", ".kt", ".dart"},
     "CWE-319", "V12.2.1 (4.0.3 : V9.1.1)", "Passer en https:// ; HSTS côté serveur."),
    ("token-localstorage", "Jeton d'authentification dans localStorage/sessionStorage",
     r"(?i)(local|session)Storage\.setItem\(\s*[\"'`][^\"'`]*(token|jwt|auth|session)", None, "CWE-922", "V14.3.3 (4.0.3 : V3.2.3)",
     "Garder la session dans un cookie HttpOnly; Secure; SameSite=Strict posé par le serveur."),
    ("js-cookie", "Cookie manipulé en JavaScript (pas HttpOnly)",
     r"document\.cookie\s*=", None, "CWE-1004", "V3.3.4 (4.0.3 : V3.4.2)", "Poser les cookies de session côté serveur avec HttpOnly."),
    ("weak-hash", "Hash faible pour un mot de passe",
     r"(?i)(md5|sha1|sha256)\s*\(.{0,40}pass|pass\w*.{0,40}(md5|sha1)\b", None, "CWE-916", "V11.4.2 (4.0.3 : V2.4.1)",
     "Argon2id (crate argon2 / bibliothèque équivalente) avec sel aléatoire."),
    ("weak-random", "Math.random pour un secret",
     r"Math\.random\(\).{0,60}\b(?:(?i:token|secret|password|passwd|otp|nonce|salt|session)\w*|(?i:id|uuid|code)"
     r"|\w+(?:Id|ID|_id|Token|Secret))\b|(?i:\w*(?:token|secret|otp|nonce))\s*=.{0,30}Math\.random",
     None, "CWE-338", "V11.5.1 (4.0.3 : V6.3.1)", "crypto.getRandomValues / crypto.randomUUID / rand::rngs::OsRng."),
    ("cors-wildcard", "CORS ouvert à toutes les origines",
     r"""(?i)Access-Control-Allow-Origin["']?\s*[:,]\s*["']\*|CorsLayer::(permissive|very_permissive)|allow_origin\(\s*Any|origin:\s*["']\*["']|cors\(\s*\)""",
     None, "CWE-942", "V3.4.2, V3.5.2 (4.0.3 : V14.5.3)", "Lister explicitement les origines autorisées."),
    ("jwt-long", "JWT à durée de vie longue",
     r"""(?i)expiresIn\s*[:=]\s*["']?(\d+\s*d|[3-9]\d*\s*h|\d{2,}\s*h|\d{6,})|exp.{0,20}days\(\s*\d""", None, "CWE-613", "V7.3.2 (4.0.3 : V3.3.2)",
     "Access token ≤ 15 min + refresh token en cookie HttpOnly avec rotation."),
    ("tauri-csp-null", "CSP désactivée dans Tauri", r'"csp"\s*:\s*null', {".json"}, "CWE-1021", "V3.4.3 (4.0.3 : V14.4.3)",
     "Définir app.security.csp (default-src 'self')."),
    ("tauri-global", "API Tauri exposée globalement", r'"withGlobalTauri"\s*:\s*true', {".json"}, "CWE-749", "V15.2.5 (4.0.3 : V1.14.6)",
     "withGlobalTauri: false ; importer @tauri-apps/api dans le bundle."),
    ("tauri-wide-perm", "Permission Tauri large (shell / fs global)",
     r'"(shell:allow-execute|shell:default|fs:default|fs:allow-.*-recursive|fs:scope-home|http:default)"', {".json"},
     "CWE-250", "V15.2.5 (4.0.3 : V1.14.6)", "Restreindre les capabilities aux commandes et chemins nécessaires."),
    ("electron-node", "Electron : Node ou isolation désactivée dans le renderer",
     r"nodeIntegration\s*:\s*true|contextIsolation\s*:\s*false|webSecurity\s*:\s*false|sandbox\s*:\s*false", None,
     "CWE-94", "V15.2.5 (4.0.3 : V14.2.1)", "nodeIntegration:false, contextIsolation:true, sandbox:true, preload minimal."),
    ("android-cleartext", "Android : trafic en clair autorisé", r'usesCleartextTraffic\s*=\s*"true"|cleartextTrafficPermitted="true"',
     {".xml"}, "CWE-319", "V12.2.1 (4.0.3 : V9.1.1)", "usesCleartextTraffic=\"false\" + Network Security Config."),
    ("android-debug", "Android : debuggable ou backup activés", r'android:(debuggable|allowBackup)\s*=\s*"true"', {".xml"},
     "CWE-489", "retiré de 5.0.0 (4.0.3 : V14.1.1)", "Désactiver en release."),
    ("ios-ats", "iOS : App Transport Security désactivé", r"NSAllowsArbitraryLoads</key>\s*<true", {".plist"},
     "CWE-319", "V12.2.1 (4.0.3 : V9.1.1)", "Retirer NSAllowsArbitraryLoads ; exceptions par domaine seulement."),
    ("supabase-service-key", "Clé service_role Supabase côté client",
     r"(?i)service_role|SUPABASE_SERVICE_ROLE", {".html", ".js", ".jsx", ".ts", ".tsx", ".vue", ".svelte", ".astro"},
     "CWE-798", "V13.3.1 (4.0.3 : V2.10.4)", "Ne jamais exposer service_role au navigateur ; anon key + RLS."),
]
RULES = [(i, t, re.compile(r), e, c, a, f) for i, t, r, e, c, a, f in RULES]

PLACEHOLDER_RE = PATTERNS.PLACEHOLDER_RE  # + liste exacte de valeurs factices (PATTERNS.FAKE_VALUES)


def walk(root):
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        # ni lien ni jonction Windows : rien n'est lu (ni écrit par migrate-pq) hors de la cible
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS
                             and not os.path.islink(os.path.join(dirpath, d))
                             and not PQ._is_junction(os.path.join(dirpath, d)))
        for name in sorted(filenames):
            yield Path(dirpath) / name


def read(path):
    try:
        with open(path, "rb") as f:
            return f.read(MAX_READ).decode("utf-8", errors="replace")
    except OSError:
        return ""


def mask(value):
    return value[:4] + "…" + f"({len(value)} car.)"


def finding(rule, title, rel, line, cwe, asvs, fix, status="candidate", evidence=""):
    return {"rule": rule, "title": title, "path": rel, "line": line, "status": status, "cwe": cwe, "asvs": asvs,
            "fix": fix, "evidence": evidence[:160]}


def search_line(rx, line):
    """Premier constat d'une ligne ; une ligne longue (JS minifié) est lue par fenêtres qui se chevauchent."""
    for start, chunk in PATTERNS.windows(line):
        m = rx.search(chunk)
        if m:
            return line.strip() if len(line) <= PATTERNS.WINDOW else \
                "…" + chunk[max(0, m.start() - 60): m.end() + 60].strip() + "…"
    return None


def secrets_in(rel, text, ext):
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        for key, value in PATTERNS.find_secrets(line, bare=ext in BARE_EXT):
            out.append(finding("hardcoded-secret", "Secret probable dans le code", rel, n, "CWE-798",
                               "V13.3.1 (4.0.3 : V2.10.4)",
                               "Déplacer dans une variable d'environnement ; révoquer et régénérer la valeur exposée.",
                               evidence=f"{key} = {mask(value)}"))
    return out


def scan_file(rel, text, ext):
    out = []
    lines = text.splitlines()
    for rid, title, rx, exts, cwe, asvs, fix in RULES:
        if exts and ext not in exts:
            continue
        for n, line in enumerate(lines, 1):
            evidence = search_line(rx, line)
            if evidence is not None:
                out.append(finding(rid, title, rel, n, cwe, asvs, fix, evidence=evidence))
    out += secrets_in(rel, text, ext)
    for rid, n, evidence in PQ.scan_text(rel, text, ext, Path(rel).name):
        title, cwe, asvs, fix = PQ.RULE_INFO[rid]
        out.append(finding(rid, title, rel, n, cwe, asvs, fix, evidence=evidence,
                           status="needs_validation" if rid in PQ.WATCH_RULES else "candidate"))
    return out


def file_ext(name):
    """Extension utile : `.env.local` → .env, `Dockerfile` / `prod.Dockerfile` → .dockerfile, `Makefile` → .makefile."""
    low = name.lower()
    if low.startswith(".env"):
        return ".env"
    for key, ext in NAMED.items():
        if low == key or low.startswith(key + ".") or low.endswith("." + key):
            return ext
    return Path(low).suffix


def trusted_files(root):
    """Fichiers intacts du kit (empreintes du verrou) et d'une copie de Kosmos identique à celle qui tourne : leurs
    exemples cités ont été revus, ils ne sont pas rescannés. Un fichier modifié reste scanné."""
    try:
        return _load("kosmos_security_kit", "security_kit.py").trusted_files(root)
    except (OSError, ValueError, SystemExit):
        return set()


def collect(root):
    """Liste des constats (candidate / needs_validation) sans rien afficher."""
    root = Path(root).resolve()
    findings, names, has_csp, has_html, tls_server = [], set(), False, False, False
    trusted = trusted_files(root)
    for p in walk(root):
        rel = p.relative_to(root).as_posix()
        if PQ.skipped(rel) or rel in trusted:  # sauvegardes de migrate-pq ; copies vérifiées (kit, Kosmos)
            continue
        names.add(p.name.lower())
        ext = file_ext(p.name)
        if p.name.startswith(".env") and p.name not in (".env.example", ".env.sample", ".env.template"):
            findings.append(finding("env-file", "Fichier .env réel présent", rel, 0, "CWE-538", "V13.4.6 (4.0.3 : V14.3.3)",
                                    "Ne jamais committer .env : l'ajouter au .gitignore, fournir .env.example sans valeurs."))
        if p.name == ".env.example":  # modèle sans valeurs, par convention
            continue
        if ext not in CODE_EXT:
            if ext in SECRET_EXT or ext in BARE_EXT:
                findings += secrets_in(rel, read(p), ext)
            continue
        text = read(p)
        if ext in (".html", ".htm") and re.search(r"<(html|body)\b", text, re.I):
            has_html = True
        if re.search(r"Content-Security-Policy|\"csp\"\s*:|contentSecurityPolicy|csp\s*:\s*\{", text):
            has_csp = True
        tls_server = tls_server or PQ.is_tls_server(text)
        findings += scan_file(rel, text, ext)
    if "package.json" in names and not names & {"package-lock.json", "pnpm-lock.yaml", "yarn.lock", "bun.lockb", "bun.lock"}:
        findings.append(finding("no-lockfile", "package.json sans lockfile", "package.json", 0, "CWE-1104", "V15.1.2 (4.0.3 : V14.2.4)",
                                "Committer le lockfile ; npm ci en CI ; npm audit / Dependabot."))
    if "cargo.toml" in names and "cargo.lock" not in names:
        findings.append(finding("no-lockfile", "Cargo.toml sans Cargo.lock", "Cargo.toml", 0, "CWE-1104", "V15.1.2 (4.0.3 : V14.2.4)",
                                "Committer Cargo.lock pour un binaire ; cargo audit en CI."))
    if has_html and not has_csp:
        findings.append(finding("csp-unknown", "Aucune CSP visible dans le code", ".", 0, "CWE-1021", "V3.4.3 (4.0.3 : V14.4.3)",
                                "Définir une CSP stricte (en-tête serveur ou meta) ; vérifier sur le déploiement réel.",
                                status="needs_validation"))
    findings.append(finding("deploy-headers", "HTTPS, HSTS et en-têtes de sécurité non vérifiables depuis le code", ".", 0,
                            "CWE-693", "V3.4 (4.0.3 : V14.4)", "Contrôler sur l'environnement déployé (curl -I) : HSTS, CSP, "
                            "X-Content-Type-Options, frame-ancestors, Referrer-Policy.", status="needs_validation"))
    if tls_server:
        title, cwe, asvs, fix = PQ.DEPLOY_INFO
        findings.append(finding("pq-deploy", title, ".", 0, cwe, asvs, fix, status="needs_validation"))
    return findings


def is_pq(rule):
    return (rule.startswith(("pq-", "crypto-")) and rule not in ("pq-deploy", *PQ.WATCH_RULES)
            or rule == "argon2-low-memory")


def scan(root, as_json, out_path):
    root = Path(root).resolve()
    if not root.is_dir():
        sys.exit(f"Dossier introuvable : {root}")
    findings = collect(root)
    report = {"root": str(root), "findings": findings,
              "note": "candidate = motif à vérifier ; needs_validation = dépend du déploiement. Aucune sévérité ici."}
    if out_path:
        Path(out_path).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if as_json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    cand = [f for f in findings if f["status"] == "candidate"]
    print(f"{len(cand)} candidat(s), {len(findings) - len(cand)} à valider au déploiement — {root}")
    by_rule = {}
    for f in findings:
        by_rule.setdefault((f["rule"], f["title"], f["cwe"], f["status"]), []).append(f)
    for (rid, title, cwe, status), items in sorted(by_rule.items(), key=lambda kv: kv[0][3]):
        print(f"\n[{status}] {title} ({cwe}) — {len(items)}")
        for f in items[:8]:
            loc = f"{f['path']}:{f['line']}" if f["line"] else f["path"]
            print(f"  - {loc}  {f['evidence']}")
        if len(items) > 8:
            print(f"  … +{len(items) - 8}")
        print(f"  → {items[0]['fix']}")
    if any(is_pq(f["rule"]) for f in findings):
        print()
        print(PQ.MIGRATE_HINT.replace("<cible>", str(root)))
    if out_path:
        print(f"\n→ {out_path}")
    return 0


# --------------------------------------------------------------------------- exigences

ASVS_NOTE = ("Identifiants OWASP ASVS 5.0.0 (mai 2025) ; l'ancien noté entre parenthèses, ex. (4.0.3 : V2.4.1) (table "
             "officielle du dépôt OWASP/ASVS, tag v5.0.0). « non vérifié » : pas de correspondance certaine.")

# Exigences propres à chaque intention. Ce que le socle couvre (plus bas) n'est pas répété ici.
BASE = {
    "vitrine": [
        "CSP qui liste les images et polices servies (même domaine ou CDN nommé), sans `unsafe-inline` "
        "(nonces ou empreintes) — ASVS V3.4.3 (4.0.3 : V14.4.3)",
        "Formulaires : honeypot anti-spam, cookies `SameSite` — ASVS V2.4.1 (4.0.3 : V11.1.4)",
    ],
    "dashboard": [
        "Rotation de l'identifiant de session à la connexion — ASVS V7.2.4 (4.0.3 : V3.2.1)",
        "Verrouillage progressif du compte après des échecs de connexion — ASVS V6.3.1 (4.0.3 : V2.2.1)",
        "Jeton CSRF sur toute requête d'écriture — ASVS V3.5.1 (4.0.3 : V4.2.2)",
        "Supabase si choisi : RLS activé sur toutes les tables exposées, clé service_role jamais côté client "
        "— ASVS V8.3.1 (4.0.3 : V4.1.1)",
    ],
    "backend": [
        "Taille maximale des corps de requête ; validation avec la crate `validator` — ASVS V2.2.1",
        "JWT ≤ 15 min + refresh token en cookie HttpOnly avec rotation, ou sessions serveur — ASVS 5.0.0 non "
        "vérifié (4.0.3 : V3.5)",
        "CORS : liste explicite d'origines — ASVS V3.4.2, V3.5.2 (4.0.3 : V14.5.3)",
        "Erreurs génériques côté client, détails seulement dans les logs serveur — ASVS V16.5.1 (4.0.3 : V7.4.1)",
    ],
    "desktop": [
        "Tauri 2 : capabilities minimales (allowlist par commande et par chemin) — ASVS 5.0.0 non vérifié "
        "(4.0.3 : V1.4)",
        "CSP définie dans `tauri.conf.json`, `withGlobalTauri: false` — ASVS V3.4.3 (4.0.3 : V14.4.3)",
        "Aucun Node dans le renderer ; valider les arguments de chaque `#[tauri::command]` — ASVS V2.2.1",
        "Secrets dans le trousseau OS (crate `keyring`), SQLite local sans secret en clair — ASVS V13.3.1 "
        "(4.0.3 : V2.10.4)",
        "Updater signé + signature de code (Windows) et notarisation (macOS) — ASVS V15.2.4 (4.0.3 : V10.3.2)",
    ],
    "ios": [
        "App Transport Security actif (pas de `NSAllowsArbitraryLoads`) — ASVS V12.2.1 (4.0.3 : V9.1.1)",
        "Secrets et jetons dans le Keychain — ASVS V13.3.1 (4.0.3 : V2.10.4)",
        "LocalAuthentication (Face ID / Touch ID) pour les actions sensibles — ASVS V6.5 (4.0.3 : V2.8)",
        "Certificate pinning vers l'API — ASVS V12.3.4 (4.0.3 : V9.2.1)",
    ],
    "android": [
        "`usesCleartextTraffic=\"false\"` + Network Security Config + certificate pinning — ASVS V12.2.1 "
        "(4.0.3 : V9.1.1)",
        "Secrets dans Android Keystore, BiometricPrompt pour les actions sensibles — ASVS V13.3.1 (4.0.3 : V2.10.4)",
        "R8/ProGuard ; `debuggable` et `allowBackup` à false en release — ASVS : retiré de 5.0.0 (4.0.3 : V14.1.3)",
    ],
}
# Vitrine sans backend repéré (pas de socle) : ce que le socle couvrirait reste ici.
VITRINE_NO_SOCLE = [
    "HTTPS forcé + HSTS (`max-age=31536000; includeSubDomains`) — ASVS V3.4.1, V12.2.1 (4.0.3 : V9.1.1)",
    "En-têtes : `frame-ancestors 'none'`, `X-Content-Type-Options: nosniff`, `Referrer-Policy` — ASVS V3.4.3, "
    "V3.4.4, V3.4.5 (4.0.3 : V14.4)",
    "Aucun HTML non échappé (`set:html` / `innerHTML` interdits sur du contenu externe) — ASVS V1.2.1, V3.2.2 "
    "(4.0.3 : V5.3.3)",
    "Formulaires : validation serveur (liste blanche, types, tailles) et rate limit — ASVS V2.2.1, V2.4.1",
]
NO_BACKEND = "non vérifié : aucun backend repéré"
FROM_DESIGN = {
    "auth": "Écran de connexion détecté → anti brute-force, message d'erreur identique pour email inconnu / mauvais mot de passe",
    "signup": "Inscription détectée → vérification d'email, politique de mot de passe, anti-bot — ASVS V6.2 (4.0.3 : V2.1)",
    "mfa": "Écran MFA détecté → codes TOTP à usage unique, codes de récupération hachés",
    "uploads": "Upload détecté → type MIME vérifié côté serveur, taille max, stockage hors webroot, nom de fichier régénéré",
    "payments": "Paiement détecté → jamais de numéro de carte sur nos serveurs (Stripe Elements / Checkout), webhooks signés",
}

# Post-quantique et famille « crypto » : liste à appliquer (pas des conseils). Faits datés :
# references/post-quantique.md. Les points marqués `socle` sont repris par le socle de sécurité quand il est
# présent (backend) : ils n'apparaissent alors qu'une fois.
PQ_REQUIREMENTS = [
    (None, "TLS : échange de clés hybride `X25519MLKEM768` (rustls 0.23 + `aws-lc-rs` avec `prefer-post-quantum`, "
           "OpenSSL ≥ 3.5, nginx `ssl_ecdh_curve X25519MLKEM768:X25519`) ; option « PQ strict » : n'autoriser que ce "
           "groupe sur les liens internes — ASVS V12.1.2 (4.0.3 : V9.1.2)"),
    ("socle", "TLS 1.3 seul, y compris côté public (le post-quantique n'existe qu'en TLS 1.3) ; TLS 1.2 seulement sur "
              "choix explicite `--compat-tls12`, noté dans le rapport — ASVS V12.1.1 (4.0.3 : V9.1.3)"),
    (None, "Données au repos : AEAD symétrique 256 bits (XChaCha20-Poly1305 / AES-256-GCM), octet de version, clé "
           "maîtresse hors base (enveloppe KMS / TPM / HSM), données existantes migrées — ASVS V11.3.2, V11.3.3 "
           "(4.0.3 : V6.2.2)"),
    (None, "Mises à jour : double signature Ed25519 + ML-DSA-65 (FIPS 204), les deux exigées — ASVS V11.6.1 "
           "(4.0.3 : V6.2.2)"),
    (None, "PKI privée en ML-DSA (P-384 / RSA-3072 en attendant) ; aucune clé d'autorité P-256 avant le 15 mars 2027 "
           "(Chrome, billet du 3 déc. 2026) ; autorité ≤ 365 jours, certificats de service ≤ 24 h renouvelés "
           "automatiquement, rotation écrite — ASVS V11.6.1 (4.0.3 : V6.2.2)"),
    (None, "Certificats publics (feuille) : 90 jours au plus en attendant 47 jours, renouvelés automatiquement ; "
           "rotation des clés écrite et datée — ASVS V11.1.1"),
    (None, "RSA : 3072 bits au moins en attendant ML-DSA (RSA-2048 seulement en dernier recours, imposé par un pair "
           "et noté) ; jamais de chiffrement RSA PKCS#1 v1.5 ni RSA brut (ML-KEM hybride, ou AEAD si le même "
           "programme chiffre et déchiffre) — ASVS V11.2.3, V11.3.1"),
    (None, "JWT émis par l'application : sessions serveur ou jetons opaques aléatoires de 256 bits ; sinon RS384 "
           "(clé ≥ 3072 bits) ou ES384 en attendant ML-DSA ; jamais RS256, ES256 ni EdDSA — ASVS V9.1.2"),
    (None, "Certificats en arbre de Merkle (MTC, `draft-ietf-plants-merkle-tree-certs`) et ML-DSA : adoptés dès que "
           "l'autorité et les navigateurs les proposent (`migrate-pq` au passage suivant)"),
    (None, "Agilité : tout format chiffré ou signé porte un identifiant de version, pour changer d'algorithme sans "
           "casser l'existant — ASVS V11.2.2"),
    (None, "Rotation de tous les secrets qui ont circulé avant la migration (« récolter maintenant, déchiffrer plus "
           "tard »)"),
    (None, "Journal : groupe d'échange de clés de chaque connexion ; alerte si un lien interne négocie sans MLKEM"),
    ("socle", "Mots de passe : Argon2id avec au moins 64 Mio (65536 Kio) — ASVS V11.4.2 (4.0.3 : V2.4.1)"),
    ("socle", "SSH : OpenSSH ≥ 10.6, échange `mlkem768x25519-sha256`, clés `ssh-mldsa44-ed25519`"),
    (None, "Bibliothèques post-quantiques éprouvées et en temps constant (attaque par mesure de temps « KyberSlash » "
           "sur des implémentations de Kyber, 2024), toujours en hybride avec le classique, version courante + "
           "`cargo audit` / `npm audit`, choix noté dans `decisions.md`"),
    (None, "Mode verrouillage : sceller les clés, geler les déploiements, révoquer (jamais effacer), seuils "
           "réglables, déverrouillage par clé physique WebAuthn, voire deux personnes"),
    (None, "Leurres (honeytokens) qui déclenchent l'alerte"),
    ("socle", "Sessions courtes + nouvelle vérification avant toute action sensible — ASVS 5.0.0 non vérifié "
              "(4.0.3 : V3.3)"),
    ("socle", "Sauvegardes chiffrées hors ligne, restauration testée"),
]
PQ_WATCH = [
    "JWT imposés par un tiers (ex. RS256 de GitHub)",
    "Algorithmes des clés WebAuthn des utilisateurs",
    "Certificats publics : date à laquelle les autorités émettront ML-DSA ou MTC (la règle `pq-ca-p256` reste active)",
]

# Socle de sécurité appliqué par défaut (intention backend, ajoutée d'office à vitrine et dashboard) : une liste
# d'exécution, pas des conseils. (id, texte, ASVS, dépend du déploiement ?, test d'acceptation).
DEPLOY_MARK = "dépend du déploiement (`needs_validation`) : à vérifier sur l'environnement déployé, jamais coché sans preuve"
SOCLE = [
    ("Authentification", [
        ("auth-mfa", "MFA : TOTP et clé de sécurité WebAuthn, obligatoire pour les comptes admin",
         "V6.3.3, V6.5 (4.0.3 : V2.8)", False,
         "un admin sans second facteur est refusé ; un code TOTP ne sert qu'une fois"),
        ("auth-mots-de-passe", "Mots de passe : 12 caractères au moins (15 conseillés), 64 acceptés ; refus des mots "
         "de passe connus dans des fuites (liste locale ; API à k-anonymat seulement avec l'accord de "
         "l'utilisateur, car c'est un appel à un tiers) ; Argon2id avec au moins 64 Mio (65536 Kio)",
         "V6.2.1, V6.2.9, V6.2.12 (4.0.3 : V2.1.1, V2.1.7), V11.4.2 (4.0.3 : V2.4.1)", False,
         "un mot de passe de la liste locale est refusé ; le hachage stocké porte m=65536"),
        ("auth-moindre-privilege", "Moindre privilège pour les utilisateurs, les rôles et les comptes de service "
         "(base de données, files, stockage)", "V8.2.1, V13.2.2, V13.3.2", False,
         "un compte de chaque rôle est refusé hors de ses droits ; le compte de service n'a que les droits listés"),
        ("auth-sessions", "Cookies `HttpOnly; Secure; SameSite` (préfixe `__Host-`), sessions courtes, révocation "
         "des jetons à la déconnexion et sur compromission (compte désactivé, mot de passe changé)",
         "V3.3.1, V3.3.2, V3.3.4 (4.0.3 : V3.4.1–3), V7.3.1, V7.3.2, V7.4.1 (4.0.3 : V3.3.1), V7.4.2", False,
         "après déconnexion, l'ancien jeton est refusé ; le cookie porte les trois attributs"),
    ]),
    ("Données", [
        ("donnees-transit", "En transit : TLS 1.3 seul + HSTS (`max-age` d'un an au moins, `includeSubDomains`) ; "
         "pas « TLS 1.2 et plus » : le post-quantique n'existe qu'en TLS 1.3 (TLS 1.2 seulement par choix explicite "
         "`--compat-tls12`, noté)", "V12.1.1 (4.0.3 : V9.1.3), V12.2.1 (4.0.3 : V9.1.1), V3.4.1", False,
         "un client TLS 1.2 est refusé ; la réponse porte l'en-tête HSTS"),
        ("donnees-repos", "Au repos : AEAD 256 bits (XChaCha20-Poly1305 / AES-256-GCM) pour les données sensibles, "
         "les sauvegardes et les fichiers, clé hors de la base", "V11.3.2, V11.3.3, V14.2.4", False,
         "une donnée sensible lue directement en base est illisible ; déchiffrement testé"),
        ("donnees-secrets", "Secrets jamais dans le code ni dans Git : gestionnaire de secrets ou variables "
         "d'environnement, `.env.example` sans valeur", "V13.3.1 (4.0.3 : V2.10.4)", False,
         "`security_check.py scan` ne trouve aucun secret ; `.env` est dans `.gitignore`"),
        ("donnees-minimisation", "Minimisation : ne collecter et ne renvoyer que les données nécessaires",
         "V14.2.6", False, "chaque réponse d'API ne renvoie que les champs listés"),
    ]),
    ("Code et API", [
        ("api-validation", "Validation serveur de toutes les entrées (liste blanche, types, tailles)",
         "V2.2.1, V2.2.2", False, "une entrée hors format est refusée (400) côté serveur"),
        ("api-requetes", "Requêtes paramétrées uniquement (SQLx `query!` / `bind`)", "V1.2.4 (4.0.3 : V5.3.4)", False,
         "`security_check.py scan` ne trouve aucune requête concaténée"),
        ("api-sorties", "Encodage des sorties selon le contexte (HTML, attribut, JS, URL)",
         "V1.2.1, V1.2.3, V3.2.2 (4.0.3 : V5.3.3)", False, "une donnée `<script>` revient affichée en texte"),
        ("api-entetes", "En-têtes posés par l'application : CSP (`frame-ancestors 'none'`), "
         "`X-Content-Type-Options: nosniff`, `Referrer-Policy`", "V3.4.3, V3.4.6, V3.4.4, V3.4.5 (4.0.3 : V14.4)",
         False, "un test d'intégration lit les quatre en-têtes sur une réponse"),
        ("api-authentification", "Authentification de chaque appel d'API (aucune route ouverte par oubli)",
         "V7.2.1, V8.3.1", False, "chaque route protégée répond 401 sans jeton (test généré depuis la liste des routes)"),
        ("api-idor", "Contrôle d'accès objet par objet (IDOR) : chaque requête vérifie le propriétaire",
         "V8.2.2 (4.0.3 : V4.2.1)", False, "l'utilisateur A ne lit ni ne modifie un objet de B (403 / 404)"),
        ("api-rate-limit", "Rate limiting par IP et par compte (tower-governor)", "V2.4.1, V6.3.1 (4.0.3 : V2.2.1)",
         False, "6 échecs de connexion d'affilée → 429"),
    ]),
    ("Chaîne et infrastructure", [
        ("chaine-sca", "Analyse des dépendances (SCA) : `cargo audit`, `npm audit`, osv-scanner en CI",
         "V15.1.1, V15.2.1 (4.0.3 : V14.2.1), V15.1.2 (4.0.3 : V14.2.4)", False,
         "la CI échoue sur une faille connue (essai avec une version vulnérable)"),
        ("chaine-sast-dast", "SAST et DAST dans la CI", "", False,
         "la CI lance les deux et échoue sur un constat ouvert"),
        ("chaine-waf", "WAF, anti-bot et anti-DDoS devant toute exposition publique", "", True,
         "règle du WAF déclenchée par une requête de test sur le déploiement"),
        ("chaine-segmentation", "Segmentation réseau : base de données et services internes injoignables depuis "
         "Internet", "", True, "connexion directe à la base depuis l'extérieur refusée"),
        ("chaine-deploiement", "En-têtes, HSTS et TLS 1.3 réellement servis (`curl -I`, `openssl s_client`)", "",
         True, "sortie des commandes sur l'hôte déployé"),
    ]),
    ("Journalisation", [
        ("journal-audit", "Journal d'audit : connexions, échecs, changements de droits, accès sensibles ; sans "
         "secret ni jeton en clair", "V16.3.1, V16.3.2, V16.2.5 (4.0.3 : V7.1.1, V7.2.1)", False,
         "un échec de connexion est journalisé ; aucun mot de passe ni jeton dans le journal"),
        ("journal-integrite", "Journal d'audit signé ou chaîné, exporté hors du serveur vers des journaux "
         "centralisés", "V16.4.2, V16.4.3", False,
         "une ligne modifiée casse la chaîne (test) ; l'export arrive sur le système central"),
        ("journal-alertes", "Alertes sur les comportements anormaux, reliées au mode verrouillage (point "
         "`verrouillage` de `docs/security/migration-pq.md`)", "V16.3.3", False,
         "une rafale d'échecs déclenche l'alerte et, si réglé, le verrouillage"),
    ]),
    ("Exploitation et conformité", [
        ("expl-sauvegardes", "Sauvegardes chiffrées (AEAD 256 bits), isolées et hors ligne, restauration testée à "
         "intervalles fixes (date de la dernière restauration notée)", "", True,
         "restauration complète réussie sur une machine vierge, datée"),
        ("expl-incident", "Plan de réponse à incident : contacts, étapes, délais d'annonce (RGPD : 72 h à "
         "l'autorité (art. 33) ; nLPD : au PFPDT dans les meilleurs délais (art. 24))",
         "", False, "le plan existe dans `docs/security/` et un exercice à blanc est noté"),
        ("expl-registre", "Registre des traitements, durée de conservation de chaque donnée, nLPD (Suisse) et RGPD",
         "V14.1.1, V14.2.7", False, "chaque donnée collectée figure au registre avec sa durée ; la purge est testée"),
        ("expl-ssh", "Pare-feu et SSH durcis : clés seulement, pas de connexion root, échange "
         "`mlkem768x25519-sha256` et clés `ssh-mldsa44-ed25519` quand OpenSSH ≥ 10.6", "", True,
         "`ssh -o PasswordAuthentication=yes` et la connexion root sont refusés sur l'hôte"),
    ]),
]


SOCLE_ITEM_RE = re.compile(r"^- \[[xX]\] \*\*([a-z0-9][a-z0-9-]*)\*\*")


def ticked_socle(text):
    """Points du socle déjà cochés dans un fichier existant : id → bloc (avec sa preuve), gardés tels quels."""
    out, cur = {}, None
    body = text.split("## Socle de sécurité", 1)[1].split("\n## ", 1)[0] if "## Socle de sécurité" in text else ""
    for line in body.splitlines():
        m = SOCLE_ITEM_RE.match(line)
        if m:
            cur = m.group(1)
            out[cur] = [line]
        elif cur and line.startswith("  "):
            out[cur].append(line)
        else:
            cur = None
    return {k: "\n".join(v) for k, v in out.items()}


def render_socle(previous=None):
    previous = previous or {}
    lines = ["## Socle de sécurité — liste d'exécution (appliqué par défaut)", "",
             "Ce n'est pas une liste de conseils : l'agent **implémente** chaque point, le **teste** et le **coche avec "
             "la preuve** (commande de test et résultat) ; c'est la **première tâche backend**, permise seulement quand "
             "tous les ❌ restants sont des ❌ « socle ». "
             "`foundations` met ❌ tant qu'un point reste ouvert. Un point qui ne s'applique pas est coché avec "
             "« sans objet : <raison> » comme preuve. Les points qui dépendent du déploiement restent "
             "`needs_validation` : jamais ❌, jamais ✅ sans preuve prise sur l'environnement déployé.", ""]
    for title, items in SOCLE:
        lines += [f"### {title}", ""]
        for iid, text, asvs, deploy, test in items:
            if iid in previous:                       # coché avec sa preuve : jamais réécrit
                lines.append(previous[iid])
                continue
            ref = f" — ASVS {asvs}" if asvs else ""
            lines.append(f"- [ ] **{iid}** — {text}{ref}" + (f" ({DEPLOY_MARK})" if deploy else ""))
            lines += [f"  - Test d'acceptation : {test}",
                      "  - Preuve (commande de test et résultat) : à remplir par l'agent"]
        lines.append("")
    return lines


def pq_section(socle=False):
    items = [text for tag, text in PQ_REQUIREMENTS if not (socle and tag == "socle")]
    return (["## Post-quantique et cryptographie — appliqué par défaut", "",
             "Liste **à appliquer**, pas des conseils : `security_check.py migrate-pq <cible>` fait les réécritures "
             "sûres (sauvegarde d'abord), puis l'agent exécute dans la foulée la liste d'exécution de "
             "`docs/security/migration-pq.md`, teste et coche chaque point avec la preuve. Guide : "
             "`references/post-quantique.md`."
             + (" TLS 1.3 seul, hachage des mots de passe, SSH, sessions et sauvegardes : voir le socle." if socle
                else ""), ""]
            + [f"- [ ] {r}" for r in items]
            + ["", "À surveiller, hors de contrôle (seul cas « suivi ») :", ""] + [f"- {w}" for w in PQ_WATCH]
            + ["", "Limite : **aucune riposte contre l'attaquant** (illégal, en Suisse comme ailleurs) ; on détecte, "
               "on verrouille, on révoque, on alerte.", ""])


def project_root(folder, out_path):
    """Dossier du projet : `--folder`, sinon déduit de `--out <cible>/docs/security/…` ; None si inconnu."""
    if folder:
        return Path(folder)
    if out_path:
        out = Path(out_path).resolve()
        if out.parent.name == "security" and out.parent.parent.name == "docs":
            return out.parent.parent.parent
    return None


def requirements(intents, inventory, out_path, folder=None):
    intents = [i.strip() for i in intents.split(",") if i.strip()]
    unknown = [i for i in intents if i not in BASE]
    if unknown:
        sys.exit(f"Intention inconnue : {', '.join(unknown)} (choix : {', '.join(BASE)})")
    contract = {}
    if inventory:
        contract = json.loads(Path(inventory).read_text(encoding="utf-8")).get("backend_contract", {})
    no_backend = None
    if "dashboard" in intents and "backend" not in intents:
        intents.append("backend")
    elif "vitrine" in intents and "backend" not in intents:
        root = project_root(folder, out_path)
        if contract.get("endpoints") or (root and root.is_dir() and PQ.has_backend(root, walk)):
            intents.append("backend")
        else:                                    # jamais « sans objet » d'office : ce qui n'est pas mesuré
            no_backend = (f"Socle de sécurité : {NO_BACKEND} "
                          + (f"dans `{root.name}/`" if root and root.is_dir() else "(aucun dossier de projet indiqué)")
                          + " ; relancer avec `--folder <cible>` ou l'intention `backend` dès qu'un backend existe.")
    socle = "backend" in intents
    lines = ["# Exigences de sécurité", "",
             f"Intentions : {', '.join(intents)}. Source : `references/stacks.md` + écrans du design.", "",
             ASVS_NOTE, ""] + ([no_backend, ""] if no_backend else [])
    if socle:
        old = Path(out_path).read_text(encoding="utf-8") if out_path and Path(out_path).is_file() else ""
        lines += render_socle(ticked_socle(old))
    for i in intents:
        extra = VITRINE_NO_SOCLE if i == "vitrine" and not socle else []
        lines += [f"## {i}", ""] + [f"- [ ] {r}" for r in BASE[i] + extra] + [""]
    if any(i in ("backend", "desktop") for i in intents):
        lines += pq_section(socle)
    derived = [FROM_DESIGN[k] for k in FROM_DESIGN if contract.get(k)]
    if contract.get("roles"):
        derived.append(f"Rôles {', '.join(contract['roles'])} → matrice d'autorisations par endpoint, testée")
    if derived:
        lines += ["## Exigences issues du design", ""] + [f"- [ ] {d}" for d in derived] + [""]
    if contract.get("endpoints"):
        lines += ["## Endpoints à protéger", "", "| Endpoint | Auth | Rôle | Validation | Rate limit |", "|---|---|---|---|---|"]
        for e in contract["endpoints"]:
            public = "/auth/login" in e or "/auth/register" in e
            lines.append(f"| `{e}` | {'non' if public else 'oui'} | {'public' if public else 'à définir'} | oui | "
                         f"{'strict' if public else 'standard'} |")
        lines.append("")
    lines += ["## Contrôle", "", "- [ ] `python $SKILL/scripts/security_check.py scan <projet>` sans candidat ouvert",
              "- [ ] Audit `security-audit` (Cloudflare) en mode guidance avant la mise en production",
              "- [ ] `security_check.py migrate-pq <cible>` : « rien à migrer » et liste d'exécution cochée", ""]
    lines.insert(len(lines) - 1, "- [ ] `security_check.py foundations <cible>` : plus aucun ❌ « socle » "
                                 "(fichier attendu : `docs/security/exigences.md`)" if socle
                 else "- [ ] En-têtes vérifiés sur l'environnement déployé")
    text = "\n".join(lines)
    if out_path:
        Path(out_path).parent.mkdir(parents=True, exist_ok=True)
        Path(out_path).write_text(text, encoding="utf-8")
        print(f"→ {out_path}")
    else:
        print(text)
    return 0


def load_foundations():
    import importlib.util
    spec = importlib.util.spec_from_file_location("d2d_foundations", Path(__file__).with_name("foundations.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def skill_version():
    skill = Path(__file__).resolve().parent.parent
    for f in (skill / ".version", skill / "package.json"):
        if f.is_file():
            text = f.read_text(encoding="utf-8")
            return "v" + (json.loads(text).get("version", "?") if f.suffix == ".json" else text.strip())
    return "v?"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("scan")
    a.add_argument("folder")
    a.add_argument("--json", action="store_true")
    a.add_argument("--out")
    f = sub.add_parser("foundations", help="contrôle des fondations → docs/security/fondations.md")
    f.add_argument("folder")
    f.add_argument("--out")
    f.add_argument("--strict", action="store_true", help="code 1 s'il reste un ❌")
    f.add_argument("--run-audits", action="store_true",
                   help="lancer npm/cargo audit, osv-scanner, gitleaks/trufflehog (accord utilisateur)")
    f.add_argument("--online", action="store_true",
                   help="vérifier failles, versions stables et support en ligne (OSV.dev, registres, endoflife.date)")
    f.add_argument("--json", action="store_true")
    f.add_argument("--registry", help="registre npm pour `npm audit` (défaut : https://registry.npmjs.org ; le "
                                      ".npmrc du projet analysé est ignoré)")
    f.add_argument("--write", action="store_true",
                   help="écrire le rapport même dans un export de design (déconseillé : la source "
                        "n'est jamais modifiée par défaut)")
    d = sub.add_parser("deps", help="failles connues, versions stables et support des dépendances → dependances.md")
    d.add_argument("folder")
    d.add_argument("--out")
    d.add_argument("--online", action="store_true", help="envoie seulement des noms et versions de paquets publics")
    d.add_argument("--strict", action="store_true", help="code 1 s'il reste un ❌")
    d.add_argument("--json", action="store_true")
    d.add_argument("--write", action="store_true",
                   help="écrire le rapport même dans un export de design (déconseillé)")
    m = sub.add_parser("migrate-pq", help="migration post-quantique appliquée par défaut → docs/security/migration-pq.md")
    m.add_argument("folder")
    m.add_argument("--dry-run", action="store_true", help="aperçu seulement : rien n'est écrit")
    m.add_argument("--compat-tls12", action="store_true",
                   help="garder TLS 1.2 (choix explicite, noté dans le rapport)")
    m.add_argument("--json", action="store_true")
    b = sub.add_parser("requirements")
    b.add_argument("--intent", required=True)
    b.add_argument("--inventory")
    b.add_argument("--out")
    b.add_argument("--folder", help="dossier du projet (backend repéré ?) ; déduit de --out <cible>/docs/security/")
    args = ap.parse_args()
    if args.cmd == "scan":
        return scan(args.folder, args.json, args.out)
    if args.cmd == "foundations":
        return load_foundations().run(args.folder, args.out, args.strict, args.run_audits, args.json, collect,
                                      skill_version(), args.online, force_write=args.write,
                                      registry=check_registry(args.registry))
    if args.cmd == "deps":
        return load_foundations().run_deps(args.folder, args.out, args.online, args.json, args.strict,
                                           skill_version(), force_write=args.write)
    if args.cmd == "migrate-pq":
        return migrate_pq(args.folder, args.dry_run, args.compat_tls12, args.json)
    return requirements(args.intent, args.inventory, args.out, args.folder)


def check_registry(url):
    if url and not re.match(r"^https://[\w.-]+(?::\d+)?(?:/[\w./-]*)?$", url):
        sys.exit(f"--registry : URL https attendue (reçu « {url} »)")
    return url


def migrate_pq(folder, dry_run, compat, as_json):
    fnd = load_foundations()
    code, res = PQ.migrate(folder, {"dry_run": dry_run, "compat": compat}, walk, CODE_EXT,
                           fnd.looks_like_design_export, skill_version())
    if as_json:
        print(PQ.as_json(res))
    else:
        PQ.print_result(code, res)
    return code


if __name__ == "__main__":
    sys.exit(main())

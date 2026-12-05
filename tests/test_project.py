#!/usr/bin/env python3
"""Tests : détection du projet (intention, écrans, contrat), skills compagnes et base de sécurité. Stdlib uniquement.

    python tests/test_project.py
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
DETECT = SKILL / "scripts" / "detect_project.py"
SECURITY = SKILL / "scripts" / "security_check.py"
SCAFFOLD = SKILL / "scripts" / "scaffold_memory.py"
PY = sys.executable

LOGIN = ('<html><head><title>Connexion Admin</title></head><body><form>'
         '<input type="email" name="email"><input type="password" name="password"></form></body></html>\n')
DASHBOARD = ('<html><body><aside class="sidebar"></aside><h1>Clients</h1><table><tr><th>Nom</th>'
             '<th>Email</th><th>Statut</th></tr></table><script>const mockClients = [{}];</script></body></html>\n')
# Secret factice assemblé à l'exécution : ce fichier ne contient aucune valeur littérale détectable.
FAKE_SECRET = "AbCd" + "Ef1234567890XYZ"
APP_JS = "\n".join([
    "el.innerHTML = data;",
    'localStorage.setItem("token", t);',
    'const q = "SELECT * FROM users WHERE id=" + id;',
    f'const api_key = "{FAKE_SECRET}";',
    'fetch("http://api.example.org/x");',
    "const k = process.env.API_KEY;",
]) + "\n"


def run(args):
    return subprocess.run([PY, "-I", *map(str, args)], capture_output=True, text=True,
                          encoding="utf-8", timeout=120)


class ProjectTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.src = self.tmp / "design"
        (self.src / "demos").mkdir(parents=True)
        (self.src / "login.html").write_text(LOGIN, encoding="utf-8")
        (self.src / "demos" / "dashboard.html").write_text(DASHBOARD, encoding="utf-8")
        (self.src / "app.js").write_text(APP_JS, encoding="utf-8")
        self.inv = self.tmp / "design-inventory.json"

    def tearDown(self):
        self._tmp.cleanup()

    def scan(self):
        r = run([DETECT, "scan", self.src, "--out", self.inv])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return json.loads(self.inv.read_text(encoding="utf-8"))

    # ---- detect_project.py scan

    def test_intent_is_dashboard_with_backend(self):
        intent = self.scan()["intent"]
        self.assertEqual(intent["primary"], "dashboard")
        self.assertIn("backend", intent["secondary"])
        self.assertFalse(intent["ambiguous"])
        self.assertTrue(intent["questions"])

    def test_existing_screens_are_inventoried(self):
        screens = {s["path"]: s for s in self.scan()["screens"]}
        login = screens["login.html"]
        self.assertEqual(login["kind"], "page")
        self.assertIn("auth", login["features"])
        self.assertEqual({f["name"] for f in login["fields"]}, {"email", "password"})
        demo = screens["demos/dashboard.html"]
        self.assertEqual(demo["kind"], "demo")
        self.assertEqual(demo["status"], "mock-data")
        self.assertEqual(set(demo["table_columns"]), {"Nom", "Email", "Statut"})

    def test_backend_contract_from_design(self):
        contract = self.scan()["backend_contract"]
        self.assertTrue(contract["auth"])
        self.assertIn("admin", contract["roles"])
        self.assertIn("clients", contract["entities"])
        self.assertIn("POST /api/auth/login", contract["endpoints"])
        self.assertIn("GET /api/clients", contract["endpoints"])

    def test_duplicate_screens_merge_and_wired_call_wins(self):
        dash = DASHBOARD.replace("<script>const mockClients = [{}];</script>", '<script>fetch("/api/clients")</script>')
        (self.src / "demos" / "dashboard.html").write_text(dash, encoding="utf-8")
        (self.src / "demos" / "dashboard-final.html").write_text(dash, encoding="utf-8")
        data = self.scan()
        demos = [s for s in data["screens"] if s["kind"] == "demo"]
        self.assertEqual(len(demos), 1)
        self.assertEqual(demos[0]["path"], "demos/dashboard.html")
        self.assertEqual(demos[0]["duplicates"], ["demos/dashboard-final.html"])
        self.assertEqual(demos[0]["status"], "wired")
        contract = data["backend_contract"]
        self.assertEqual(list(contract["entities"]), ["clients"])  # nommé d'après l'appel réel, pas le fichier
        self.assertIn("GET /api/clients", contract["wired_calls"])
        self.assertEqual(len(contract["endpoints"]), 8)  # 4 auth + 4 clients, l'appel réel dédoublonné

    def test_similar_but_different_screens_are_not_merged(self):
        other = "<html><body><h1>Commandes</h1><table><tr><th>N°</th><th>Total</th></tr></table></body></html>"
        (self.src / "demos" / "orders.html").write_text(other, encoding="utf-8")
        demos = [s for s in self.scan()["screens"] if s["kind"] == "demo"]
        self.assertEqual(len(demos), 2)
        self.assertFalse(any(s.get("duplicates") for s in demos))

    def test_vitrine_contact_form_gets_light_stack(self):
        vitrine = self.tmp / "vitrine"
        vitrine.mkdir()
        (vitrine / "index.html").write_text(
            '<html><head><title>Studio</title></head><body><section class="hero"><h1>Studio</h1></section>'
            '<section class="pricing">Tarifs</section><form><input type="email" name="email"></form></body></html>',
            encoding="utf-8")
        r = run([DETECT, "scan", vitrine, "--out", self.inv])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        data = json.loads(self.inv.read_text(encoding="utf-8"))
        self.assertEqual(data["intent"]["primary"], "vitrine")
        stack = data["recommended_stack"]["vitrine"]
        self.assertIn("serverless", stack)
        self.assertNotIn("Axum", stack)

    def test_empty_folder_is_ambiguous(self):
        empty = self.tmp / "vide"
        empty.mkdir()
        r = run([DETECT, "scan", empty, "--out", self.inv])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(json.loads(self.inv.read_text(encoding="utf-8"))["intent"]["ambiguous"])

    def test_empty_folder_suggests_create(self):
        empty = self.tmp / "vide2"
        empty.mkdir()
        r = run([DETECT, "scan", empty, "--out", self.inv])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        design = json.loads(self.inv.read_text(encoding="utf-8"))["design"]
        self.assertEqual((design["state"], design["parcours_suggere"]), ("aucun", "creer"))
        self.assertTrue(design["parcours_raison"])
        self.assertIn("Design : aucun — parcours suggéré : creer", r.stdout)

    def test_ds_export_detected(self):
        ds = self.tmp / "ds"
        ds.mkdir()
        (ds / "_ds_manifest.json").write_text("{}", encoding="utf-8")
        r = run([DETECT, "scan", ds, "--out", self.inv])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        design = json.loads(self.inv.read_text(encoding="utf-8"))["design"]
        self.assertEqual((design["state"], design["parcours_suggere"]), ("design-system", "organiser"))

    def test_manifest_components_and_pwa(self):
        for name, content, state in (("m1", '{"components": {}}', "design-system"),
                                     ("m2", '{"name": "app", "display": "standalone"}', "aucun"),
                                     ("m3", "pas du json", "aucun")):
            d = self.tmp / name
            d.mkdir()
            (d / "manifest.json").write_text(content, encoding="utf-8")
            run([DETECT, "scan", d, "--out", self.inv])
            self.assertEqual(json.loads(self.inv.read_text(encoding="utf-8"))["design"]["state"], state, name)

    def test_tokens_and_components_dirs_are_design_system(self):
        d = self.tmp / "ds2"
        (d / "tokens").mkdir(parents=True)
        (d / "components").mkdir()
        run([DETECT, "scan", d, "--out", self.inv])
        self.assertEqual(json.loads(self.inv.read_text(encoding="utf-8"))["design"]["state"], "design-system")

    def test_screens_state_repair_without_focus(self):
        run([DETECT, "scan", self.src, "--out", self.inv])
        design = json.loads(self.inv.read_text(encoding="utf-8"))["design"]
        # champs sans :focus-visible -> G03-FOCUS ❌ (accessibilité) -> réparer
        self.assertEqual((design["state"], design["parcours_suggere"]), ("ecrans", "reparer"))
        self.assertIn("1 ❌ d'accessibilité", design["parcours_raison"])

    def _design_of(self, name, files):
        d = self.tmp / name
        for rel, text in files.items():
            (d / rel).parent.mkdir(parents=True, exist_ok=True)
            (d / rel).write_text(text, encoding="utf-8")
        r = run([DETECT, "scan", d, "--out", self.inv])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return json.loads(self.inv.read_text(encoding="utf-8"))["design"], r.stdout

    def test_parcours_suggere_reparer(self):
        page = ('<html lang="fr"><head><title>Accueil</title><meta name="viewport" '
                'content="width=device-width, user-scalable=no"></head><body><h1>Accueil</h1>'
                '<p>Bienvenue sur le site.</p></body></html>\n')
        design, out = self._design_of("rep", {"index.html": page, "contact.html": page.replace("Accueil", "Contact")})
        self.assertEqual(design["parcours_suggere"], "reparer")
        self.assertIn("2 ❌ d'accessibilité", design["parcours_raison"])
        self.assertIn(design["parcours_raison"], out)

    def test_parcours_suggere_ameliorer(self):
        page = ('<html lang="fr"><head><title>Accueil</title><link rel="stylesheet" href="a.css"></head><body>'
                '<h1>Accueil</h1><p>Bienvenue sur le site.</p></body></html>\n')
        css = ("h1 { font-family: Inter, sans-serif; }\np { font-family: Poppins, sans-serif; }\n"
               ".t { background: linear-gradient(90deg, #111, #222); -webkit-background-clip: text; }\n")
        design, _ = self._design_of("ame", {"index.html": page, "a.css": css})
        self.assertEqual(design["parcours_suggere"], "ameliorer")
        self.assertIn("3 constats", design["parcours_raison"])

    def test_plain_check_marks_do_not_suggest_ameliorer(self):
        page = ('<html lang="fr"><head><title>Offre</title></head><body><h1>Offre</h1><ul>'
                '<li>\u2713 Export PDF</li><li>\u2713 Partage</li><li>\u2713 Historique</li></ul></body></html>\n')
        design, _ = self._design_of("coches", {"index.html": page})
        self.assertEqual((design["state"], design["parcours_suggere"]), ("ecrans", "organiser"), design)

    def test_seeded_design_system_is_a_design(self):
        out = self.tmp / "graine-scan"
        r = run([SKILL / "scripts" / "design_audit.py", "seed", "--famille", "a", "--name", "Demo", "--out", out])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        r = run([DETECT, "scan", out, "--out", self.inv])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        design = json.loads(self.inv.read_text(encoding="utf-8"))["design"]
        self.assertEqual(design["state"], "design-system", design)
        self.assertNotEqual(design["parcours_suggere"], "creer", design)
        self.assertNotIn("aucun design", design["parcours_raison"])

    def test_design_md_alone_reason_says_so(self):
        design, _ = self._design_of("design-md-seul", {"DESIGN.md": "# Design\n\nÀ écrire.\n"})
        self.assertEqual((design["state"], design["parcours_suggere"]), ("aucun", "creer"))
        self.assertIn("DESIGN.md", design["parcours_raison"])
        self.assertNotIn("aucun design trouvé", design["parcours_raison"])

    def test_parcours_suggere_organiser(self):
        page = ('<html lang="fr"><head><title>Accueil</title></head><body><h1>Accueil</h1>'
                '<p>Bienvenue sur le site.</p></body></html>\n')
        design, _ = self._design_of("org", {"index.html": page})
        self.assertEqual((design["state"], design["parcours_suggere"]), ("ecrans", "organiser"))
        self.assertIn("aucun ❌ d'accessibilité", design["parcours_raison"])

    def test_parcours_audit_impossible(self):
        sys.path.insert(0, str(SKILL / "scripts"))
        import design_check
        import detect_project
        saved = design_check.check_all

        def boom(_root):
            raise OSError("lecture refusée")
        design_check.check_all = boom
        try:
            self.assertEqual(detect_project.suggest_parcours(self.src, "ecrans"),
                             ("organiser", "audit impossible (lecture refusée)"))
        finally:
            design_check.check_all = saved

    def test_missing_design_md_listed(self):
        run([DETECT, "scan", self.src, "--out", self.inv])
        missing = json.loads(self.inv.read_text(encoding="utf-8"))["project"]["missing"]
        self.assertIn("design_md", missing)
        self.assertIn("design_audit", missing)

    # ---- mode fresh / existing et prochaine étape

    def make_existing(self):
        app = self.tmp / "app"
        (app / "src" / "pages").mkdir(parents=True)
        (app / "package.json").write_text('{"scripts": {"dev": "vite", "test": "vitest"}}', encoding="utf-8")
        (app / "pnpm-lock.yaml").write_text("", encoding="utf-8")
        (app / "src" / "pages" / "OrdersPage.tsx").write_text(
            "<table><tr><th>Nom</th></tr></table><script>const mockOrders = [{}];</script>", encoding="utf-8")
        return app

    def test_design_export_is_fresh_with_concrete_next_step(self):
        r = self.scan()
        self.assertEqual(r["project"]["mode"], "fresh")
        self.assertIn("Leptos", r["next_step"])
        self.assertIn("login.html", r["next_step"])
        self.assertIn("pages/login", r["next_step"])

    def test_started_project_is_existing(self):
        app = self.make_existing()
        r = run([DETECT, "scan", app, "--out", self.inv])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        data = json.loads(self.inv.read_text(encoding="utf-8"))
        self.assertEqual(data["project"]["mode"], "existing")
        self.assertEqual(data["project"]["commands"]["run"], "pnpm run dev")
        self.assertIn("`pnpm run dev`", data["next_step"])
        self.assertIn("GET /api/orders", data["next_step"])
        self.assertIn("DÉJÀ COMMENCÉ", r.stdout)

    def test_ambiguous_next_step_asks_first(self):
        empty = self.tmp / "vide"
        empty.mkdir()
        run([DETECT, "scan", empty, "--out", self.inv])
        self.assertIn("Confirmer ce que tu construis", json.loads(self.inv.read_text(encoding="utf-8"))["next_step"])

    def test_init_prefills_etat(self):
        app = self.make_existing()
        r = run([SCAFFOLD, app, "--agents", "cursor", "--python", PY])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        etat = (app / ".agents" / "memory" / "etat.md").read_text(encoding="utf-8")
        self.assertIn("GET /api/orders", etat)
        self.assertIn("`pnpm install`", etat)
        self.assertIn("projet existant", etat)
        self.assertNotIn("[À compléter : action précise", etat)

    def test_init_next_step_override_and_inventory(self):
        self.scan()
        target = self.tmp / "cible"
        target.mkdir()
        r = run([SCAFFOLD, target, "--agents", "cursor", "--python", PY, "--inventory", self.inv,
                 "--next-step", "Créer le monorepo apps/web + packages/ui"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        etat = (target / ".agents" / "memory" / "etat.md").read_text(encoding="utf-8")
        self.assertIn("Créer le monorepo apps/web + packages/ui", etat)
        self.assertIn("Dashboard web", etat)

    def test_init_no_detect_keeps_placeholders(self):
        app = self.make_existing()
        run([SCAFFOLD, app, "--agents", "cursor", "--python", PY, "--no-detect"])
        self.assertIn("[À compléter : action précise", (app / ".agents" / "memory" / "etat.md").read_text(encoding="utf-8"))

    # ---- detect_project.py skills

    def test_skills_json_lists_companions(self):
        r = run([DETECT, "skills", "--json"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        data = json.loads(r.stdout)
        for name in ("superpowers", "security-audit"):
            self.assertIn(name, data)
            self.assertIn("installed", data[name])
            self.assertTrue(data[name]["install"])

    def test_skills_require_unknown_fails(self):
        r = run([DETECT, "skills", "--require", "skill-qui-nexiste-pas"])
        self.assertNotEqual(r.returncode, 0)

    # ---- security_check.py

    def test_security_scan_candidates(self):
        r = run([SECURITY, "scan", self.src, "--json"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        findings = json.loads(r.stdout)["findings"]
        rules = {f["rule"] for f in findings}
        for rule in ("xss-sink", "sql-concat", "cleartext-http", "token-localstorage", "hardcoded-secret"):
            self.assertIn(rule, rules)
        self.assertIn("deploy-headers", rules)
        for f in findings:
            self.assertIn(f["status"], ("candidate", "needs_validation"))
            self.assertNotIn("severity", f)
            self.assertTrue(f["cwe"].startswith("CWE-"))

    def test_security_scan_masks_secrets(self):
        r = run([SECURITY, "scan", self.src, "--json"])
        self.assertNotIn(FAKE_SECRET, r.stdout)
        r = run([SECURITY, "scan", self.src])
        self.assertNotIn(FAKE_SECRET, r.stdout)

    def test_env_var_is_not_a_secret(self):
        (self.src / "app.js").write_text("const k = process.env.API_KEY;\n", encoding="utf-8")
        r = run([SECURITY, "scan", self.src, "--json"])
        rules = {f["rule"] for f in json.loads(r.stdout)["findings"]}
        self.assertNotIn("hardcoded-secret", rules)

    def test_requirements_from_design(self):
        self.scan()
        out = self.tmp / "exigences.md"
        r = run([SECURITY, "requirements", "--intent", "dashboard", "--inventory", self.inv, "--out", out])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        text = out.read_text(encoding="utf-8")
        self.assertIn("Argon2id", text)
        self.assertIn("POST /api/auth/login", text)
        self.assertIn("V2.2.1", text)

    # ---- Rust en priorité (tâche 7)

    RUST_FIRST = {
        "vitrine": "Leptos", "dashboard": "Leptos plein-stack", "backend": "Axum + Tower + SQLx + PostgreSQL",
        "desktop": "Tauri 2", "ios": "Dioxus mobile", "android": "Dioxus mobile", "cli": "Rust (clap)",
    }

    def test_recommended_stack_rust_first(self):
        sys.path.insert(0, str(SKILL / "scripts"))
        import detect_project
        for intent, first in self.RUST_FIRST.items():
            self.assertTrue(detect_project.STACKS[intent].startswith(first), (intent, detect_project.STACKS[intent]))
            self.assertIn(intent, detect_project.INTENTS)
        for intent in ("ios", "android"):                      # repli justifié, jamais le choix par défaut
            self.assertIn("UniFFI", detect_project.STACKS[intent])
        for banned in ("Astro", "SvelteKit", "Next.js", "Svelte/React"):
            self.assertFalse(any(banned in s for s in detect_project.STACKS.values()), banned)
        # de bout en bout : le dashboard du design d'exemple et le site vitrine neuf
        data = self.scan()
        self.assertTrue(data["recommended_stack"]["dashboard"].startswith("Leptos plein-stack"),
                        data["recommended_stack"])
        self.assertIn("Axum + SQLx + PostgreSQL", data["recommended_stack"]["dashboard"])
        vitrine = self.tmp / "vitrine"
        vitrine.mkdir()
        (vitrine / "index.html").write_text(
            '<html><body><section class="hero"><h1>Studio</h1></section><section class="pricing">Tarifs</section>'
            "</body></html>", encoding="utf-8")
        r = run([DETECT, "scan", vitrine, "--out", self.inv])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        stack = json.loads(self.inv.read_text(encoding="utf-8"))["recommended_stack"]["vitrine"]
        self.assertTrue(stack.startswith("Leptos"), stack)
        self.assertIn("Zola", stack)

    def test_cli_intent_detected(self):
        cli = self.tmp / "outil"
        (cli / "src").mkdir(parents=True)
        (cli / "Cargo.toml").write_text('[package]\nname = "outil"\n[dependencies]\nclap = "x"\n', encoding="utf-8")
        (cli / "README.md").write_text("Outil en ligne de commande (CLI) basé sur clap.\n", encoding="utf-8")
        (cli / "src" / "main.rs").write_text("use clap::Parser;\nfn main() {}\n", encoding="utf-8")
        data = json.loads(run([DETECT, "scan", cli, "--out", self.inv]).returncode == 0 and
                          self.inv.read_text(encoding="utf-8"))
        self.assertEqual(data["intent"]["primary"], "cli")
        self.assertTrue(data["recommended_stack"]["cli"].startswith("Rust (clap)"))

    def test_existing_js_screens_kept(self):
        app = self.tmp / "react-app"
        (app / "src" / "pages").mkdir(parents=True)
        (app / "package.json").write_text(json.dumps({"dependencies": {"react": "x"}}), encoding="utf-8")
        (app / "src" / "pages" / "Dashboard.tsx").write_text(
            "<aside className='sidebar'></aside><h1>Tableau de bord</h1><table><tr><th>Nom</th></tr></table>",
            encoding="utf-8")
        r = run([DETECT, "scan", app, "--out", self.inv])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        data = json.loads(self.inv.read_text(encoding="utf-8"))
        stack = data["recommended_stack"]["dashboard"]
        self.assertIn("react", stack)                          # les écrans existants sont gardés
        self.assertIn("non redessinés", stack)
        self.assertIn("Axum + SQLx + PostgreSQL", stack)       # le reste passe en Rust
        self.assertIn("porter ces écrans vers des composants Leptos, à l'identique", stack)


if __name__ == "__main__":
    unittest.main(verbosity=2)

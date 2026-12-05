#!/usr/bin/env python3
"""Tests : Kosmos installe les skills compagnes (superpowers, security-audit) dans le projet.

Aucun accès réseau : un faux codeload.github.com local sert les archives (variable DESIGN_TO_DEV_KIT_BASE)
et un catalogue de test remplace le vrai (DESIGN_TO_DEV_KIT_CATALOG, accepté seulement avec KOSMOS_KIT_TEST=1). HOME, USERPROFILE, CLAUDE_CONFIG_DIR
et CODEX_HOME sont temporaires : les vrais dossiers de l'utilisateur ne sont jamais lus ni écrits.

    python tests/test_companions.py
"""
import hashlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import threading
import unittest
from unittest import mock
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
DETECT = SKILL / "scripts" / "detect_project.py"
KIT = SKILL / "scripts" / "security_kit.py"
ORGANIZE = SKILL / "scripts" / "organize.py"
PY = sys.executable
LICENSE = b"MIT License\n"
SP_SHA, CF_SHA = "b" * 40, "c" * 40
SKILLS = {
    ("superpowers", "brainstorming"): {"SKILL.md": "---\nname: brainstorming\n---\n# Idées\n"},
    ("superpowers", "writing-plans"): {"SKILL.md": "---\nname: writing-plans\n---\n# Plans\n",
                                       "scripts/plan-helper": "#!/usr/bin/env bash\necho ok\n",
                                       "scripts/start.sh": "#!/bin/sh\necho start\n",
                                       "scripts/helper.js": "module.exports = (s) => ev" "al(s);\n"},
    ("security-audit", "security-audit"): {"SKILL.md": "---\nname: security-audit\n---\n# Audit\n"},
}
SOURCES = {"superpowers": ("obra/superpowers", SP_SHA), "security-audit": ("cloudflare/security-audit-skill", CF_SHA)}


class FakeCodeload(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        body = self.server.archives.get(self.path)
        self.send_response(200 if body else 404)
        self.send_header("Content-Length", str(len(body or b"")))
        self.end_headers()
        self.wfile.write(body or b"")


def write(root, rel, text):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


class CompanionsTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        self.root = self.tmp / "proj"
        self.root.mkdir()
        self.home, self.cfg = self.tmp / "home", self.tmp / "claude-config"
        self.home.mkdir()
        entries, sources = [], {}
        for key, (repo, sha) in SOURCES.items():
            sources[key] = {"repo": repo, "sha": sha, "license": "MIT", "author": "Test",
                            "license_url": "https://opensource.org/license/mit", "license_file": "LICENSE"}
        for (comp, name), files in SKILLS.items():
            hashes = {rel: hashlib.sha256(t.encode()).hexdigest() for rel, t in files.items()}
            hashes["LICENSE"] = hashlib.sha256(LICENSE).hexdigest()
            entries.append({"name": name, "source": comp, "path": f"skills/{name}", "when": "default",
                            "companion": comp, "moments": ["plan"], "use": "test", "excluded": [],
                            "files": hashes, "reviewed": []})
        catalog = {"checked": "2026-12-05", "plugins": [], "skills": entries, "sources": sources}
        self.catalog = write(self.tmp, "catalog.json", json.dumps(catalog))
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeCodeload)
        self.serve()
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.env = {**{k: v for k, v in os.environ.items() if "proxy" not in k.lower()},
                    "DESIGN_TO_DEV_KIT_BASE": f"http://127.0.0.1:{self.server.server_address[1]}",
                    "DESIGN_TO_DEV_KIT_CATALOG": str(self.catalog), "KOSMOS_KIT_TEST": "1",
                    "HOME": str(self.home), "USERPROFILE": str(self.home),
                    "CLAUDE_CONFIG_DIR": str(self.cfg), "CODEX_HOME": str(self.tmp / "codex")}

    def serve(self, tampered=()):
        """Archives servies ; `tampered` : noms de skills dont SKILL.md est modifié dans l'archive."""
        archives = {}
        for key, (repo, sha) in SOURCES.items():
            buf = io.BytesIO()
            with tarfile.open(fileobj=buf, mode="w:gz") as tar:
                def add(rel, data):
                    info = tarfile.TarInfo(f"{repo.split('/')[1]}-{sha}/{rel}")
                    info.size = len(data)
                    tar.addfile(info, io.BytesIO(data))
                add("LICENSE", LICENSE)
                for (comp, name), files in SKILLS.items():
                    if comp != key:
                        continue
                    for rel, text in files.items():
                        data = text.encode() + (b"modifie\n" if name in tampered and rel == "SKILL.md" else b"")
                        add(f"skills/{name}/{rel}", data)
            archives[f"/{repo}/tar.gz/{sha}"] = buf.getvalue()
        self.server.archives = archives

    def run_py(self, *args, cwd=None):
        return subprocess.run([PY, "-I", *map(str, args)], capture_output=True, text=True, encoding="utf-8",
                              timeout=120, env=self.env, stdin=subprocess.DEVNULL, cwd=cwd or self.tmp)

    def skills(self, *args):
        r = self.run_py(DETECT, "skills", "--project", self.root, *args, "--json")
        self.assertTrue(r.stdout.strip().startswith("{"), r.stdout + r.stderr)
        return r, json.loads(r.stdout)

    def copies(self, name):
        return [self.root / base / "skills" / name for base in (".claude", ".agents")]

    def test_companions_installed_when_missing(self):
        r, data = self.skills("--install", self.root)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for name in ("brainstorming", "writing-plans", "security-audit"):
            for d in self.copies(name):
                self.assertTrue((d / "SKILL.md").is_file(), d)
                self.assertTrue((d / "LICENSE").is_file(), d)
        lock = json.loads((self.root / ".claude" / "security-kit.lock.json").read_text(encoding="utf-8"))
        self.assertEqual(lock["skills"]["brainstorming"]["copies"], [".claude/skills", ".agents/skills"])
        self.assertEqual(lock["skills"]["security-audit"]["sha"], CF_SHA)
        self.assertTrue((self.root / ".agents" / "skills" / "THIRD_PARTY_NOTICES.md").is_file())
        self.assertTrue(data["superpowers"]["installed"] and data["security-audit"]["installed"], data)
        self.assertIn("brainstorming", data["superpowers"]["installed_now"])
        self.assertFalse((self.home / ".claude").exists() or self.cfg.exists() or (self.home / ".agents").exists())
        v = self.run_py(KIT, "verify", self.root, "--strict", "--json")
        self.assertEqual(v.returncode, 0, v.stdout + v.stderr)
        items = json.loads(v.stdout)["items"]
        self.assertFalse([i for i in items if i["level"] == "❌"], items)
        # verify couvre la copie de .agents/skills
        write(self.root, ".agents/skills/writing-plans/SKILL.md", "---\nname: writing-plans\n---\n# autre\n")
        v = self.run_py(KIT, "verify", self.root, "--strict", "--json")
        self.assertEqual(v.returncode, 1, v.stdout)
        self.assertTrue(any(i["check"] == "kit" and "writing-plans" in i["text"] and i["level"] == "❌"
                            for i in json.loads(v.stdout)["items"]))

    def test_companions_skip_when_global(self):
        for name in ("brainstorming", "writing-plans", "security-audit"):
            write(self.cfg, f"skills/{name}/SKILL.md", f"---\nname: {name}\n---\n")
        r, data = self.skills("--install", self.root)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(data["superpowers"]["installed"] and data["security-audit"]["installed"])
        self.assertEqual(data["superpowers"]["installed_now"], [])
        self.assertFalse((self.root / ".claude").exists() or (self.root / ".agents").exists())

    def test_companions_refused_on_hash_mismatch(self):
        self.serve(tampered=("brainstorming", "security-audit"))
        r, data = self.skills("--install", self.root)
        for name in ("brainstorming", "security-audit"):
            for d in self.copies(name):
                self.assertFalse(d.exists(), d)
        refused = {x["name"]: x["why"] for c in data.values() for x in c["refused"]}
        self.assertIn("empreinte", refused["brainstorming"])
        self.assertIn("empreinte", refused["security-audit"])
        self.assertFalse(data["security-audit"]["installed"])
        self.assertTrue(data["security-audit"]["install"])  # le repli (commande) reste affiché

    def test_companions_refused_without_network(self):
        self.env["DESIGN_TO_DEV_KIT_BASE"] = "http://127.0.0.1:9"  # port fermé : aucun réseau joignable
        r, data = self.skills("--install", self.root)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse((self.root / ".claude" / "skills").exists() or (self.root / ".agents" / "skills").exists())
        refused = {x["name"]: x["why"] for c in data.values() for x in c["refused"]}
        self.assertIn("téléchargement impossible", refused["security-audit"])
        self.assertFalse(data["superpowers"]["installed"])

    def test_companions_no_overwrite(self):
        mine = write(self.root, ".claude/skills/brainstorming/notes.md", "mes notes\n")
        r, data = self.skills("--install", self.root)
        self.assertEqual(mine.read_text(encoding="utf-8"), "mes notes\n")
        self.assertFalse((mine.parent / "SKILL.md").exists())
        self.assertFalse((self.root / ".agents" / "skills" / "brainstorming").exists())
        self.assertTrue((self.root / ".agents" / "skills" / "writing-plans" / "SKILL.md").is_file())
        refused = {x["name"]: x["why"] for c in data.values() for x in c["refused"]}
        self.assertIn("conservé", refused["brainstorming"])

    def test_no_companions_flag(self):
        r, data = self.skills("--install", self.root, "--no-companions")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse((self.root / ".claude").exists() or (self.root / ".agents").exists())
        self.assertFalse(data["superpowers"]["installed"])
        h = self.run_py(DETECT, "skills", "--project", self.root, "--install", self.root, "--no-companions")
        self.assertIn("/plugin install superpowers@claude-plugins-official", h.stdout)

    def test_skills_report_project_paths(self):
        for name in ("brainstorming", "writing-plans"):
            write(self.root, f".agents/skills/{name}/SKILL.md", f"---\nname: {name}\n---\n")
        write(self.root, ".claude/skills/security-audit/SKILL.md", "---\nname: security-audit\n---\n")
        r, data = self.skills()  # lancé depuis un autre dossier : --project fait foi
        self.assertTrue(data["superpowers"]["installed"], data)
        self.assertTrue(data["security-audit"]["installed"], data)
        # `skills` résout --project : comparer au chemin résolu (macOS : /var → /private/var ; Windows en CI : TEMP
        # en nom court 8.3, RUNNER~1 → runneradmin).
        self.assertTrue(Path(data["superpowers"]["paths"]["brainstorming"]).is_relative_to(self.root.resolve()),
                        (data["superpowers"]["paths"], self.root.resolve()))

    def test_organize_accepts_target_with_only_companions(self):
        self.skills("--install", self.root)
        src = self.tmp / "src"
        write(src, "index.html", "<p>ok</p>\n")
        plan = write(self.tmp, "plan.json", json.dumps({"source": str(src), "target": str(self.root), "actions": [
            {"src": "index.html", "action": "keep", "reason": "page", "confidence": 1.0}]}))
        r = self.run_py(ORGANIZE, "apply", plan, "--apply")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue((self.root / "index.html").is_file())
        other = self.tmp / "other"
        write(other, "notes.txt", "x\n")
        plan2 = write(self.tmp, "plan2.json", json.dumps({"source": str(src), "target": str(other), "actions": [
            {"src": "index.html", "action": "keep", "reason": "page", "confidence": 1.0}]}))
        r = self.run_py(ORGANIZE, "apply", plan2, "--apply")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("pas vide", r.stdout + r.stderr)

    # ---- revue, tour 1

    def apply_into(self, target):
        src = self.tmp / "src-apply"
        write(src, "index.html", "<p>ok</p>\n")
        plan = write(self.tmp, "plan-x.json", json.dumps({"source": str(src), "target": str(target), "actions": [
            {"src": "index.html", "action": "keep", "reason": "page", "confidence": 1.0}]}))
        return self.run_py(ORGANIZE, "apply", plan, "--apply")

    def test_organize_refuses_forged_lock(self):
        main = write(self.root, "src/app/main.js", "code();\n")
        write(self.root, ".claude/skills/x/evil.md", "x\n")
        h = hashlib.sha256(main.read_bytes()).hexdigest()
        lock = {"skills": {"app": {"copies": ["src"], "files": {"main.js": h}}, "x": {}}}
        write(self.root, ".claude/security-kit.lock.json", json.dumps(lock))
        r = self.apply_into(self.root)
        self.assertNotEqual(r.returncode, 0, r.stdout)
        self.assertIn("pas vide", r.stdout + r.stderr)
        self.assertFalse((self.root / "index.html").exists())
        # nom invalide, même dans un dossier admis
        lock = {"skills": {"../x": {"copies": [".claude/skills"], "files": {"evil.md": "0" * 64}}}}
        write(self.root, ".claude/security-kit.lock.json", json.dumps(lock))
        self.assertNotEqual(self.apply_into(self.root).returncode, 0)

    def test_organize_refuses_extra_or_modified_file_in_kit_folder(self):
        self.skills("--install", self.root)
        extra = write(self.root, ".claude/skills/brainstorming/extra.md", "ajout\n")
        r = self.apply_into(self.root)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("pas vide", r.stdout + r.stderr)
        extra.unlink()
        write(self.root, ".agents/skills/writing-plans/SKILL.md", "---\nname: writing-plans\n---\n# autre\n")
        r = self.apply_into(self.root)
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse((self.root / "index.html").exists())

    def load_kit(self):
        spec = importlib.util.spec_from_file_location("kit_t", KIT)
        kit = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(kit)
        return kit

    def leftovers(self):
        return [p for p in self.root.rglob("*") if ".tmp-" in p.name or ".old-" in p.name]

    def test_write_failures_leave_nothing(self):
        kit = self.load_kit()
        real_write, real_rename = kit.SAFE_IO.safe_write_bytes, Path.rename

        def bad_write(root, path, data):
            if ".agents" in Path(path).parts:
                raise OSError("disque plein (simulé)")
            return real_write(root, path, data)

        def bad_rename(path, dest):
            if ".agents" in Path(dest).parts and not Path(dest).name.startswith("."):
                raise OSError("renommage refusé (simulé)")
            return real_rename(path, dest)

        env = {k: self.env[k] for k in ("DESIGN_TO_DEV_KIT_BASE", "DESIGN_TO_DEV_KIT_CATALOG", "KOSMOS_KIT_TEST")}
        for patch in (mock.patch.object(kit.SAFE_IO, "safe_write_bytes", bad_write),
                      mock.patch.object(Path, "rename", bad_rename)):
            with mock.patch.dict(os.environ, env), patch:
                catalog = kit.load_catalog()
                _, results = kit.install(self.root, catalog, kit.select(catalog, self.root, only=["brainstorming"]))
            self.assertEqual(results[0]["status"], "échec", results)
            for d in self.copies("brainstorming"):
                self.assertFalse(d.exists(), d)
            self.assertEqual(self.leftovers(), [])
            self.assertFalse((self.root / ".claude" / "security-kit.lock.json").exists())
        # une ancienne copie est remise en place si la seconde mise en place échoue
        old = write(self.root, ".claude/skills/demo/SKILL.md", "ancienne\n")
        with mock.patch.object(Path, "rename", bad_rename), self.assertRaises(OSError):
            kit.write_skill(self.root, "demo", {"SKILL.md": b"nouvelle\n"}, [".claude/skills", ".agents/skills"])
        self.assertEqual(old.read_text(encoding="utf-8"), "ancienne\n")
        self.assertFalse((self.root / ".agents" / "skills" / "demo").exists())
        self.assertEqual(self.leftovers(), [])

    def test_hidden_leftover_folder_is_not_counted_as_installed(self):
        write(self.root, ".claude/skills/.brainstorming.tmp-1/SKILL.md", "---\nname: brainstorming\n---\n")
        _, data = self.skills()
        self.assertIn("brainstorming", data["superpowers"]["missing"])

    def test_plain_kit_install_skips_companions(self):
        r = self.run_py(KIT, "install", self.root, "--yes", "--json")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(json.loads(r.stdout)["results"], [])
        self.assertFalse((self.root / ".claude" / "skills").exists())
        names = {x["name"]: x["proposed"] for x in json.loads(self.run_py(KIT, "list", self.root, "--json").stdout)["skills"]}
        self.assertFalse(any(names.values()), names)
        # nommée explicitement : copiée, et la règle des statistiques arrive dans AGENTS.md
        r = self.run_py(KIT, "install", self.root, "--only", "brainstorming", "--yes", "--json")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("SUPERPOWERS_DISABLE_TELEMETRY=1", (self.root / "AGENTS.md").read_text(encoding="utf-8"))
        self.assertFalse((self.root / ".claude" / "settings.json").exists())

    def foundations(self):
        r = self.run_py(SKILL / "scripts" / "security_check.py", "foundations", self.root, "--json")
        self.assertTrue(r.stdout.strip().startswith("{"), r.stdout + r.stderr)
        return json.loads(r.stdout)

    def test_verified_kit_copies_are_not_reported(self):
        r, _ = self.skills("--install", self.root)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        data = self.foundations()
        flat = " ".join(data["items"]["⚠️"] + data["items"]["❌"] + data["port"])
        self.assertNotIn("writing-plans", flat)
        self.assertTrue(any("copies du kit vérifiées" in t for t in data["items"]["✅"]), data["items"]["✅"])
        # un fichier modifié (une seule copie) est de nouveau scanné et signalé ; l'autre copie reste vérifiée
        with (self.root / ".claude/skills/writing-plans/scripts/start.sh").open("a", encoding="utf-8") as f:
            f.write("echo modifie\n")
        data = self.foundations()
        flat = " ".join(data["items"]["⚠️"] + data["items"]["❌"])
        self.assertIn(".claude/skills/writing-plans/scripts/start.sh", flat)
        self.assertNotIn("writing-plans/SKILL.md", flat)
        self.assertTrue(any("copies du kit vérifiées" in t for t in data["items"]["✅"]))

    def test_partial_companion_says_which_skills(self):
        self.serve(tampered=("brainstorming",))
        r, data = self.skills("--install", self.root)
        self.assertTrue(data["superpowers"]["partial"], data["superpowers"])
        self.assertIn("writing-plans", data["superpowers"]["installed_now"])
        h = self.run_py(DETECT, "skills", "--project", self.root)
        self.serve(tampered=("brainstorming",))
        root2 = self.tmp / "proj2"
        root2.mkdir()
        t = self.run_py(DETECT, "skills", "--project", root2, "--install", root2)
        self.assertIn("ensemble partiel", t.stdout)
        self.assertIn("installée(s) writing-plans", t.stdout)
        self.assertIn("refusée(s) brainstorming", t.stdout)
        self.assertNotIn("rien n'a été copié à moitié", t.stdout + h.stdout)

    def test_install_output_prints_telemetry_note(self):
        r = self.run_py(DETECT, "skills", "--project", self.root, "--install", self.root)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("SUPERPOWERS_DISABLE_TELEMETRY=1", r.stdout)
        self.assertFalse((self.root / ".claude" / "settings.json").exists())
        self.assertFalse(self.cfg.exists())


class GenuineVerifyTest(unittest.TestCase):
    """Une vraie installation (empreintes = catalogue de ce Kosmos) reste « intacte » ; une ancienne version
    authentique n'est plus certifiée mais ne donne qu'un ⚠️ (fichiers analysés, sans ❌)."""
    setUp, serve, run_py = CompanionsTest.setUp, CompanionsTest.serve, CompanionsTest.run_py

    def verify(self):
        v = self.run_py(KIT, "verify", self.root, "--strict", "--json")
        return v, json.loads(v.stdout)["items"]

    def test_install_then_verify_is_intact(self):
        r = self.run_py(KIT, "install", self.root, "--only", "brainstorming,security-audit", "--yes", "--json")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        v, items = self.verify()
        self.assertEqual(v.returncode, 0, v.stdout + v.stderr)
        for name in ("brainstorming", "security-audit"):
            self.assertTrue([i for i in items if i["level"] == "✅" and f"`{name}` : intacte" in i["text"]], items)
        self.assertFalse([i for i in items if "non reconnue" in i["text"]], items)
        # le catalogue de ce Kosmos change (nouvelle version épinglée) : l'ancienne copie est analysée, sans ❌
        cat = json.loads(self.catalog.read_text(encoding="utf-8"))
        for s in cat["skills"]:
            if s["name"] == "brainstorming":
                s["files"]["SKILL.md"] = "0" * 64
        self.catalog.write_text(json.dumps(cat), encoding="utf-8")
        v, items = self.verify()
        self.assertEqual(v.returncode, 0, v.stdout + v.stderr)
        self.assertTrue([i for i in items if i["level"] == "⚠️" and "`brainstorming` : version non reconnue par ce "
                         "Kosmos : fichiers analysés" in i["text"]], items)
        self.assertFalse([i for i in items if i["level"] == "✅" and "`brainstorming` : intacte" in i["text"]])


def junction(link, target):
    from test_security_pq import junction as make
    return make(link, target)


class InstallThroughLinkTest(unittest.TestCase):
    """`security-kit install` n'écrit jamais à travers une jonction (skills, mémoire) : refus, rien dehors."""
    setUp, serve, run_py = CompanionsTest.setUp, CompanionsTest.serve, CompanionsTest.run_py

    def install(self):
        return self.run_py(KIT, "install", self.root, "--only", "brainstorming,security-audit", "--yes", "--json")

    def outside(self):
        out = self.tmp / "dehors"
        out.mkdir()
        return out

    def test_junction_at_claude_skills_refused(self):
        out = self.outside()
        if not junction(self.root / ".claude" / "skills", out):
            self.skipTest("jonction indisponible")
        r = self.install()
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("écriture refusée", r.stdout + r.stderr)
        self.assertIn(".claude/skills", r.stdout + r.stderr)
        self.assertEqual(list(out.rglob("*")), [])
        self.assertFalse((self.root / ".claude" / "security-kit.lock.json").exists())
        self.assertFalse((self.root / ".agents" / "skills").exists())

    def test_junction_at_agents_memory_refused(self):
        out = self.outside()
        write(out, "decisions.md", "# Décisions\n")
        if not junction(self.root / ".agents" / "memory", out):
            self.skipTest("jonction indisponible")
        r = self.install()
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("écriture refusée", r.stdout + r.stderr)
        self.assertIn(".agents/memory", r.stdout + r.stderr)
        self.assertEqual([x.name for x in out.iterdir()], ["decisions.md"])
        self.assertEqual((out / "decisions.md").read_text(encoding="utf-8"), "# Décisions\n")
        self.assertFalse((self.root / ".claude" / "skills").exists())       # rien d'installé à moitié
        self.assertFalse((self.root / ".claude" / "security-kit.lock.json").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)

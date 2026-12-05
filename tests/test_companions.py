#!/usr/bin/env python3
"""Tests : Kosmos installe les skills compagnes (superpowers, security-audit) dans le projet.

Aucun accès réseau : un faux codeload.github.com local sert les archives (variable DESIGN_TO_DEV_KIT_BASE)
et un catalogue de test remplace le vrai (DESIGN_TO_DEV_KIT_CATALOG). HOME, USERPROFILE, CLAUDE_CONFIG_DIR
et CODEX_HOME sont temporaires : les vrais dossiers de l'utilisateur ne sont jamais lus ni écrits.

    python tests/test_companions.py
"""
import hashlib
import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import threading
import unittest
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
                                       "scripts/plan-helper": "#!/usr/bin/env bash\necho ok\n"},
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
                    "DESIGN_TO_DEV_KIT_CATALOG": str(self.catalog),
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
        self.assertTrue(data["superpowers"]["paths"]["brainstorming"].startswith(str(self.root)))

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


if __name__ == "__main__":
    unittest.main(verbosity=2)

#!/usr/bin/env python3
"""Tests du renommage en Kosmos (compatibilité avec design-to-dev). Stdlib uniquement.

Chaque appel de la CLI reçoit un HOME, un USERPROFILE et un CLAUDE_CONFIG_DIR temporaires :
aucun dossier réel de l'utilisateur n'est lu ni écrit.

    python tests/test_rename.py
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
CLI = SKILL / "bin" / "cli.js"
DETECT = SKILL / "scripts" / "detect_project.py"
SCAFFOLD = SKILL / "scripts" / "scaffold_memory.py"
PY = sys.executable


class RenameTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.home = self.tmp / "home"
        self.cfg = self.tmp / "claude"
        self.home.mkdir()
        self.cfg.mkdir()
        self.env = {**os.environ, "HOME": str(self.home), "USERPROFILE": str(self.home),
                    "CLAUDE_CONFIG_DIR": str(self.cfg)}
        self.env.pop("KOSMOS_STACK", None)

    def tearDown(self):
        self._tmp.cleanup()

    def node(self, *args):
        return subprocess.run(["node", str(CLI), *args], capture_output=True, text=True, encoding="utf-8",
                              env=self.env, timeout=120)

    def test_cli_version_name(self):
        pkg = json.loads((SKILL / "package.json").read_text(encoding="utf-8"))
        self.assertEqual(pkg["name"], "kosmos-skill")
        self.assertEqual(pkg["bin"], {"kosmos": "bin/cli.js", "design-to-dev": "bin/cli.js"})
        r = self.node("--version")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("kosmos", r.stdout.lower())
        self.assertIn(pkg["version"], r.stdout)

    def test_install_uses_kosmos_dir_and_warns_about_old(self):
        old = self.cfg / "skills" / "design-to-dev"
        old.mkdir(parents=True)
        (old / "SKILL.md").write_text("---\nname: design-to-dev\n---\n", encoding="utf-8")
        r = self.node("install", "--claude", "--yes")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue((self.cfg / "skills" / "kosmos" / "SKILL.md").is_file())
        self.assertTrue(old.is_dir(), "l'ancien dossier ne doit pas être supprimé")
        self.assertIn("design-to-dev", r.stdout)
        self.assertIn("kosmos uninstall --legacy", r.stdout)

    def test_is_our_skill_both_names(self):
        old = self.cfg / "skills" / "design-to-dev"
        old.mkdir(parents=True)
        (old / "SKILL.md").write_text("---\nname: design-to-dev\n---\n", encoding="utf-8")
        r = self.node("uninstall", "--claude")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(old.exists(), r.stdout)
        # un dossier kosmos reconnu aussi
        self.assertEqual(self.node("install", "--claude", "--yes").returncode, 0)
        new = self.cfg / "skills" / "kosmos"
        self.assertTrue(new.is_dir())
        self.node("uninstall", "--claude")
        self.assertFalse(new.exists())
        # un dossier étranger n'est jamais supprimé
        old.mkdir(parents=True)
        (old / "SKILL.md").write_text("---\nname: autre\n---\n", encoding="utf-8")
        self.node("uninstall", "--claude")
        self.assertTrue(old.exists())

    def _old(self):
        old = self.cfg / "skills" / "design-to-dev"
        old.mkdir(parents=True)
        (old / "SKILL.md").write_text("---\nname: design-to-dev\n---\n", encoding="utf-8")
        return old

    def test_uninstall_legacy_keeps_new_install(self):            # I5
        old = self._old()
        self.assertEqual(self.node("install", "--claude", "--yes").returncode, 0)
        new = self.cfg / "skills" / "kosmos"
        r = self.node("uninstall", "--legacy", "--claude")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(old.exists(), r.stdout)
        self.assertTrue((new / "SKILL.md").is_file(), "--legacy ne doit retirer que l'ancien dossier")
        r = self.node("uninstall", "--legacy", "--claude")
        self.assertIn("aucun ancien dossier", r.stdout)

    def test_install_scripts_cite_legacy(self):                    # I5
        for name in ("install.sh", "install.ps1"):
            text = (SKILL / name).read_text(encoding="utf-8")
            self.assertIn("kosmos uninstall --legacy", text, name)

    def test_doctor_suggests_install_when_only_old(self):           # D6
        self._old()
        r = self.node("doctor")
        self.assertIn("kosmos install --claude", r.stdout)
        self.assertIn("kosmos uninstall --legacy", r.stdout)

    def test_no_old_name_in_interactive_prompt(self):               # D6
        self.assertNotIn("design-to-dev ${VERSION}", CLI.read_text(encoding="utf-8"))

    def test_migration_documented(self):                            # I6
        for name in ("README.md", "README.fr.md", "CHANGELOG.md"):
            self.assertIn("npm uninstall -g design-to-dev", (SKILL / name).read_text(encoding="utf-8"), name)
        changelog = (SKILL / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertNotIn("npx design-to-dev design", changelog)
        self.assertIn("kosmos design <sub>", changelog)
        self.assertIn("kosmos 3.0.0", changelog)

    def test_run_launches_kosmos(self):
        r = self.node("run", str(self.tmp), "--claude", "--print")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("/kosmos", r.stdout)
        self.assertNotIn("/design-to-dev", r.stdout)

    def test_skill_md_name(self):
        text = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        self.assertRegex(text, r"(?m)^name:\s*kosmos\s*$")
        self.assertIn("anciennement design-to-dev", text)

    def test_old_marker_still_updated(self):
        proj = self.tmp / "projet"
        (proj / ".git").mkdir(parents=True)
        (proj / "AGENTS.md").write_text("# Projet\n\nRègles à garder.\n", encoding="utf-8")
        run = lambda *a: subprocess.run([PY, "-I", str(SCAFFOLD), str(proj), "--name", "T", "--python", PY, *a],
                                        capture_output=True, text=True, encoding="utf-8", env=self.env)
        self.assertEqual(run().returncode, 0)
        agents = proj / "AGENTS.md"
        text = agents.read_text(encoding="utf-8")
        self.assertEqual(text.count("<!-- design-to-dev:memoire:start -->"), 1)
        agents.write_text(text.replace("## Mémoire du projet", "## Mémoire PÉRIMÉE", 1), encoding="utf-8")
        r = run("--update")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        text = agents.read_text(encoding="utf-8")
        self.assertEqual(text.count("<!-- design-to-dev:memoire:start -->"), 1)
        self.assertEqual(text.count("<!-- design-to-dev:memoire:end -->"), 1)
        self.assertNotIn("PÉRIMÉE", text)
        self.assertIn("Règles à garder.", text)

    def test_stack_env_alias(self):
        proj = self.tmp / "p"
        proj.mkdir()
        (proj / "login.html").write_text('<form><input type="email" name="email">'
                                         '<input type="password" name="password"></form>'
                                         "<table><tr><th>Client</th></tr></table>\n", encoding="utf-8")
        new = self.tmp / "new.json"
        old = self.tmp / "old.json"
        new.write_text(json.dumps({"stacks": {"dashboard": "Remix + Go Chi"}}), encoding="utf-8")
        old.write_text(json.dumps({"stacks": {"dashboard": "Rails"}}), encoding="utf-8")

        def scan(env):
            out = self.tmp / "scan.json"
            r = subprocess.run([PY, "-I", str(DETECT), "scan", str(proj), "--out", str(out)], capture_output=True,
                               text=True, encoding="utf-8", env=env)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            return json.loads(out.read_text(encoding="utf-8"))

        data = scan({**self.env, "KOSMOS_STACK": str(new), "DESIGN_TO_DEV_STACK": str(old)})
        self.assertEqual(data["stack_profile"], str(new))
        data = scan({**self.env, "DESIGN_TO_DEV_STACK": str(old)})
        self.assertEqual(data["stack_profile"], str(old))
        # ~/.kosmos/stack.json lu avant ~/.design-to-dev/stack.json
        for d, label in ((".design-to-dev", "Rails"), (".kosmos", "Remix + Go Chi")):
            (self.home / d).mkdir()
            (self.home / d / "stack.json").write_text(json.dumps({"stacks": {"dashboard": label}}), encoding="utf-8")
        data = scan(self.env)
        self.assertEqual(data["stack_profile"], str(self.home / ".kosmos" / "stack.json"))


if __name__ == "__main__":
    unittest.main(verbosity=1)

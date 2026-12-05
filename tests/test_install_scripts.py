#!/usr/bin/env python3
"""Tests statiques de la chaîne d'installation (S-03). Aucun réseau. Stdlib uniquement.

    python tests/test_install_scripts.py
"""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SH = (ROOT / "install.sh").read_text(encoding="utf-8")
PS1 = (ROOT / "install.ps1").read_text(encoding="utf-8")
WORKFLOWS = ROOT / ".github" / "workflows"
USES = re.compile(r"^\s*-?\s*uses:\s*(\S+)", re.M)
PINNED = re.compile(r"^[\w.-]+/[\w./-]+@[0-9a-f]{40}$")


class ScriptsTest(unittest.TestCase):
    def test_default_is_latest_tag_not_main(self):
        for name, text in (("install.sh", SH), ("install.ps1", PS1)):
            with self.subTest(script=name):
                self.assertIn("releases/latest", text)
                self.assertIn("/tags", text, "repli sur la liste des tags attendu")
                self.assertNotRegex(text, r'KOSMOS_REF:-[^}]*main', "main ne doit plus être le défaut")
                self.assertNotRegex(text, r'else \{ "main" \}')

    def test_explicit_ref_warns_unverified(self):
        for name, text in (("install.sh", SH), ("install.ps1", PS1)):
            with self.subTest(script=name):
                self.assertIn("KOSMOS_REF", text)
                self.assertIn("non vérifié", text)

    def test_no_silent_fallback_to_main(self):
        for name, text in (("install.sh", SH), ("install.ps1", PS1)):
            with self.subTest(script=name):
                self.assertRegex(text, r"KOSMOS_REF\s*=\s*['\"]?main", "le message de refus doit proposer KOSMOS_REF=main")

    def test_checksum_verified_before_extraction(self):
        # La comparaison (qui refuse) doit précéder l'extraction de la branche vérifiée,
        # pas seulement la définition de la fonction de hachage.
        cases = (
            ("install.sh", SH, '[ "$expected" = "$actual" ]', 'tar -xz -C "$tmp/x" -f'),
            ("install.ps1", PS1, "$Expected -ne $Actual", "Expand-Archive"),
        )
        for name, text, compare, extract in cases:
            with self.subTest(script=name):
                self.assertIn("SHA256SUMS", text)
                self.assertRegex(text, r"[Ee]mpreinte")
                self.assertEqual(text.count(compare), 1)
                c = text.index(compare)
                self.assertIn("fail" if name == "install.sh" else "throw", text[c:c + 200], "la différence doit refuser")
                e = text.index(extract)
                self.assertLess(c, e, "l'empreinte doit être comparée avant l'extraction")

    def test_order_check_detects_a_swap(self):
        # protection du test : avec l'extraction placée avant la comparaison, le contrôle d'ordre échoue
        compare, extract = '[ "$expected" = "$actual" ]', 'tar -xz -C "$tmp/x" -f'
        swapped = SH.replace(compare, "@@C@@").replace(extract, compare).replace("@@C@@", extract)
        self.assertGreater(swapped.index(compare), swapped.index(extract))

    def test_api_error_distinct_from_no_release(self):
        for name, text in (("install.sh", SH), ("install.ps1", PS1)):
            with self.subTest(script=name):
                self.assertIn("impossible de joindre l'API GitHub (limite ou réseau)", text)
                self.assertIn("aucune version publiée", text)
                self.assertIn("404", text)

    def test_signature_optional_and_empty_key(self):
        for name, text in (("install.sh", SH), ("install.ps1", PS1)):
            with self.subTest(script=name):
                self.assertIn("minisign", text)
                self.assertRegex(text, r'MINISIGN_PUBKEY=""|\$MinisignPubKey = ""')

    def test_repo_name_consistent(self):
        pkg = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))
        self.assertIn("duckysface/kosmos", pkg["repository"]["url"])
        self.assertIn('REPO="duckysface/kosmos"', SH)
        self.assertIn('$Repo = "duckysface/kosmos"', PS1)

    def test_shell_syntax(self):
        sh = shutil.which("sh") or shutil.which("bash")
        if not sh:
            self.skipTest("sh introuvable")
        r = subprocess.run([sh, "-n", str(ROOT / "install.sh")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)


class WorkflowsTest(unittest.TestCase):
    def files(self):
        return sorted(WORKFLOWS.glob("*.yml"))

    def test_release_workflow_exists(self):
        names = [f.name for f in self.files()]
        self.assertIn("release.yml", names)
        text = (WORKFLOWS / "release.yml").read_text(encoding="utf-8")
        self.assertRegex(text, r"tags:\s*\[\s*['\"]v\*")
        self.assertNotIn("pull_request", text)
        self.assertIn("npm publish --provenance", text)
        self.assertIn("SHA256SUMS", text)
        self.assertIn("id-token: write", text)

    def test_release_checks_tag_matches_package_version(self):
        text = (WORKFLOWS / "release.yml").read_text(encoding="utf-8")
        check = text.index("require('./package.json').version")
        self.assertIn("exit 1", text[check:check + 400])
        self.assertLess(check, text.index("gh release create"))
        self.assertLess(check, text.index("npm publish"))

    def test_release_is_draft_until_assets_uploaded(self):
        text = (WORKFLOWS / "release.yml").read_text(encoding="utf-8")
        create, upload, edit = (text.index(k) for k in ("gh release create", "gh release upload", "gh release edit"))
        self.assertIn("--draft", text[create:create + 120])
        self.assertLess(create, upload)
        self.assertLess(upload, edit)
        self.assertIn("--draft=false", text[edit:edit + 80])

    def test_release_runs_tests_before_going_public(self):
        text = (WORKFLOWS / "release.yml").read_text(encoding="utf-8")
        archives = text[text.index("  archives:"):text.index("\n  npm:")]
        self.assertIn("npm test", archives)
        self.assertLess(archives.index("npm test"), archives.index("gh release create"))
        self.assertLess(archives.index("npm test"), archives.index("--draft=false"))

    def test_actions_pinned_by_full_sha(self):
        for f in self.files():
            uses = USES.findall(f.read_text(encoding="utf-8"))
            self.assertTrue(uses, f.name)
            for u in uses:
                with self.subTest(file=f.name, uses=u):
                    self.assertRegex(u, PINNED)

    def test_pinned_actions_carry_tag_comment(self):
        for f in self.files():
            for line in f.read_text(encoding="utf-8").splitlines():
                if re.match(r"^\s*-?\s*uses:", line):
                    self.assertRegex(line, r"@[0-9a-f]{40}\s+#\s*v\d", f"{f.name}: {line}")

    def test_ci_runs_new_test(self):
        self.assertIn("tests/test_install_scripts.py", (WORKFLOWS / "ci.yml").read_text(encoding="utf-8"))
        pkg = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))
        self.assertIn("tests/test_install_scripts.py", pkg["scripts"]["test"])

    def test_actionlint_if_present(self):
        exe = shutil.which("actionlint")
        if not exe:
            self.skipTest("actionlint absent")
        r = subprocess.run([exe] + [str(f) for f in self.files()], capture_output=True, text=True, cwd=ROOT)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""Tests de la sécurité post-quantique : règles pq-*, Argon2 faible, exigences et migration appliquée par défaut
(`security_check.py migrate-pq`). Stdlib uniquement ; chaque projet est écrit dans un dossier temporaire.

Les motifs recherchés sont assemblés à l'exécution : ce fichier ne déclenche pas les règles qu'il teste quand
Kosmos se scanne lui-même.

    python tests/test_security_pq.py
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
SECURITY = SKILL / "scripts" / "security_check.py"
CLI = SKILL / "bin" / "cli.js"
PY = sys.executable
NO_PROFILE = {**os.environ, "DESIGN_TO_DEV_STACK": str(SKILL / "tests" / "profil-inexistant.json")}

# Fragments assemblés à l'exécution (voir l'en-tête).
ECDH = "ssl_ecdh" + "_curve"
GROUPS = "ssl_conf_command" + " Groups"
PROTOS = "ssl_" + "protocols"
HYB = "X25519" + "MLKEM768"
RING = "rustls::crypto::" + "ring"
AWS = "rustls::crypto::" + "aws_lc_rs"
TLS12_RS = "rustls::version::" + "TLS12"
TLS13_RS = "rustls::version::" + "TLS13"
P256K = "PKCS_ECDSA_" + "P256_SHA256"
P384K = "PKCS_ECDSA_" + "P384_SHA384"
PRIME = "prime" + "256v1"
SECP384 = "secp" + "384r1"
AGE = "age::" + "x25519"
SEAL = "crypto_box" + "_seal"
DALEK = "ed25519" + "_dalek"
CURVES = "Curve" + "Preferences"
MINV = "Min" + "Version"
ARGON = "argon" + "2"
PARAMS = "Params::" + "new"
NOTES_RS = 'const CURVE: &str = "P-' + '256";\n'       # nom de courbe seul : P-256 ambigu (hors appel reconnu)


def run(args, env=None, cwd=None):
    return subprocess.run([PY, "-I", *map(str, args)], capture_output=True, text=True, encoding="utf-8",
                          timeout=120, env=env or NO_PROFILE, cwd=cwd)


def write(root, rel, text):
    p = Path(root) / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


def load_security():
    spec = importlib.util.spec_from_file_location("kosmos_security_check", SECURITY)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


SEC = load_security()
pq = SEC.PQ


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.root = self.tmp / "proj"
        self.root.mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def rules(self, root=None):
        return [f["rule"] for f in SEC.collect(root or self.root)]

    def has(self, rule, rel, text):
        root = self.tmp / f"case-{len(list(self.tmp.iterdir()))}"
        write(root, rel, text)
        return rule in self.rules(root)


class RulesTest(Base):
    def test_tls_classic(self):
        self.assertTrue(self.has("pq-tls-classic", "nginx.conf", f"  {ECDH} {PRIME};\n"))
        self.assertFalse(self.has("pq-tls-classic", "nginx.conf", f"  {ECDH} {HYB}:X25519;\n"))
        self.assertTrue(self.has("pq-tls-classic", "nginx.conf", f"  {GROUPS} X25519:P-384;\n"))
        self.assertTrue(self.has("pq-tls-classic", "src/main.rs", f"let p = {RING}::default_provider();\n"))
        self.assertFalse(self.has("pq-tls-classic", "src/main.rs", f"let p = {AWS}::default_provider();\n"))
        self.assertTrue(self.has("pq-tls-classic", "Cargo.toml",
                                 '[dependencies]\nrustls = { version = "0.23", default-features = false, '
                                 'features = ["ring", "std"] }\n'))
        self.assertFalse(self.has("pq-tls-classic", "Cargo.toml",
                                  '[dependencies]\nrustls = { version = "0.23", features = ["aws_lc_rs"] }\n'))
        self.assertTrue(self.has("pq-tls-classic", "server.go",
                                 f"cfg := &tls.Config{{{CURVES}: []tls.CurveID{{tls.X25519}}}}\n"))
        self.assertFalse(self.has("pq-tls-classic", "server.go",
                                  f"cfg := &tls.Config{{{CURVES}: []tls.CurveID{{tls.{HYB}, tls.X25519}}}}\n"))
        self.assertTrue(self.has("pq-tls-classic", "server.js", "const o = { ecdh" "Curve: 'X25519' };\n"))
        self.assertFalse(self.has("pq-tls-classic", "server.js", f"const o = {{ ecdh" f"Curve: '{HYB}:X25519' }};\n"))

    def test_tls12(self):
        self.assertTrue(self.has("pq-tls12", "nginx.conf", f"{PROTOS} TLSv1.2 TLSv1.3;\n"))
        self.assertFalse(self.has("pq-tls12", "nginx.conf", f"{PROTOS} TLSv1.3;\n"))
        self.assertTrue(self.has("pq-tls12", "src/tls.rs", f"b.with_protocol_versions(&[&{TLS13_RS}, &{TLS12_RS}])\n"))
        self.assertTrue(self.has("pq-tls12", "server.go", f"c := tls.Config{{{MINV}: tls.VersionTLS12}}\n"))
        self.assertFalse(self.has("pq-tls12", "server.go", f"c := tls.Config{{{MINV}: tls.VersionTLS13}}\n"))
        self.assertTrue(self.has("pq-tls12", "server.ts", "const o = { min" "Version: 'TLSv1.2' };\n"))

    def test_asym_at_rest(self):
        self.assertTrue(self.has("pq-asym-at-rest", "src/vault.rs", f"let id = {AGE}::Identity::generate();\n"))
        self.assertTrue(self.has("pq-asym-at-rest", "vault.py", f"box = nacl_{SEAL}(data)\n"))
        self.assertFalse(self.has("pq-asym-at-rest", "src/vault.rs", "let c = XChaCha20Poly1305::new(&key);\n"))

    def test_sign_classic(self):
        self.assertTrue(self.has("pq-sign-classic", "src/update.rs",
                                 f"use {DALEK}::VerifyingKey;\nfn verify_update(b: &[u8]) {{}}\n"))
        self.assertFalse(self.has("pq-sign-classic", "src/chat.rs", f"use {DALEK}::SigningKey;\nfn hello() {{}}\n"))
        self.assertTrue(self.has("pq-sign-classic", "src-tauri/tauri.conf.json",
                                 '{"plugins": {"updater": {"pub' 'key": "dW50cnVzdGVk"}}}\n'))
        self.assertFalse(self.has("pq-sign-classic", "src/update.rs",
                                  f"use {DALEK}::VerifyingKey;\nuse ml_dsa::MlDsa65;\nfn verify_update() {{}}\n"))

    def test_ca_p256_and_p256(self):
        ca = f"let mut p = CertificateParams::default();\np.is_ca = IsCa::Ca(BasicConstraints::Unconstrained);\n" \
             f"let k = KeyPair::generate_for(&rcgen::{P256K})?;\n"
        self.assertTrue(self.has("pq-ca-p256", "src/ca.rs", ca))
        self.assertFalse(self.has("pq-ca-p256", "src/ca.rs", ca.replace(P256K, P384K)))
        self.assertTrue(self.has("pq-ca-p256", "make-ca.sh",
                                 f"openssl ecparam -name {PRIME} -genkey -out ca.key\n"))
        self.assertTrue(self.has("pq-p256", "src/key.rs", f"let k = KeyPair::generate_for(&rcgen::{P256K})?;\n"))
        self.assertFalse(self.has("pq-ca-p256", "src/key.rs", f"let k = KeyPair::generate_for(&rcgen::{P256K})?;\n"))

    def test_long_ca(self):
        self.assertTrue(self.has("pq-long-ca", "make-ca.sh",
                                 "openssl req -x509 -new -key ca.key -days 36" "50 -out ca.crt\n"))
        self.assertFalse(self.has("pq-long-ca", "make-ca.sh",
                                  "openssl req -x509 -new -key ca.key -days 365 -out ca.crt\n"))
        self.assertFalse(self.has("pq-long-ca", "make-cert.sh", "openssl x509 -req -in s.csr -days 36" "50 -out s.crt\n"))

    def test_argon2_low_memory(self):
        head = f"use {ARGON}::{{Argon2, Params}};\n"
        self.assertTrue(self.has("argon2-low-memory", "src/auth.rs", head + f"let p = {PARAMS}(19456, 2, 1, None)?;\n"))
        self.assertFalse(self.has("argon2-low-memory", "src/auth.rs", head + f"let p = {PARAMS}(65536, 3, 1, None)?;\n"))
        self.assertTrue(self.has("argon2-low-memory", "auth.js",
                                 f"import {ARGON} from '{ARGON}';\nawait {ARGON}.hash(p, {{ memory" "Cost: 4096 }});\n"))
        self.assertFalse(self.has("argon2-low-memory", "auth.js",
                                  f"import {ARGON} from '{ARGON}';\nawait {ARGON}.hash(p, {{ memory" "Cost: 2 ** 16 }});\n"))

    def test_pq_deploy_once_with_tls_server(self):
        write(self.root, "nginx.conf", f"server {{ listen 443 ssl; ssl_certificate a.pem; {ECDH} {HYB}:X25519; }}\n")
        write(self.root, "src/main.rs", "use axum_server::tls_rustls::RustlsConfig;\n")
        self.assertEqual(self.rules().count("pq-deploy"), 1)
        status = [f["status"] for f in SEC.collect(self.root) if f["rule"] == "pq-deploy"]
        self.assertEqual(status, ["needs_validation"])

    def test_pq_deploy_absent_without_tls_server(self):
        write(self.root, "index.html", "<html><body>ok</body></html>\n")
        self.assertNotIn("pq-deploy", self.rules())

    def test_findings_have_french_fix_and_cwe(self):
        write(self.root, "nginx.conf", f"{ECDH} {PRIME};\n")
        f = next(x for x in SEC.collect(self.root) if x["rule"] == "pq-tls-classic")
        self.assertEqual(f["status"], "candidate")
        self.assertIn(f["cwe"], ("CWE-327", "CWE-326", "CWE-324"))
        self.assertIn(HYB, f["fix"])

    def test_kosmos_itself_has_no_pq_candidate(self):
        found = [f for f in SEC.collect(SKILL) if f["rule"].startswith("pq-") and f["status"] == "candidate"
                 or f["rule"] == "argon2-low-memory"]
        self.assertEqual(found, [], found[:5])


class RequirementsTest(Base):
    def test_post_quantum_section_applied_by_default(self):
        out = self.tmp / "exigences.md"
        r = run([SECURITY, "requirements", "--intent", "dashboard", "--out", out])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        text = out.read_text(encoding="utf-8")
        for needle in ("## Post-quantique", "15 mars 2027", HYB, "ML-DSA", "Merkle", "appliqué par défaut",
                       "riposte"):
            self.assertIn(needle, text)

    def test_no_section_for_pure_mobile(self):
        r = run([SECURITY, "requirements", "--intent", "ios"])
        self.assertNotIn("## Post-quantique", r.stdout)


class MigrateBase(Base):
    def project(self):
        w = lambda rel, text: write(self.root, rel, text)  # noqa: E731
        w("deploy/nginx.conf", f"server {{\n    listen 443 ssl;\n    {ECDH} {PRIME};\n    {GROUPS} X25519;\n"
                               f"    {PROTOS} TLSv1.2 TLSv1.3;\n}}\n")
        w("src/main.rs", f"fn main() {{\n    let p = {RING}::default_provider();\n"
                         f"    let v = &[&{TLS13_RS}, &{TLS12_RS}];\n}}\n")
        w("Cargo.toml", '[package]\nname = "app"\n\n[dependencies]\n'
                        'rustls = { version = "0.23", default-features = false, features = ["ring", "std"] }\n'
                        f'{ARGON} = "0.5"\n')
        w("Cargo.lock", "# lock\n")
        w("server.go", f"package main\nvar c = tls.Config{{{CURVES}: []tls.CurveID{{tls.X25519, tls.CurveP256}}, "
                       f"{MINV}: tls.VersionTLS12}}\n")
        w("server.js", "const o = { ecdh" "Curve: 'X25519:P-256', min" "Version: 'TLSv1.2' };\n")
        w("src/ca.rs", f"fn ca() {{\n    p.is_ca = IsCa::Ca(BasicConstraints::Unconstrained);\n"
                       f"    let k = KeyPair::generate_for(&rcgen::{P256K})?;\n"
                       f"    p.not_after = now + time::Duration::days(3650);\n}}\n")
        w("scripts/make-ca.sh", f"#!/bin/sh\nopenssl ecparam -name {PRIME} -genkey -out ca.key\n"
                                "openssl req -x509 -new -key ca.key \\\n  -days 36" "50 -out ca.crt\n")
        w("src/auth.rs", f"use {ARGON}::Params;\nfn p() {{ let p = {PARAMS}(19456, 2, 1, None); }}\n")
        w("auth.js", f"import {ARGON} from '{ARGON}';\nawait {ARGON}.hash(p, {{ memory" "Cost: 4096 }});\n")
        w("src/key.go", "package main\nk, _ := ecdsa.GenerateKey(elliptic.P2" "56(), rand.Reader)\n")
        w("src/notes.rs", NOTES_RS)
        w("src/vault.rs", f"let id = {AGE}::Identity::generate();\n")
        return self.root

    def migrate(self, *extra, root=None):
        r = run([SECURITY, "migrate-pq", root or self.root, "--json", *extra])
        self.assertIn(r.returncode, (0, 2), r.stdout + r.stderr)
        return r, (json.loads(r.stdout) if r.stdout.strip().startswith("{") else None)

    def read(self, rel):
        return (self.root / rel).read_text(encoding="utf-8")

    def snapshot(self, root):
        return {p.relative_to(root).as_posix(): p.read_bytes() for p in Path(root).rglob("*") if p.is_file()}



class MigrateTest(MigrateBase):
    def test_writes_by_default_with_backup_report_and_second_pass(self):
        self.project()
        before = {rel: self.read(rel) for rel in ("deploy/nginx.conf", "src/main.rs")}
        r, data = self.migrate()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertGreater(len(data["rewrites"]), 0)
        nginx = self.read("deploy/nginx.conf")
        self.assertIn(f"    {ECDH} {HYB}:X25519;", nginx)
        self.assertIn(f"    {GROUPS} {HYB}:X25519;", nginx)
        self.assertIn(f"    {PROTOS} TLSv1.3;", nginx)
        main = self.read("src/main.rs")
        self.assertIn(f"{AWS}::default_provider()", main)
        self.assertNotIn(TLS12_RS, main)
        cargo = self.read("Cargo.toml")
        self.assertIn('"aws_lc_rs"', cargo)
        self.assertIn('"prefer-post-quantum"', cargo)
        self.assertNotIn('"ring"', cargo)
        go = self.read("server.go")
        self.assertIn(f"[]tls.CurveID{{tls.{HYB}, tls.X25519, tls.CurveP256}}", go)
        self.assertIn("tls.VersionTLS13", go)
        js = self.read("server.js")
        self.assertIn(f"'{HYB}:X25519'", js)
        self.assertIn("'TLSv1.3'", js)
        ca = self.read("src/ca.rs")
        self.assertIn(P384K, ca)
        self.assertIn("Duration::days(365)", ca)
        sh = self.read("scripts/make-ca.sh")
        self.assertIn(f"-name {SECP384}", sh)
        self.assertIn("-days 365", sh)
        self.assertIn("  -days 365 -out ca.crt\n", sh)          # la continuation « \ » reste valide
        self.assertIn("docs/security/migration-pq.md", sh)       # commentaire qui renvoie à la rotation
        self.assertIn(f"{PARAMS}(65536, 2, 1, None)", self.read("src/auth.rs"))
        self.assertIn("Cost: 65536", self.read("auth.js"))
        self.assertIn("elliptic." "P384()", self.read("src/key.go"))
        # sauvegardes
        bak = self.root / "docs" / "security" / "migration-pq" / "sauvegarde"
        for rel, text in before.items():
            self.assertEqual((bak / rel).read_text(encoding="utf-8"), text)
        report = self.read("docs/security/migration-pq.md")
        self.assertIn("Liste d'exécution", report)
        self.assertIn("coffre-aead", report)
        self.assertIn("src/notes.rs", report)          # ligne P-256 ambiguë → pour l'agent
        self.assertIn("cargo audit", report)
        self.assertIn("decisions.md", report)
        # second passage
        r2, data2 = self.migrate()
        self.assertEqual(data2["rewrites"], [])
        self.assertIn("rien à migrer", data2["message"])
        self.assertGreater(data2["open_items"], 0)

    def test_dry_run_changes_nothing(self):
        self.project()
        before = self.snapshot(self.root)
        r, data = self.migrate("--dry-run")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertGreater(len(data["rewrites"]), 0)
        self.assertEqual(self.snapshot(self.root), before)

    def test_compat_tls12_keeps_tls12(self):
        self.project()
        r, data = self.migrate("--compat-tls12")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn(f"{PROTOS} TLSv1.2 TLSv1.3;", self.read("deploy/nginx.conf"))
        self.assertIn("tls.VersionTLS12", self.read("server.go"))
        self.assertIn(f"{ECDH} {HYB}:X25519;", self.read("deploy/nginx.conf"))
        self.assertIn("--compat-tls12", self.read("docs/security/migration-pq.md"))
        self.assertTrue(data["kept"])

    def test_ambiguous_p256_untouched_and_listed(self):
        write(self.root, "src/notes.rs", NOTES_RS)
        write(self.root, "src/prose.rs", "// cette cle etait en P-" "256 avant la migration\n")
        write(self.root, "src/sign.rs", "let k = p" "256::ecdsa::SigningKey::random(&mut OsRng);\n")
        r, data = self.migrate()
        self.assertEqual(self.read("src/notes.rs"), NOTES_RS)
        self.assertNotIn("src/prose.rs", {m["path"] for m in data["manual"]})   # une mention en prose n'est pas un constat
        self.assertIn("p" "256::ecdsa", self.read("src/sign.rs"))
        paths = {m["path"] for m in data["manual"]}
        self.assertIn("src/notes.rs", paths)
        self.assertIn("src/sign.rs", paths)

    def test_raw_export_is_never_modified(self):
        self.project()
        write(self.root, "_ds_manifest.json", '{"design": true}')
        before = self.snapshot(self.root)
        r, _ = self.migrate()
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("copie rangée", r.stdout + r.stderr)
        self.assertEqual(self.snapshot(self.root), before)
        r, _ = self.migrate("--dry-run")
        self.assertEqual(self.snapshot(self.root), before)

    def test_etat_next_step_lists_execution(self):
        self.project()
        write(self.root, ".agents/memory/etat.md", "# État\n\n## Prochaine étape exacte\n- Écrire le backend\n\n"
                                                   "## Points de vigilance\n- rien\n")
        self.migrate()
        etat = self.read(".agents/memory/etat.md")
        nxt = etat.split("## Prochaine étape exacte\n", 1)[1].splitlines()
        self.assertTrue(nxt[0].startswith("- Migration post-quantique"), nxt[:2])
        self.assertIn("- Écrire le backend", etat)
        self.migrate()
        self.assertEqual(self.read(".agents/memory/etat.md").count("- Migration post-quantique"), 1)

    def test_checked_items_survive_a_second_pass(self):
        self.project()
        self.migrate()
        rep = self.root / "docs" / "security" / "migration-pq.md"
        text = rep.read_text(encoding="utf-8").replace("- [ ] **coffre-aead**", "- [x] **coffre-aead**", 1)
        rep.write_text(text + "", encoding="utf-8")
        _, data = self.migrate()
        self.assertIn("- [x] **coffre-aead**", rep.read_text(encoding="utf-8"))
        self.assertNotIn("coffre-aead", data["open_ids"])

    def test_backups_are_not_scanned(self):
        self.project()
        self.migrate()
        bak = [f for f in SEC.collect(self.root) if f["path"].startswith("docs/security/migration-pq/")]
        self.assertEqual(bak, [])

    def test_cli_relay(self):
        write(self.root, "nginx.conf", f"{ECDH} {PRIME};\n")
        r = subprocess.run(["node", str(CLI), "security", "migrate-pq", str(self.root), "--dry-run"],
                           capture_output=True, text=True, encoding="utf-8", timeout=120, env=NO_PROFILE)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn(HYB, r.stdout)
        self.assertIn(f"{ECDH} {PRIME};", (self.root / "nginx.conf").read_text(encoding="utf-8"))


class ReviewFixesTest(MigrateBase):
    """Régressions de la revue (tour 1)."""

    def test_1_p256_interop_and_verification_untouched(self):
        verify = "ECDSA_" + "P256_SHA256_ASN1"
        webauthn = f"// WebAuthn : passkeys ES256\nlet alg = &ring::signature::{verify};\n"
        vapid = "package push\n// VAPID (web push)\nk, _ := ecdh." "P2" "56().GenerateKey(rand.Reader)\n"
        plain = f"let alg = &ring::signature::{verify};\n"
        write(self.root, "src/passkey.rs", webauthn)
        write(self.root, "push/vapid.go", vapid)
        write(self.root, "src/verify.rs", plain)
        _, data = self.migrate()
        self.assertEqual(self.read("src/passkey.rs"), webauthn)
        self.assertEqual(self.read("push/vapid.go"), vapid)
        self.assertEqual(self.read("src/verify.rs"), plain)          # constante de vérification : ambiguë
        self.assertTrue({"src/passkey.rs", "push/vapid.go", "src/verify.rs"} <= {m["path"] for m in data["manual"]})

    def test_2_argon2_only_qualified_call_and_never_kdf(self):
        line = (f"let s = scrypt::{PARAMS}(15, 8, 1, 32)?; let a = {ARGON}::{PARAMS}(19456, 2, 1, None)?;\n")
        write(self.root, "src/hash.rs", f"use {ARGON};\nuse scrypt;\n" + line)
        kdf = f"use {ARGON}::{{Argon2, Params}};\nlet p = {PARAMS}(19456, 2, 1, None)?;\n" \
              "a.hash_password_into(pw, salt, &mut key)?; let c = XChaCha20Poly1305::new(&key);\n"
        write(self.root, "src/vault.rs", kdf)
        _, data = self.migrate()
        hashed = self.read("src/hash.rs")
        self.assertIn(f"scrypt::{PARAMS}(15, 8, 1, 32)", hashed)
        self.assertIn(f"{ARGON}::{PARAMS}(65536, 2, 1, None)", hashed)
        self.assertEqual(self.read("src/vault.rs"), kdf)              # Argon2 en KDF : jamais réécrit
        self.assertIn("src/vault.rs", {m["path"] for m in data["manual"]})
        self.assertIn("argon2-low-memory", self.rules())              # reste ❌ tant que l'agent ne l'a pas traité

    def test_2b_unattributed_params_is_ambiguous_not_dropped(self):
        glob = f"use {ARGON}::*;\nfn p() {{ let p = {PARAMS}(19456, 2, 1, None); }}\n"
        mixed = f"use {ARGON}::{{Argon2, Params}};\nuse scrypt::Params as S;\nlet p = {PARAMS}(19456, 2, 1, None);\n"
        write(self.root, "src/glob.rs", glob)
        write(self.root, "src/mixed.rs", mixed)
        found = [(f["path"], f["rule"]) for f in SEC.collect(self.root)]
        self.assertIn(("src/glob.rs", "argon2-low-memory"), found)       # jamais ✅ sans mesure
        self.assertIn(("src/mixed.rs", "argon2-low-memory"), found)
        _, data = self.migrate()
        self.assertEqual(self.read("src/glob.rs"), glob)                  # ambigu : jamais réécrit
        self.assertEqual(self.read("src/mixed.rs"), mixed)
        manual = {m["path"] for m in data["manual"] if m["rule"] == "argon2-low-memory"}
        self.assertEqual(manual, {"src/glob.rs", "src/mixed.rs"})

    def test_6b_rollback_explanation_not_duplicated(self):
        write(self.root, "nginx.conf", f"{ECDH} {PRIME};\n")
        for _ in range(3):
            self.migrate()
        report = self.read("docs/security/migration-pq.md")
        self.assertEqual(report.count("sauvegarde-<horodatage>/<chemin>"), 1)

    def _outside(self):
        out = self.tmp / "outside"
        write(out, "shared.conf", f"{ECDH} {PRIME};\n")
        return out

    def test_3a_symlinked_file_is_not_followed(self):
        out = self._outside()
        try:
            os.symlink(out / "shared.conf", self.root / "linked.conf")
        except (OSError, NotImplementedError) as e:
            self.skipTest(f"lien symbolique impossible ici : {e}")
        self.migrate()
        self.assertEqual((out / "shared.conf").read_text(encoding="utf-8"), f"{ECDH} {PRIME};\n")
        self.assertFalse((self.root / "docs" / "security" / "migration-pq" / "sauvegarde" / "linked.conf").exists())

    def test_3c_outside_guard_flags_links(self):
        # Sans privilège de lien symbolique : on simule le drapeau pour vérifier la garde elle-même.
        from unittest import mock
        write(self.root, "a.conf", "x\n")
        write(self.root, "sub/b.conf", "x\n")
        pq = SEC.PQ
        with mock.patch.object(pq.Path, "is_symlink", lambda p: p.name in ("a.conf", "sub")):
            self.assertTrue(pq.outside(self.root, self.root / "a.conf"))
            self.assertTrue(pq.outside(self.root, self.root / "sub" / "b.conf"))   # dossier parent = lien
        self.assertFalse(pq.outside(self.root, self.root / "a.conf"))

    def test_3b_junction_is_not_followed(self):
        if os.name != "nt":
            self.skipTest("jonction : Windows seulement")
        out = self._outside()
        r = subprocess.run(["cmd", "/c", "mklink", "/J", str(self.root / "linked"), str(out)], capture_output=True)
        if r.returncode != 0:
            self.skipTest("mklink /J indisponible")
        self.migrate()
        self.assertEqual((out / "shared.conf").read_text(encoding="utf-8"), f"{ECDH} {PRIME};\n")

    def test_4_third_party_files_are_not_rewritten(self):
        kit = f"openssl ecparam -name {PRIME} -genkey -out ca.key\n"
        write(self.root, ".claude/skills/kit/gen.sh", kit)
        write(self.root, ".agents/hooks/x.conf", f"{ECDH} {PRIME};\n")
        write(self.root, "third_party/lib/tls.conf", f"{ECDH} {PRIME};\n")
        write(self.root, "nginx.conf", f"{ECDH} {PRIME};\n")
        _, data = self.migrate()
        self.assertEqual(self.read(".claude/skills/kit/gen.sh"), kit)
        self.assertEqual(self.read(".agents/hooks/x.conf"), f"{ECDH} {PRIME};\n")
        self.assertEqual(self.read("third_party/lib/tls.conf"), f"{ECDH} {PRIME};\n")
        self.assertIn(HYB, self.read("nginx.conf"))
        self.assertIn(".claude/skills/kit/gen.sh", {t["path"] for t in data["third_party"]})
        self.assertIn("non migré (tiers)", self.read("docs/security/migration-pq.md"))
        r = run([SECURITY, "foundations", self.root, "--json"])
        found = json.loads(r.stdout)
        self.assertEqual([t for t in found["items"]["❌"] if ".claude/" in t or "third_party/" in t], [])
        self.assertTrue([t for t in found["items"]["⚠️"] if ".claude/skills/kit/gen.sh" in t])

    def test_5_bat_comment_on_its_own_line(self):
        write(self.root, "make-ca.bat", "openssl req -x509 -new -key ca.key -days 36" "50 -out ca.crt\r\n")
        self.migrate()
        lines = self.read("make-ca.bat").splitlines()
        cmd = next(x for x in lines if x.startswith("openssl"))
        self.assertNotIn("REM", cmd)
        self.assertIn("-days 365 ", cmd)
        self.assertTrue(lines[lines.index(cmd) - 1].startswith("REM "), lines)

    def test_6_second_rewrite_backs_up_the_edited_state(self):
        write(self.root, "nginx.conf", f"{ECDH} {PRIME};\n")
        self.migrate()
        edited = self.read("nginx.conf") + "# ajout de l'utilisateur\n" + f"{PROTOS} TLSv1.2;\n"
        write(self.root, "nginx.conf", edited)
        _, data = self.migrate()
        mig = self.root / "docs" / "security" / "migration-pq"
        self.assertEqual((mig / "sauvegarde" / "nginx.conf").read_text(encoding="utf-8"), f"{ECDH} {PRIME};\n")
        dated = [p for p in mig.glob("sauvegarde-*/nginx.conf")]
        self.assertEqual(len(dated), 1, dated)
        self.assertEqual(dated[0].read_text(encoding="utf-8"), edited)
        self.assertIn("sauvegarde-", self.read("docs/security/migration-pq.md"))

    def test_bom_first_line_is_migrated(self):
        (self.root / "nginx.conf").write_bytes(("\ufeff" + f"{ECDH} {PRIME};\n").encode("utf-8"))
        self.migrate()
        raw = (self.root / "nginx.conf").read_bytes().decode("utf-8")
        self.assertEqual(raw, "\ufeff" + f"{ECDH} {HYB}:X25519;\n")


class FoundationsTest(MigrateBase):
    def foundations(self):
        r = run([SECURITY, "foundations", self.root, "--json"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return json.loads(r.stdout)

    def test_block_before_and_ok_after_migration(self):
        write(self.root, "deploy/nginx.conf", f"server {{\n    {ECDH} {PRIME};\n    {PROTOS} TLSv1.2 TLSv1.3;\n}}\n")
        write(self.root, "src/auth.rs", f"use {ARGON}::Params;\nfn p() {{ let p = {PARAMS}(19456, 2, 1, None); }}\n")
        data = self.foundations()
        block = " ".join(data["items"]["❌"])
        self.assertIn("deploy/nginx.conf:2", block)
        self.assertIn("src/auth.rs:2", block)
        self.assertIn("migrate-pq", block + " ".join(data.get("port", [])))
        ok = " ".join(data["items"]["✅"])
        self.assertNotIn("post-quantique", ok.lower())
        self.migrate()
        data = self.foundations()
        self.assertEqual([t for t in data["items"]["❌"] if "nginx" in t or "auth.rs" in t], [])
        self.assertIn("post-quantique", " ".join(data["items"]["✅"]).lower())

    def test_compat_tls12_is_a_warning(self):
        write(self.root, "deploy/nginx.conf", f"server {{\n    {ECDH} {PRIME};\n    {PROTOS} TLSv1.2 TLSv1.3;\n}}\n")
        self.migrate("--compat-tls12")
        data = self.foundations()
        self.assertEqual([t for t in data["items"]["❌"] if "nginx" in t], [])
        self.assertIn("compat-tls12", " ".join(data["items"]["⚠️"]))



# --- Tâche 8 : RSA, JWT, famille « crypto », socle de sécurité (fragments assemblés, voir l'en-tête)
RSA_K = "rsa" + ":"
RSA_PRIV = "RsaPrivate" + "Key::new"
PKCS_ENC = "Pkcs1v15" + "Encrypt"
PKCS_PAD = "RSA_PKCS1" + "_PADDING"
ALG_RS = "RS" + "256"
ALG_ES = "ES" + "256"
MODLEN = "modulus" + "Length"
ARGON_DEF = "Argon2::" + "default()"
GO_TLS10 = "tls.Version" + "TLS10"
PY_TLS11 = "ssl.TLSVersion." + "TLSv1_1"
NOT_AFTER = "not_" + "after"
SOCLE_BLOCKS = ("Authentification", "Données", "Code et API", "Chaîne et infrastructure", "Journalisation")


class CryptoRulesTest(Base):
    def test_rsa_weak(self):
        self.assertTrue(self.has("pq-rsa-weak", "gen.sh", f"openssl req -newkey {RSA_K}2048 -nodes -keyout k.pem\n"))
        self.assertTrue(self.has("pq-rsa-weak", "gen2.sh", f"openssl genpkey -algorithm RSA -newkey {RSA_K}1024\n"))
        self.assertTrue(self.has("pq-rsa-weak", "src/key.rs", f"let k = {RSA_PRIV}(&mut rng, 2048)?;\n"))
        self.assertTrue(self.has("pq-rsa-weak", "key.js",
                                 f"generateKeyPair('rsa', {{ {MODLEN}: 2048 }}, cb);\n"))
        self.assertTrue(self.has("pq-rsa-weak", "Key.cs", "var rsa = RSA.Create();\nrsa.Key" "Size = 2048;\n"))
        self.assertFalse(self.has("pq-rsa-weak", "gen.sh", f"openssl req -newkey {RSA_K}3072 -nodes -keyout k.pem\n"))
        self.assertFalse(self.has("pq-rsa-weak", "src/key.rs", f"let k = {RSA_PRIV}(&mut rng, 4096)?;\n"))
        # une taille lue ou contrôlée (clé existante) n'est pas une génération
        self.assertFalse(self.has("pq-rsa-weak", "src/check.rs", "if key.size() * 8 < 2048 { return Err(e); }\n"))

    def test_rsa_ca_is_ca_rule(self):
        ca = f"openssl req -x509 -newkey {RSA_K}2048 -days 365 -keyout ca.key -out ca.crt\n"
        self.assertTrue(self.has("pq-ca-p256", "make-ca.sh", ca))
        self.assertFalse(self.has("pq-rsa-weak", "make-ca2.sh", ca))

    def test_rsa_encrypt(self):
        self.assertTrue(self.has("pq-rsa-encrypt", "src/box.rs", f"let c = pk.encrypt(&mut rng, {PKCS_ENC}, &m)?;\n"))
        self.assertTrue(self.has("pq-rsa-encrypt", "box.js",
                                 f"crypto.publicEncrypt({{ key, padding: crypto.constants.{PKCS_PAD} }}, buf);\n"))
        self.assertFalse(self.has("pq-rsa-encrypt", "src/box.rs",
                                  "let c = pk.encrypt(&mut rng, Oaep::new::<Sha256>(), &m)?;\n"))

    def test_jwt_classic_only_when_signed_by_the_app(self):
        self.assertTrue(self.has("pq-jwt-classic", "auth.js",
                                 f"const t = jwt.sign(claims, key, {{ algorithm: '{ALG_RS}', expiresIn: '10m' }});\n"))
        self.assertTrue(self.has("pq-jwt-classic", "src/token.rs",
                                 f"let t = encode(&Header::new(Algorithm::{ALG_ES}), &c, &k)?;\n"))
        self.assertTrue(self.has("pq-jwt-classic", "opts.js",
                                 f"const opts = {{ algorithm: '{ALG_ES}', expiresIn: '5m' }};\n"
                                 "const t = jwt.sign(claims, key, opts);\n"))
        self.assertTrue(self.has("pq-jwt-classic", "token.py",
                                 'tok = jwt.encode(payload, key, algorithm="Ed' 'DSA")\n'))
        gh = (f"// webhook GitHub : vérification du jeton\n"
              f"const c = jwt.verify(token, githubKey, {{ algorithms: ['{ALG_RS}'] }});\n")
        self.assertFalse(self.has("pq-jwt-classic", "github.js", gh))
        self.assertFalse(self.has("pq-jwt-classic", "src/check.rs",
                                  f"let v = Validation::new(Algorithm::{ALG_RS});\n"))

    def test_jwt_imposed_by_a_third_party_is_followed_not_blocking(self):
        app = (f"// jeton de l'application GitHub (RS256 imposé par GitHub)\n"
               f"let t = encode(&Header::new(Algorithm::{ALG_RS}), &claims, &github_app_key)?;\n")
        write(self.root, "src/github_app.rs", app)
        found = {f["rule"]: f["status"] for f in SEC.collect(self.root) if f["path"] == "src/github_app.rs"}
        self.assertNotIn("pq-jwt-classic", found)
        self.assertEqual(found.get("pq-jwt-third"), "needs_validation")

    def test_argon2_default_detected(self):
        line = f"let h = {ARGON_DEF}.hash_password(pw.as_bytes(), &salt)?;\n"
        self.assertTrue(self.has("argon2-low-memory", "src/auth.rs", f"use {ARGON}::Argon2;\n" + line))

    def test_tls_old(self):
        self.assertTrue(self.has("crypto-tls-old", "server.go", f"c := tls.Config{{{MINV}: {GO_TLS10}}}\n"))
        self.assertTrue(self.has("crypto-tls-old", "srv.py", f"ctx.minimum_version = {PY_TLS11}\n"))
        self.assertTrue(self.has("crypto-tls-old", "src/tls.rs",
                                 "b.set_min_proto_version(Some(SslVersion::" "TLS1))?;\n"))
        self.assertTrue(self.has("crypto-tls-old", "nginx.conf", f"{PROTOS} TLSv1 TLSv1.1 TLSv1.2;\n"))
        self.assertFalse(self.has("crypto-tls-old", "nginx.conf", f"{PROTOS} TLSv1.2 TLSv1.3;\n"))
        self.assertFalse(self.has("crypto-tls-old", "srv.py", "ctx.minimum_version = ssl.TLSVersion." "TLSv1_3\n"))

    def test_rcgen_long_validity(self):
        self.assertTrue(self.has("crypto-cert-long", "src/cert.rs",
                                 f"p.{NOT_AFTER} = now + time::Duration::days(825);\n"))
        self.assertFalse(self.has("crypto-cert-long", "src/cert.rs",
                                  f"p.{NOT_AFTER} = now + time::Duration::days(90);\n"))
        self.assertTrue(self.has("crypto-cert-long", "src/cert2.rs",
                                 f"p.{NOT_AFTER} = rcgen::date_time_ymd(2099, 1, 1);\n"))

    def test_kosmos_itself_has_no_crypto_candidate(self):
        found = [f for f in SEC.collect(SKILL) if f["rule"].startswith("crypto-") or f["rule"] == "pq-jwt-third"]
        self.assertEqual(found, [], found[:5])


class CryptoMigrateTest(MigrateBase):
    def test_rsa_rewritten_to_3072_and_agent_items(self):
        write(self.root, "gen.sh", f"openssl req -newkey {RSA_K}2048 -nodes -keyout k.pem -out k.csr\n")
        write(self.root, "src/key.rs", f"let k = {RSA_PRIV}(&mut rng, 2048)?;\n")
        write(self.root, "key.js", f"generateKeyPair('rsa', {{ {MODLEN}: 2048 }}, cb);\n")
        write(self.root, "make-ca.sh", f"openssl req -x509 -newkey {RSA_K}2048 -days 365 -keyout ca.key -out ca.crt\n")
        write(self.root, "src/check.rs", "if key.size() * 8 < 2048 { return Err(e); }\n")
        enc = f"let c = pk.encrypt(&mut rng, {PKCS_ENC}, &m)?;\n"
        write(self.root, "src/box.rs", enc)
        jw = f"const t = jwt.sign(claims, key, {{ algorithm: '{ALG_RS}' }});\n"
        write(self.root, "auth.js", jw)
        r, data = self.migrate()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn(f"{RSA_K}3072", self.read("gen.sh"))
        self.assertIn(f"{RSA_PRIV}(&mut rng, 3072)", self.read("src/key.rs"))
        self.assertIn(f"{MODLEN}: 3072", self.read("key.js"))
        self.assertIn(f"{RSA_K}3072", self.read("make-ca.sh"))
        self.assertEqual(self.read("src/check.rs"), "if key.size() * 8 < 2048 { return Err(e); }\n")
        self.assertEqual(self.read("src/box.rs"), enc)               # jamais réécrit : agent
        self.assertEqual(self.read("auth.js"), jw)
        manual = {(m["path"], m["rule"]) for m in data["manual"]}
        self.assertIn(("src/box.rs", "pq-rsa-encrypt"), manual)
        self.assertIn(("auth.js", "pq-jwt-classic"), manual)
        report = self.read("docs/security/migration-pq.md")
        for iid in ("rsa-pq", "rsa-chiffrement", "jwt-pq", "pki-courte"):
            self.assertIn(f"**{iid}**", report)
        _, data2 = self.migrate()
        self.assertEqual(data2["rewrites"], [])

    def test_jwt_third_party_listed_as_followed(self):
        app = (f"// jeton de l'application GitHub\n"
               f"let t = encode(&Header::new(Algorithm::{ALG_RS}), &claims, &github_app_key)?;\n")
        write(self.root, "src/github_app.rs", app)
        _, data = self.migrate()
        self.assertEqual(self.read("src/github_app.rs"), app)
        self.assertNotIn("src/github_app.rs", {m["path"] for m in data["manual"]})
        suivi = self.read("docs/security/migration-pq.md").split("## Hors de contrôle", 1)[1]
        self.assertIn("src/github_app.rs:2", suivi)

    def test_rsa_in_interop_file_is_ambiguous(self):
        text = f"// clé de signature des JWT\nlet k = {RSA_PRIV}(&mut rng, 2048)?;\n"
        write(self.root, "src/jwt_key.rs", text)
        _, data = self.migrate()
        self.assertEqual(self.read("src/jwt_key.rs"), text)
        self.assertIn(("src/jwt_key.rs", "pq-rsa-weak"), {(m["path"], m["rule"]) for m in data["manual"]})

    def test_argon2_default_rewritten_only_when_certain(self):
        sure = f"use {ARGON}::Argon2;\nlet h = {ARGON_DEF}.hash_password(pw.as_bytes(), &salt)?;\n"
        unsure = f"use {ARGON}::Argon2;\nlet a = {ARGON_DEF};\n"
        kdf = (f"use {ARGON}::Argon2;\n{ARGON_DEF}.hash_password_into(pw, salt, &mut key)?;\n"
               "let c = XChaCha20Poly1305::new(&key);\n")
        write(self.root, "src/auth.rs", sure)
        write(self.root, "src/maybe.rs", unsure)
        write(self.root, "src/vault.rs", kdf)
        _, data = self.migrate()
        auth = self.read("src/auth.rs")
        self.assertNotIn(ARGON_DEF, auth)
        self.assertIn("65536", auth)
        self.assertIn("Argon2id", auth)
        self.assertEqual(self.read("src/maybe.rs"), unsure)
        self.assertEqual(self.read("src/vault.rs"), kdf)
        manual = {m["path"] for m in data["manual"] if m["rule"] == "argon2-low-memory"}
        self.assertEqual(manual, {"src/maybe.rs", "src/vault.rs"})
        _, data2 = self.migrate()
        self.assertEqual(data2["rewrites"], [])

    def test_tls_old_goes_to_13_and_compat_never_keeps_10(self):
        write(self.root, "server.go", f"package main\nvar c = tls.Config{{{MINV}: {GO_TLS10}}}\n")
        write(self.root, "srv.py", f"ctx.minimum_version = {PY_TLS11}\n")
        self.migrate()
        self.assertIn("tls.VersionTLS13", self.read("server.go"))
        self.assertIn("ssl.TLSVersion.TLSv1_3", self.read("srv.py"))
        other = self.tmp / "compat"
        write(other, "server.go", f"package main\nvar c = tls.Config{{{MINV}: {GO_TLS10}}}\n")
        self.migrate("--compat-tls12", root=other)
        self.assertIn("tls.VersionTLS12", (other / "server.go").read_text(encoding="utf-8"))

    def test_rsa_ca_with_long_lifetime_both_rewritten(self):
        write(self.root, "make-ca.sh", f"openssl req -x509 -newkey {RSA_K}2048 -days 36" "50 -keyout ca.key -out ca.crt\n")
        self.migrate()
        sh = self.read("make-ca.sh")
        self.assertIn(f"{RSA_K}3072", sh)
        self.assertIn("-days 365 ", sh)
        self.assertIn("migration-pq.md", sh)

    def test_rcgen_validity_listed_never_rewritten(self):
        text = f"p.{NOT_AFTER} = now + time::Duration::days(825);\n"
        write(self.root, "src/cert.rs", text)
        _, data = self.migrate()
        self.assertEqual(self.read("src/cert.rs"), text)          # un certificat stocké expirerait en 90 jours
        self.assertIn(("src/cert.rs", "crypto-cert-long"), {(m["path"], m["rule"]) for m in data["manual"]})
        self.assertIn("**certificats-courts**", self.read("docs/security/migration-pq.md"))


class SocleRequirementsTest(Base):
    def requirements(self, intent):
        out = self.tmp / f"exigences-{intent}.md"
        r = run([SECURITY, "requirements", "--intent", intent, "--out", out])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return out.read_text(encoding="utf-8")

    def test_dashboard_has_the_five_blocks_and_tls13(self):
        text = self.requirements("dashboard")
        for block in SOCLE_BLOCKS:
            self.assertIn(f"### {block}", text)
        self.assertIn("TLS 1.3", text)
        self.assertNotIn("TLS 1.2+", text)
        self.assertIn("liste d'exécution", text.lower())
        self.assertIn("**auth-mfa**", text)
        self.assertIn("Preuve", text)
        self.assertIn("needs_validation", text)          # WAF, en-têtes servis, segmentation

    def test_backend_has_operations_and_72h(self):
        text = self.requirements("backend")
        self.assertIn("Exploitation et conformité", text)
        self.assertIn("RGPD : 72 h à l'autorité (art. 33)", text)
        self.assertIn("nLPD : au PFPDT dans les meilleurs délais (art. 24)", text)
        self.assertIn("ssh-mldsa44-ed25519", text)
        self.assertIn("RSA", text)                          # famille crypto
        self.assertIn("90 jours", text)

    def test_no_duplicate_items(self):
        text = self.requirements("dashboard")
        items = [x.split("—")[0].strip() for x in text.splitlines() if x.startswith("- [ ] ")]
        self.assertEqual(len(items), len(set(items)), [x for x in items if items.count(x) > 1])
        self.assertEqual(text.count("Argon2id"), 1)
        self.assertEqual(text.count("72 h"), 1)

    def test_asvs_5_ids_with_old_id_in_parentheses(self):
        text = self.requirements("dashboard")
        self.assertIn("ASVS 5.0.0", text)
        self.assertIn("V11.4.2 (4.0.3 : V2.4.1)", text)
        for folder in ("scripts", "references"):
            for f in (SKILL / folder).iterdir():
                if f.suffix not in (".py", ".md"):
                    continue
                body = f.read_text(encoding="utf-8")
                for i in [i for i in range(len(body)) if body.startswith("4.0.3", i)]:
                    self.assertEqual(body[i - 1:i], "(", f"{f.name} : « 4.0.3 » seul près de « {body[i-30:i+20]} »")

    def test_rerun_keeps_ticked_items_and_their_proof(self):
        out = self.tmp / "exigences.md"
        run([SECURITY, "requirements", "--intent", "backend", "--out", out])
        text = out.read_text(encoding="utf-8")
        block = text.split("- [ ] **auth-mfa**", 1)[1].split("\n- [ ] ", 1)[0]
        done = block.replace("à remplir par l'agent", "cargo test mfa → 3 tests ok")
        out.write_text(text.replace("- [ ] **auth-mfa**" + block, "- [x] **auth-mfa**" + done), encoding="utf-8")
        run([SECURITY, "requirements", "--intent", "backend", "--out", out])
        again = out.read_text(encoding="utf-8")
        self.assertIn("- [x] **auth-mfa**", again)
        self.assertIn("cargo test mfa → 3 tests ok", again)
        self.assertIn("- [ ] **auth-sessions**", again)

    def test_no_socle_for_pure_mobile(self):
        r = run([SECURITY, "requirements", "--intent", "ios"])
        self.assertNotIn("Socle de sécurité", r.stdout)


class SocleFoundationsTest(MigrateBase):
    def backend(self):
        write(self.root, "Cargo.toml", '[package]\nname = "api"\n\n[dependencies]\naxum = "0.8"\n')
        write(self.root, "Cargo.lock", "# lock\n")

    def foundations(self):
        r = run([SECURITY, "foundations", self.root, "--json"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return json.loads(r.stdout)

    def exigences(self):
        r = run([SECURITY, "requirements", "--intent", "backend", "--out",
                 self.root / "docs" / "security" / "exigences.md"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return self.root / "docs" / "security" / "exigences.md"

    def test_backend_without_socle_is_blocking(self):
        self.backend()
        block = " ".join(self.foundations()["items"]["❌"])
        self.assertIn("socle", block.lower())
        self.assertIn("requirements", block)

    def test_open_item_blocks_and_checked_with_proof_clears(self):
        self.backend()
        path = self.exigences()
        data = self.foundations()
        block = " ".join(data["items"]["❌"])
        self.assertIn("auth-mfa", block)
        self.assertNotIn("chaine-waf", block)                     # dépend du déploiement : jamais ❌, jamais ✅
        self.assertNotIn("socle", " ".join(data["items"]["✅"]).lower())
        text = path.read_text(encoding="utf-8")
        lines, out, deploy = text.splitlines(), [], False
        for line in lines:
            if line.startswith("- [ ] **"):
                deploy = "needs_validation" in line
                if not deploy:
                    line = line.replace("- [ ] ", "- [x] ", 1)
            elif line.startswith("  - Preuve") and not deploy:
                line = "  - Preuve (commande de test et résultat) : cargo test socle → ok"
            out.append(line)
        path.write_text("\n".join(out) + "\n", encoding="utf-8")
        data = self.foundations()
        self.assertEqual([t for t in data["items"]["❌"] if "socle" in t.lower()], [])
        self.assertNotIn("socle", " ".join(data["items"]["✅"]).lower())   # points de déploiement non vérifiés

    def test_checked_without_proof_is_blocking(self):
        self.backend()
        path = self.exigences()
        text = path.read_text(encoding="utf-8").replace("- [ ] **auth-mfa**", "- [x] **auth-mfa**", 1)
        path.write_text(text, encoding="utf-8")
        block = " ".join(self.foundations()["items"]["❌"])
        self.assertIn("auth-mfa", block)
        self.assertIn("preuve", block.lower())

    def test_no_backend_no_socle_block_and_no_false_ok(self):
        write(self.root, "index.html", "<html><body>ok</body></html>\n")
        data = self.foundations()
        self.assertEqual([t for t in data["items"]["❌"] if "socle" in t.lower()], [])
        self.assertNotIn("socle", " ".join(data["items"]["✅"]).lower())


# --- Tâche 8, revue 1 : sondes du relecteur (fragments assemblés, voir l'en-tête)
GENRSA = "openssl gen" + "rsa"
KEYSIZE = "key_" + "size"
GEN_PRIV = "generate_private" + "_key"
SIGNJWT = "Sign" + "JWT"
PY_MIN = "ctx.minimum_" + "version = ssl.TLSVersion."
PY_MAX = "ctx.maximum_" + "version = ssl.TLSVersion."
MAXV = "Max" + "Version"


class ReviewRound1Test(MigrateBase):
    def manual(self, data):
        return {(m["path"], m["line"], m["rule"]): m["reason"] for m in data["manual"]}

    def test_1_genrsa_takes_only_its_own_size(self):
        text = (f"{GENRSA} -out key.pem && chmod 640 key.pem\n"
                f"{GENRSA} -out key2.pem 2048\n")
        write(self.root, "gen.sh", text)
        _, data = self.migrate()
        sh = self.read("gen.sh").splitlines()
        self.assertIn("chmod 640 key.pem", sh[0])                    # jamais « chmod 3072 »
        self.assertEqual(sh[1], f"{GENRSA} -out key2.pem 3072")
        self.assertIn(("gen.sh", 1, "pq-rsa-weak"), self.manual(data))   # taille par défaut : pour l'agent

    def test_2_key_size_threshold_never_rewritten(self):
        text = ("from cryptography.hazmat.primitives.asymmetric import rsa\n"
                f"def check_peer(pub, {KEYSIZE}=2048):\n"
                f"    return pub.{KEYSIZE} >= {KEYSIZE}\n"
                f"priv = rsa.{GEN_PRIV}(public_exponent=65537, {KEYSIZE}=2048)\n")
        write(self.root, "keys.py", text)
        multi = f"const k = generateKeyPairSync('rsa', {{\n  {MODLEN}: 2048,\n}});\n"
        write(self.root, "keys.js", multi)
        _, data = self.migrate()
        py = self.read("keys.py").splitlines()
        self.assertEqual(py[1], f"def check_peer(pub, {KEYSIZE}=2048):")
        self.assertIn(f"{KEYSIZE}=3072)", py[3])
        self.assertNotIn(("keys.py", 2, "pq-rsa-weak"), self.manual(data))
        self.assertEqual(self.read("keys.js"), multi)                # appel sur une autre ligne : pour l'agent
        self.assertIn(("keys.js", 2, "pq-rsa-weak"), self.manual(data))

    def test_3_incident_notice_gdpr_and_nlpd(self):
        out = self.tmp / "exigences.md"
        run([SECURITY, "requirements", "--intent", "backend", "--out", out])
        text = out.read_text(encoding="utf-8")
        self.assertIn("RGPD : 72 h à l'autorité (art. 33) ; nLPD : au PFPDT dans les meilleurs délais (art. 24)", text)
        for f in ("references/security.md", "CHANGELOG.md"):
            body = (SKILL / f).read_text(encoding="utf-8")
            self.assertNotIn("72 h, nLPD", body)
            self.assertNotIn("72 h notice, records of processing, nLPD", body)

    def test_4_provider_in_comment_or_inside_a_word_is_app_issued(self):
        g = ("// users log in with Google; we then issue our own session token\n"
             f"const t = jwt.sign({{ sub: u.id }}, privateKey, {{ algorithm: '{ALG_RS}', expiresIn: '10m' }});\n")
        write(self.root, "token.js", g)
        write(self.root, "w.js", f"// pineapple shop\nconst {{ {SIGNJWT} }} = require('jose');\n"
                                 f"const t = await new {SIGNJWT}({{}}).setProtectedHeader({{ alg: '{ALG_ES}' }})"
                                 ".sign(key);\n")
        write(self.root, "push.js", f"const t = jwt.sign({{ aud: origin, sub: vapidSubject }}, vapidKey, "
                                    f"{{ algorithm: '{ALG_ES}' }});\n")
        _, data = self.migrate()
        man = self.manual(data)
        self.assertIn("tiers possible", man[("token.js", 2, "pq-jwt-classic")])
        reason = man[("w.js", 3, "pq-jwt-classic")]
        self.assertNotIn("tiers possible", reason)
        self.assertIn("JWT signé ici : sessions serveur ou jetons opaques, sinon RS384/ES384", reason)
        self.assertIn("push.js", {w["path"] for w in data["watch"]})

    def test_5_cert_duration_and_fixed_date_are_manual(self):
        text = (f"params.{NOT_AFTER} = date_time_ymd(2099, 1, 1);\n"
                f"params.{NOT_AFTER} = OffsetDateTime::now_utc() + Duration::days(3650);\n")
        write(self.root, "src/c.rs", text)
        _, data = self.migrate()
        self.assertEqual(self.read("src/c.rs"), text)
        self.assertEqual({k for k in self.manual(data) if k[0] == "src/c.rs"},
                         {("src/c.rs", 1, "crypto-cert-long"), ("src/c.rs", 2, "crypto-cert-long")})

    def test_6_minimum_never_raised_above_maximum(self):
        py = f"import ssl\n{PY_MIN}TLSv1\n{PY_MAX}TLSv1_2\n"
        go = f"package main\nvar c = tls.Config{{{MINV}: tls.VersionTLS12, {MAXV}: tls.VersionTLS12}}\n"
        js = "const o = { min" "Version: 'TLSv1.2', max" "Version: 'TLSv1.2' };\n"
        write(self.root, "tls.py", py)
        write(self.root, "server.go", go)
        write(self.root, "server.js", js)
        _, data = self.migrate()
        self.assertEqual(self.read("tls.py"), py)
        self.assertEqual(self.read("server.go"), go)
        self.assertEqual(self.read("server.js"), js)
        man = self.manual(data)
        self.assertIn("maximale", man[("tls.py", 2, "crypto-tls-old")])
        self.assertIn(("server.go", 2, "pq-tls12"), man)
        self.assertIn(("server.js", 1, "pq-tls12"), man)

    def backend(self):
        write(self.root, "Cargo.toml", '[package]\nname = "api"\n\n[dependencies]\naxum = "0.8"\n')
        write(self.root, "Cargo.lock", "# lock\n")

    def foundations(self):
        r = run([SECURITY, "foundations", self.root, "--json"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return json.loads(r.stdout)

    def test_7_removed_socle_items_are_blocking(self):
        self.backend()
        write(self.root, "docs/security/exigences.md",
              "# Exigences\n\n## Socle de sécurité — liste d'exécution\n\n### Authentification\n\n"
              "- [x] **auth-mfa** — MFA\n  - Preuve (commande de test et résultat) : cargo test mfa → ok\n")
        block = " ".join(self.foundations()["items"]["❌"])
        self.assertIn("auth-sessions", block)
        self.assertIn("point retiré", block)
        self.assertNotIn("auth-mfa", block)

    def test_8_socle_exception_only_when_only_socle_blocks(self):
        self.backend()
        run([SECURITY, "requirements", "--intent", "backend", "--out",
             self.root / "docs" / "security" / "exigences.md"])
        data = self.foundations()
        self.assertTrue(data["socle_exception"])
        report = self.read("docs/security/fondations.md")
        self.assertIn(data["backend_rule"], report)
        self.assertIn("socle", data["backend_rule"])
        r = run([SECURITY, "foundations", self.root])
        self.assertIn(data["backend_rule"], r.stdout)
        write(self.root, "deploy/nginx.conf", f"server {{\n    {ECDH} {PRIME};\n}}\n")      # ❌ « pq » en plus
        data = self.foundations()
        self.assertFalse(data["socle_exception"])
        self.assertIn("aucune tâche backend", data["backend_rule"])
        self.assertNotIn("sauf", data["backend_rule"])
        self.assertIn(data["backend_rule"], self.read("docs/security/fondations.md"))
        r = run([SECURITY, "foundations", self.root])
        self.assertIn(data["backend_rule"], r.stdout)

    def test_9_vitrine_socle_only_with_a_backend(self):
        site = self.tmp / "site"
        write(site, "index.html", "<html></html>\n")
        out = site / "docs" / "security" / "exigences.md"
        run([SECURITY, "requirements", "--intent", "vitrine", "--out", out])
        text = out.read_text(encoding="utf-8")
        self.assertNotIn("## Socle de sécurité", text)
        self.assertIn("non vérifié : aucun backend repéré", text)
        self.assertNotIn("sans objet", text)
        self.assertIn("HSTS", text)
        self.assertIn("validation serveur", text.lower())
        self.backend()
        run([SECURITY, "requirements", "--intent", "vitrine", "--folder", self.root, "--out", self.tmp / "v.md"])
        self.assertIn("## Socle de sécurité", (self.tmp / "v.md").read_text(encoding="utf-8"))

    def test_10_asvs_chosen_on_substance(self):
        asvs = {r[0]: r[5] for r in SEC.RULES}
        self.assertTrue(asvs["jwt-long"].startswith("V7.3.2"), asvs["jwt-long"])
        self.assertFalse(asvs["tauri-global"].startswith("V3.7.1"), asvs["tauri-global"])
        self.assertFalse(asvs["electron-node"].startswith("V15.1.1"), asvs["electron-node"])


class ReviewRound2Test(MigrateBase):
    def kinds(self, data, path):
        out = {(m["line"], m["rule"]) for m in data["manual"] if m["path"] == path}
        return out | {(w["line"], w["rule"]) for w in data["watch"] if w["path"] == path}

    def test_1_only_the_enclosing_sign_call_counts(self):
        write(self.root, "e.js", "const jwt = require('jsonwebtoken');\n"
                                 f"const a = jwt.sign(claims, githubAppPrivateKey, {{algorithm:'{ALG_RS}'}});\n"
                                 "\n"
                                 f"const b = jwt.sign({{sub:user.id}}, ourKey, {{algorithm:'{ALG_RS}'}});\n")
        _, data = self.migrate()
        self.assertEqual(self.kinds(data, "e.js"), {(2, "pq-jwt-third"), (4, "pq-jwt-classic")})
        reason = {m["line"]: m["reason"] for m in data["manual"] if m["path"] == "e.js"}[4]
        self.assertNotIn("tiers possible", reason)       # le fournisseur appartient à un autre appel

    def test_2_provider_after_the_call_on_the_same_line_is_not_in_the_call(self):
        write(self.root, "a.js", f"const t = jwt.sign(c, k, {{ algorithm: '{ALG_RS}' }}); "
                                 "const url = 'https://x.test/github-like';\n")
        _, data = self.migrate()
        self.assertEqual(self.kinds(data, "a.js"), {(1, "pq-jwt-classic")})

    def test_3_all_caps_word_is_not_a_provider(self):
        write(self.root, "s.js", f"const t = jwt.sign(c, APPLESAUCE_KEY, {{ algorithm: '{ALG_RS}' }});\n")
        write(self.root, "g.js", f"const t = jwt.sign(c, GITHUB_APP_KEY, {{ algorithm: '{ALG_RS}' }});\n")
        _, data = self.migrate()
        self.assertEqual(self.kinds(data, "s.js"), {(1, "pq-jwt-classic")})
        self.assertEqual(self.kinds(data, "g.js"), {(1, "pq-jwt-third")})

    def test_4_socle_intro_uses_the_bounded_exception(self):
        out = self.tmp / "exigences.md"
        run([SECURITY, "requirements", "--intent", "backend", "--out", out])
        intro = out.read_text(encoding="utf-8").split("## Socle de sécurité", 1)[1].split("### ", 1)[0]
        self.assertIn("permise seulement quand tous les ❌ restants sont des ❌ « socle »", intro)
        self.assertNotIn("qui est ce socle", intro)


def junction(link, target):
    """Jonction Windows (sans droit d'administrateur) ; None si indisponible."""
    if os.name != "nt":
        return None
    Path(link).parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], capture_output=True)
    return link if r.returncode == 0 else None


class FinalReview2Test(MigrateBase):
    """Revue finale (2) : écritures à travers un lien, faux backends, TLS 1.2 hors liste, chemin de la commande."""

    def outside_dir(self):
        out = self.tmp / "dehors"
        out.mkdir(exist_ok=True)
        return out

    def test_1a_backup_dir_junction_refuses_everything(self):
        out = self.outside_dir()
        write(self.root, "gen.sh", f"openssl ecparam -name {PRIME} -genkey -out ca.key\n")
        if not junction(self.root / "docs/security/migration-pq/sauvegarde", out):
            self.skipTest("jonction indisponible")
        r, data = self.migrate()
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertTrue(data["refused"])
        self.assertEqual(list(out.iterdir()), [])
        self.assertIn(PRIME, self.read("gen.sh"))               # jamais réécrit sans sauvegarde sûre

    def test_1b_backup_subdir_junction_skips_only_that_file(self):
        out = self.outside_dir()
        write(self.root, "deploy/nginx.conf", f"{ECDH} {PRIME};\n")
        write(self.root, "other.conf", f"{ECDH} {PRIME};\n")
        if not junction(self.root / "docs/security/migration-pq/sauvegarde/deploy", out):
            self.skipTest("jonction indisponible")
        r, data = self.migrate()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(list(out.iterdir()), [])
        self.assertEqual(self.read("deploy/nginx.conf"), f"{ECDH} {PRIME};\n")
        self.assertIn(HYB, self.read("other.conf"))
        self.assertNotIn("deploy/nginx.conf", {x["path"] for x in data["rewrites"]})
        self.assertTrue(any(x.startswith("deploy/nginx.conf") for x in data["links"]), data["links"])

    def test_1c_dangling_symlink_backup_is_never_followed(self):
        out = self.outside_dir()
        victim = out / "bashrc"
        write(self.root, "gen.sh", f"openssl ecparam -name {PRIME} -genkey -out ca.key\n")
        link = self.root / "docs/security/migration-pq/sauvegarde/gen.sh"
        link.parent.mkdir(parents=True)
        try:
            os.symlink(victim, link)
        except (OSError, NotImplementedError):
            # Windows sans droit de créer un lien : même contrôle, lien simulé (exists() faux, is_symlink() vrai)
            from unittest import mock
            fake = lambda p: p.name == "gen.sh" and "sauvegarde" in p.parts  # noqa: E731
            with mock.patch.object(pq.Path, "is_symlink", fake):
                self.assertTrue(pq.unsafe_dest(self.root, link))
                with self.assertRaises(pq.UnsafeWrite):
                    pq.safe_backup(self.root, self.root / "gen.sh", link)
            self.assertFalse(link.exists())
            return
        self.migrate()
        self.assertFalse(victim.exists())
        self.assertIn(PRIME, self.read("gen.sh"))

    def test_1d_unsafe_helpers(self):
        out = self.outside_dir()
        if not junction(self.root / "docs", out):
            self.skipTest("jonction indisponible")
        with self.assertRaises(pq.UnsafeWrite):
            pq.safe_write_text(self.root, self.root / "docs/security/x.md", "x")
        self.assertEqual(list(out.iterdir()), [])
        r = run([SECURITY, "foundations", self.root, "--json"])
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(list(out.iterdir()), [])
        safe = self.root / "ok" / "b.txt"
        pq.safe_backup(self.root, write(self.root, "a.txt", "a"), safe)
        with self.assertRaises(FileExistsError):                # création exclusive
            pq.safe_backup(self.root, self.root / "a.txt", safe)

    def test_3_backend_only_from_dependency_tables(self):
        write(self.root, "package.json", json.dumps({"name": "rocket-landing", "description": "express delivery",
                                                     "keywords": ["axum", "hyper", "flask"],
                                                     "devDependencies": {"vite": "^6"}}))
        write(self.root, ".claude/skills/kosmos/package.json",
              json.dumps({"name": "kosmos-skill", "keywords": ["axum"], "dependencies": {"express": "4"}}))
        write(self.root, "pyproject.toml", '[project]\nname = "flask-docs"\ndescription = "django"\n'
                                           'dependencies = ["requests>=2"]\n')
        walk = SEC.walk
        self.assertFalse(pq.has_backend(self.root, walk))
        write(self.root, "package.json", json.dumps({"name": "site", "dependencies": {"express": "^5"}}))
        self.assertTrue(pq.has_backend(self.root, walk))
        for rel, text in (("Cargo.toml", '[package]\nname = "x"\n[dependencies]\naxum = "0.8"\n'),
                          ("Cargo.toml", '[workspace.dependencies]\nweb = { package = "actix-web", version = "4" }\n'),
                          ("requirements.txt", "# web\nFlask==3.1\n"),
                          ("pyproject.toml", '[project]\nname = "a"\ndependencies = ["fastapi[all]>=0.115"]\n')):
            case = self.tmp / f"b-{len(list(self.tmp.iterdir()))}"
            write(case, rel, text)
            self.assertTrue(pq.has_backend(case, walk), (rel, text))
        case = self.tmp / "b-desc"
        write(case, "Cargo.toml", '[package]\nname = "rocket-landing"\ndescription = "axum warp"\n')
        self.assertFalse(pq.has_backend(case, walk))

    def test_6_tls12_rewritten_only_in_a_version_list(self):
        cmp_line = f"    if v == &{TLS12_RS} {{ return; }}\n"
        write(self.root, "src/check.rs", f"fn f(v: &V) {{\n{cmp_line}}}\n")
        write(self.root, "src/cfg.rs", f"let c = ServerConfig::builder_with_protocol_versions(&[&{TLS12_RS}]);\n")
        _, data = self.migrate()
        self.assertIn(cmp_line, self.read("src/check.rs"))
        self.assertIn(("src/check.rs", 2), {(m["path"], m["line"]) for m in data["manual"]})
        self.assertIn(f"&[&{TLS13_RS}]", self.read("src/cfg.rs"))

    def test_10_migration_hint_uses_the_path_as_typed(self):
        write(self.root, "nginx.conf", f"{ECDH} {PRIME};\n")
        r = run([SECURITY, "foundations", ".", "--json"], cwd=self.root)
        block = " ".join(json.loads(r.stdout)["items"]["❌"])
        self.assertIn("migrate-pq .`", block)
        self.assertNotIn(f"migrate-pq {self.root.name}`", block)
        r = run([SECURITY, "foundations", "proj", "--json"], cwd=self.tmp)
        self.assertIn("migrate-pq proj`", " ".join(json.loads(r.stdout)["items"]["❌"]))


class ChromeVerifiedTest(unittest.TestCase):
    def test_chrome_post_cited_and_no_longer_unverified(self):
        doc = (SKILL / "references" / "post-quantique.md").read_text(encoding="utf-8")
        self.assertIn("blog.google/security/keeping-https-connections-safe-in-chrome", doc)
        self.assertNotIn("non vérifié directement", doc)
        self.assertNotIn("non vérifiée directement", (SKILL / "scripts" / "pq_check.py").read_text(encoding="utf-8"))


class TomlFallbackTest(unittest.TestCase):
    """Python 3.9 et 3.10 n'ont pas `tomllib` : le lecteur de secours doit lire les tables de dépendances comme lui."""

    CASES = (
        ('[package]\nname = "x"\n[dependencies]\naxum = "0.8"\n',
         {"package": {"name": "x"}, "dependencies": {"axum": "0.8"}}),
        ('[workspace.dependencies]\nweb = { package = "actix-web", version = "4" }\n',
         {"workspace": {"dependencies": {"web": {"package": "actix-web", "version": "4"}}}}),
        ('# commentaire\n[dependencies.axum]\nversion = "0.8" # fin\nfeatures = ["macros", \'ws\']\n'
         '[dependencies]\n"tokio" = { version = "1", features = ["full"] }\nserde.workspace = true\n',
         {"dependencies": {"axum": {"version": "0.8", "features": ["macros", "ws"]},
                           "tokio": {"version": "1", "features": ["full"]}, "serde": {"workspace": True}}}),
        ('[project]\nname = "a"\ndependencies = [\n  "fastapi[all]>=0.115", # web\n  "uvicorn",\n]\n'
         '[project.optional-dependencies]\ndev = ["pytest>=8"]\n[[tool.x]]\nn = 1\n[[tool.x]]\nn = 2\n'
         '[tool.poetry.dependencies]\npython = "^3.9"\nFlask = {version = "3"}\n',
         {"project": {"name": "a", "dependencies": ["fastapi[all]>=0.115", "uvicorn"],
                      "optional-dependencies": {"dev": ["pytest>=8"]}},
          "tool": {"x": [{"n": 1}, {"n": 2}], "poetry": {"dependencies": {"python": "^3.9", "Flask": {"version": "3"}}}}}),
        ('a = """multi\nligne"""\nb = \'C:\\chemin\'\nc = "t\\"x\\u00e9"\nd = [ [1, 2], [] ]\ne = 1.5\nf = false\n',
         {"a": "multi\nligne", "b": "C:\\chemin", "c": 't"xé', "d": [[1, 2], []], "e": 1.5, "f": False}),
        # flottants à exposant sans point : la mantisse entière ne doit pas passer pour un entier hexadécimal
        ('a = 1e10\nb = 5e+22\nc = -2E-3\nd = 1_000\ne = 0xdead_beef\nf = 0o17\ng = 0b101\nh = 6.626e-34\n'
         'i = inf\nj = -inf\nk = 1e999999\n[dependencies]\naxum = "0.8"\n',
         {"a": 1e10, "b": 5e22, "c": -2e-3, "d": 1000, "e": 0xDEADBEEF, "f": 0o17, "g": 0b101, "h": 6.626e-34,
          "i": float("inf"), "j": float("-inf"), "k": float("inf"), "dependencies": {"axum": "0.8"}}),
    )

    def test_fallback_matches_expected(self):
        for text, want in self.CASES:
            self.assertEqual(pq._toml_fallback(text), want, text)

    def test_fallback_matches_tomllib(self):
        """Comparaison différentielle (Python 3.11+) : même résultat que `tomllib` sur chaque cas."""
        try:
            import tomllib
        except ImportError:
            self.skipTest("tomllib absent (Python < 3.11)")
        for text, _ in self.CASES + (("n = nan\nm = -nan\n", None),):
            want, got = tomllib.loads(text), pq._toml_fallback(text)
            # nan != nan : comparé à part
            for d in (want, got):
                for k in [k for k, v in d.items() if isinstance(v, float) and v != v]:
                    d[k] = "nan"
            self.assertEqual(got, want, text)

    def test_fallback_rejects_broken_toml(self):
        bs = chr(92)
        for text in ('[dependencies\naxum = "1"\n', 'a = "ouvert\n', 'a = [1, 2\n', "= 1\n",
                     f'a = "{bs}UFFFFFFFF"\n', f'a = "{bs}uD800"\n', f'a = "{bs}U0000DFFF"\n', f'a = "{bs}u12"\n',
                     "a = 1x\n", "a = 0xZZ\n"):
            with self.assertRaises(ValueError, msg=text):
                pq._toml_fallback(text)

    def test_manifest_deps_never_crashes(self):
        """Un manifeste piégé (code point hors plage, imbrication profonde) donne « rien lu », jamais une exception,
        avec `tomllib` comme avec le lecteur de secours."""
        bs = chr(92)
        texts = (f'[dependencies]\naxum = "{bs}UFFFFFFFF"\n',
                 "[dependencies]\naxum = " + "[" * 100000 + "]" * 100000 + "\n")
        for text in texts:
            self.assertEqual(pq.manifest_deps(Path("Cargo.toml"), text), (None, set()))
            self.assertEqual(pq.manifest_deps(Path("pyproject.toml"), text), (None, set()))
        with self._no_tomllib():
            for text in texts:
                self.assertEqual(pq.manifest_deps(Path("Cargo.toml"), text), (None, set()))

    @staticmethod
    def _no_tomllib():
        from unittest import mock
        real_import = __import__

        def no_tomllib(name, *args, **kwargs):
            if name == "tomllib":
                raise ImportError(name)
            return real_import(name, *args, **kwargs)
        return mock.patch("builtins.__import__", no_tomllib)

    def test_manifest_deps_without_tomllib(self):
        with self._no_tomllib():
            fam, names = pq.manifest_deps(Path("Cargo.toml"), self.CASES[1][0])
            self.assertEqual((fam, names), ("cargo", {"web", "actix-web"}))
            fam, names = pq.manifest_deps(Path("pyproject.toml"), self.CASES[3][0])
            self.assertEqual(fam, "py")
            self.assertTrue({"fastapi", "uvicorn", "pytest", "flask"} <= names, names)
            fam, names = pq.manifest_deps(Path("Cargo.toml"), self.CASES[5][0])
            self.assertEqual((fam, names), ("cargo", {"axum"}))


if __name__ == "__main__":
    unittest.main(verbosity=2)

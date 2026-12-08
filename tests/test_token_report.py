#!/usr/bin/env python3
"""Tests de `kosmos tokens` (scripts/token_report.py). Stdlib uniquement.

    python tests/test_token_report.py
"""
import contextlib
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "token_report.py"


def _load():
    spec = importlib.util.spec_from_file_location("kosmos_token_report_test", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


tr = _load()


def msg(mid, model, usage, tools=(), line_type="assistant"):
    content = [{"type": "tool_use", "id": "%s-%d" % (mid, k), "name": n, "input": i} for k, (n, i) in enumerate(tools)]
    content.append({"type": "text", "text": "SECRET-XYZ reponse"})
    return {"type": line_type, "message": {"id": mid, "model": model, "usage": usage, "content": content}}


def usage(i, r, c, o):
    return {"input_tokens": i, "cache_read_input_tokens": r, "cache_creation_input_tokens": c, "output_tokens": o}


def write_jsonl(path, entries, extra_lines=()):
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps(e) for e in entries] + list(extra_lines)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def encode(path):
    return re.sub(r"[^A-Za-z0-9]", "-", str(path))


def build_fixture(base, project):
    """2 sessions, 3 sous-agents (Opus lecteur, Sonnet exécutant, Fable lecteur), lignes de streaming dupliquées."""
    projects = base / "projects"
    pdir = projects / encode(project)
    a = pdir / "sessA.jsonl"
    m1 = msg("m1", "claude-opus-5", usage(10, 1000, 100, 5),
             [("Agent", {"subagent_type": "Explore", "prompt": "lis C:\\Users\\alice\\secret.txt SECRET-XYZ"}),
              ("Read", {"file_path": "C:\\Users\\alice\\a.py"})])
    m2 = msg("m2", "claude-opus-5", usage(20, 2000, 0, 10),
             [("Agent", {"model": "sonnet", "prompt": "x"}), ("Read", {"file_path": "b.py", "limit": 50})])
    write_jsonl(a, [m1, m1, m2], extra_lines=["pas du json {{{", ""])
    b = pdir / "sessB.jsonl"
    write_jsonl(b, [msg("m3", "claude-sonnet-5-5", usage(5, 500, 0, 2), [("Task", {"model": "haiku"})])])
    sub = pdir / "sessA" / "subagents"
    write_jsonl(sub / "agent-1.jsonl", [msg("s1", "claude-opus-5", usage(1, 100, 0, 1), [("Grep", {})]),
                                        msg("s2", "claude-opus-5", usage(1, 200, 0, 1), [("Read", {"file_path": "x"})])])
    write_jsonl(sub / "agent-2.jsonl", [msg("s3", "claude-sonnet-5-5", usage(1, 300, 0, 1), [("Bash", {})])])
    write_jsonl(sub / "agent-3.jsonl", [msg("s4", "fable-1", usage(1, 400, 0, 1), [("Read", {"file_path": "y"})])])
    return projects


class TokenReportTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.base = Path(self._tmp.name)
        self.project = self.base / "work" / "monprojet"
        self.project.mkdir(parents=True)
        self.projects = build_fixture(self.base, self.project)

    def tearDown(self):
        self._tmp.cleanup()

    def test_metrics_on_fixture(self):
        m = tr.collect(self.projects, 14, self.project)
        self.assertEqual(m["tours"]["principal"], 3)
        self.assertEqual(m["tours"]["sous_agents"], 4)
        self.assertEqual(m["sous_agents"]["total"], 3)
        self.assertEqual(m["delegations"]["total"], 3)
        self.assertEqual(m["delegations"]["sans_modele"], 1)
        self.assertEqual(m["sous_agents"]["lecteurs_chers"], 2)
        self.assertEqual(m["sous_agents"]["tours_moyens_opus"], 2)
        self.assertEqual(m["lectures"]["total"], 4)
        self.assertEqual(m["lectures"]["entieres"], 3)
        opus = m["tokens"]["principal"]["claude-opus-5"]
        self.assertEqual(opus["tours"], 2)
        self.assertEqual(opus["entree"], 10 + 20)
        self.assertEqual(opus["cache_lu"], 1000 + 2000)
        self.assertEqual(opus["cache_ecrit"], 100)
        self.assertEqual(opus["sortie"], 5 + 10)
        sopus = m["tokens"]["sous_agents"]["claude-opus-5"]
        self.assertEqual((sopus["tours"], sopus["entree"], sopus["cache_lu"], sopus["cache_ecrit"], sopus["sortie"]),
                         (2, 2, 300, 0, 2))
        self.assertNotIn("fable-1", m["tokens"]["principal"])
        main_in = (10 + 1000 + 100) + (20 + 2000) + (5 + 500)
        sub_in = (1 + 100) + (1 + 200) + (1 + 300) + (1 + 400)
        self.assertEqual(m["contexte_moyen_par_tour"], {"principal": main_in // 3, "sous_agents": sub_in // 4})
        text = tr.render(m, self.project)
        self.assertIn("sans modèle", text)
        self.assertEqual(m["sessions_contexte_eleve"], 0)
        self.assertEqual(m["illisibles"], 0)
        self.assertEqual(m["sous_agents"]["lecteurs"], 2)
        pm = m["sous_agents"]["par_modele"]
        self.assertEqual({k: (v["n"], v["tours"]) for k, v in pm.items()},
                         {"claude-opus-5": (1, 2), "claude-sonnet-5-5": (1, 1), "fable-1": (1, 1)})
        self.assertIn("délégations n'ont pas de modèle", text)
        self.assertIn("33.3 %", text)

    def test_main_and_subagent_same_model_are_separate(self):
        pdir = self.base / "projects2" / encode(self.project)
        write_jsonl(pdir / "s.jsonl", [msg("a1", "claude-opus-5", usage(10, 90000, 0, 7)),
                                       msg("a2", "claude-opus-5", usage(10, 110000, 0, 3))])
        write_jsonl(pdir / "s" / "subagents" / "agent-1.jsonl", [msg("b1", "claude-opus-5", usage(1, 400000, 0, 1))])
        m = tr.collect(self.base / "projects2", 14, self.project)
        mo, so = m["tokens"]["principal"]["claude-opus-5"], m["tokens"]["sous_agents"]["claude-opus-5"]
        self.assertEqual((mo["tours"], mo["cache_lu"], mo["sortie"]), (2, 200000, 10))
        self.assertEqual((so["tours"], so["cache_lu"], so["sortie"]), (1, 400000, 1))
        self.assertEqual(m["contexte_moyen_par_tour"], {"principal": (90010 + 110010) // 2, "sous_agents": 400001})
        text = tr.render(m, self.project)
        self.assertIn("Session principale", text)
        self.assertIn("Sous-agents", text)
        self.assertNotIn("SECRET-XYZ", text)

    def test_high_context_sessions(self):
        write_jsonl(self.projects / encode(self.project) / "sessBig.jsonl",
                    [msg("b1", "claude-opus-5", usage(1, 200000, 0, 1)), msg("b2", "claude-opus-5", usage(1, 160000, 0, 1))])
        m = tr.collect(self.projects, 14, self.project)
        self.assertEqual(m["sessions_contexte_eleve"], 1)
        text = tr.render(m, self.project)
        self.assertIn("session neuve", text)
        self.assertIn("1 session", text)

    def test_wrong_types_ignored(self):
        base = tr.collect(self.projects, 14, self.project)
        f = self.projects / encode(self.project) / "sessA.jsonl"
        bad = [{"type": "assistant", "message": {"id": ["x"], "model": "m", "usage": {}, "content": []}},
               {"type": "assistant", "message": {"id": "w1", "model": "m", "usage": "str", "content": []}},
               {"type": "assistant", "message": {"id": "w2", "model": "m", "usage": {}, "content": {}}},
               {"type": "assistant", "message": [1, 2]},
               {"type": "assistant", "message": {"id": ["y"], "usage": {}, "content": [
                   {"type": "tool_use", "id": ["z"], "name": "Read", "input": "x"}]}},
               [1, 2], "texte", 5]
        with open(f, "a", encoding="utf-8") as fh:
            for b in bad:
                fh.write(json.dumps(b) + chr(10))
        self.assertEqual(tr.collect(self.projects, 14, self.project), base)
        r = subprocess.run([sys.executable, str(SCRIPT), "--tout", "--json"], capture_output=True, text=True,
                           env=dict(os.environ, CLAUDE_CONFIG_DIR=str(self.base)), cwd=str(self.project),
                           encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_streaming_distinct_tools_and_clean(self):
        clean = self.base / "work" / "propre"
        clean.mkdir()
        m1 = {"type": "assistant", "message": {"id": "x1", "model": "claude-sonnet-5-5", "usage": usage(1, 10, 0, 1),
              "content": [{"type": "tool_use", "id": "t1", "name": "Agent", "input": {"model": "haiku"}}]}}
        m2 = {"type": "assistant", "message": {"id": "x1", "model": "claude-sonnet-5-5", "usage": usage(1, 10, 0, 1),
              "content": [{"type": "tool_use", "id": "t2", "name": "Read", "input": {"limit": 5}}]}}
        write_jsonl(self.projects / encode(clean) / "s.jsonl", [m1, m2])
        m = tr.collect(self.projects, 14, clean)
        self.assertEqual(m["tours"]["principal"], 1)
        self.assertEqual(m["delegations"]["total"], 1)
        self.assertEqual(m["lectures"]["total"], 1)
        self.assertIn("Rien à signaler", tr.render(m, clean))

    def test_unreadable_counted(self):
        real = tr.scan_file

        def boom(path, sub):
            if path.name == "sessB.jsonl":
                raise PermissionError(13, "refusé", str(path))
            return real(path, sub)
        tr.scan_file = boom
        try:
            m = tr.collect(self.projects, 14, self.project)
        finally:
            tr.scan_file = real
        self.assertEqual(m["illisibles"], 1)
        self.assertEqual(m["tours"]["principal"], 2)
        self.assertIn("illisible", tr.render(m, self.project))
        self.assertNotIn("sessB", tr.render(m, self.project))

    def test_log_unknown_values_are_autre(self):
        folder = self.project / ".agents"
        folder.mkdir()
        rows = [{"action": "deny", "kind": "C:-Users-alice"}, {"action": "SECRET-XYZ", "kind": "recherche"}]
        (folder / "delegation.log").write_text(chr(10).join(json.dumps(r) for r in rows) + chr(10), encoding="utf-8")
        m = tr.collect(self.projects, 14, self.project)
        j = m["journal_delegations"]
        self.assertEqual(j["par_kind"], {"autre": 1, "recherche": 1})
        self.assertEqual(j["par_action"], {"deny": 1, "autre": 1})
        out = tr.render(m, self.project)
        self.assertNotIn("alice", out)
        self.assertNotIn("SECRET-XYZ", out)

    def test_no_sessions_still_shows_sections(self):
        (self.project / "CLAUDE.md").write_text("l" * 0 + ("l" + chr(10)) * 250, encoding="utf-8")
        m = tr.collect(self.base / "absent", 14, self.project)
        text = tr.render(m, self.project)
        self.assertIn("aucune session trouvée", text.lower())
        self.assertIn("CLAUDE.md", text)
        self.assertIn("docs/", text)

    def test_project_filter_and_all(self):
        other = self.base / "work" / "autre"
        write_jsonl(self.projects / encode(other) / "s.jsonl", [msg("o1", "claude-opus-5", usage(1, 1, 1, 1))])
        self.assertEqual(tr.collect(self.projects, 14, self.project)["tours"]["principal"], 3)
        self.assertEqual(tr.collect(self.projects, 14, None)["tours"]["principal"], 4)
        upper = Path(str(self.project).upper())
        self.assertEqual(tr.collect(self.projects, 14, upper)["tours"]["principal"], 3)

    def test_days_filter(self):
        old = self.projects / encode(self.project) / "sessB.jsonl"
        past = old.stat().st_mtime - 40 * 86400
        os.utime(old, (past, past))
        self.assertEqual(tr.collect(self.projects, 14, self.project)["tours"]["principal"], 2)

    def test_no_text_leaks(self):
        m = tr.collect(self.projects, 14, self.project)
        out = tr.render(m, self.project) + json.dumps(m)
        for bad in ("SECRET-XYZ", "alice", "secret.txt", "C:\\Users"):
            self.assertNotIn(bad, out)
        env = dict(os.environ, CLAUDE_CONFIG_DIR=str(self.base))
        for args in ([], ["--json"]):
            r = subprocess.run([sys.executable, str(SCRIPT), "--tout"] + args, capture_output=True, text=True,
                               env=env, cwd=str(self.project), encoding="utf-8")
            self.assertEqual(r.returncode, 0, r.stderr)
            for bad in ("SECRET-XYZ", "alice", "secret.txt", str(self.base)):
                self.assertNotIn(bad, r.stdout)

    def test_empty_and_corrupt(self):
        env = dict(os.environ, CLAUDE_CONFIG_DIR=str(self.base / "absent"))
        r = subprocess.run([sys.executable, str(SCRIPT), "--tout"], capture_output=True, text=True, env=env,
                           encoding="utf-8")
        self.assertEqual(r.returncode, 0)
        self.assertIn("aucune session trouvée", r.stdout.lower())
        m = tr.collect(self.projects, 14, self.project)  # la fixture contient une ligne non JSON
        self.assertEqual(m["tours"]["principal"], 3)

    def test_loaded_files_check(self):
        (self.project / "CLAUDE.md").write_text("@AGENTS.md\n" + "ligne\n" * 299, encoding="utf-8")
        (self.project / "AGENTS.md").write_text("court\n", encoding="utf-8")
        m = tr.collect(self.projects, 14, self.project)
        by = {f["fichier"]: f for f in m["fichiers_charges"]}
        self.assertEqual(by["CLAUDE.md"]["lignes"], 300)
        self.assertTrue(by["CLAUDE.md"]["trop_long"])
        self.assertFalse(by["AGENTS.md"]["trop_long"])
        self.assertIn("CLAUDE.md", tr.render(m, self.project))
        self.assertIn("300", tr.render(m, self.project))

    def test_delegation_log_counted(self):
        folder = self.project / ".agents"
        folder.mkdir()
        rows = [{"t": "1", "action": "deny", "kind": "recherche", "asked": None, "suggested": "haiku",
                 "subagent_type": "Explore"},
                {"t": "2", "action": "deny", "kind": "recherche", "asked": "opus", "suggested": "haiku",
                 "subagent_type": "Explore"},
                {"t": "3", "action": "warn", "kind": "execution", "asked": None, "suggested": "sonnet",
                 "subagent_type": "general-purpose"}]
        (folder / "delegation.log").write_text("\n".join(json.dumps(r) for r in rows) + "\nnon json\n[1]\n",
                                               encoding="utf-8")
        m = tr.collect(self.projects, 14, self.project)
        j = m["journal_delegations"]
        self.assertEqual(j["total"], 3)
        self.assertEqual(j["par_kind"], {"recherche": 2, "execution": 1})
        self.assertEqual(j["par_action"], {"deny": 2, "warn": 1})

    def test_cli_tokens(self):
        env = dict(os.environ, CLAUDE_CONFIG_DIR=str(self.base))
        node = "node"
        r = subprocess.run([node, str(ROOT / "bin" / "cli.js"), "tokens", "--tout", "--jours", "1"],
                           capture_output=True, text=True, env=env, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Tours", r.stdout)


if __name__ == "__main__":
    unittest.main()

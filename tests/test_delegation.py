#!/usr/bin/env python3
"""Tests du module de décision des délégations (templates/agents/hooks/delegation.py). Stdlib uniquement.

    python tests/test_delegation.py
"""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
REF = SKILL / "references" / "delegation.json"
MODULE = SKILL / "templates" / "agents" / "hooks" / "delegation.py"


def _load():
    spec = importlib.util.spec_from_file_location("kosmos_delegation_test", MODULE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


delegation = _load()
CFG = delegation.DEFAULTS


def call(desc, model=None, stype="general-purpose", prompt="..."):
    d = {"subagent_type": stype, "description": desc, "prompt": prompt}
    if model is not None:
        d["model"] = model
    return d


def decide(tool_input, text="", cfg=None, models=None):
    return delegation.decide(tool_input, text, cfg or CFG, models or {})


class DecideTest(unittest.TestCase):
    def test_defaults_match_reference(self):
        self.assertEqual(delegation.DEFAULTS, json.loads(REF.read_text("utf-8")))

    def test_no_model_general_purpose_denied(self):
        d = decide(call("Find config files"))
        self.assertEqual((d["action"], d["kind"], d["suggested"]), ("deny", "recherche", "haiku"))
        self.assertIn('model: "haiku"', d["reason"])
        self.assertIn("kosmos-chercheur", d["reason"])

    def test_opus_for_search_denied(self):
        d = decide(call("Recherche les usages de X", "opus"))
        self.assertEqual((d["action"], d["suggested"]), ("deny", "haiku"))

    def test_opus_for_search_allowed_with_levee(self):
        self.assertIsNone(decide(call("Recherche les usages de X", "opus"), "utilise Opus pour ça"))

    def test_levee_must_name_the_model(self):
        self.assertIsNotNone(decide(call("Recherche les usages de X", "opus"), "utilise fable"))

    def test_fable_for_execution_denied_without_levee(self):
        d = decide(call("Implémente la tâche 3", "fable"))
        self.assertEqual((d["action"], d["kind"], d["suggested"]), ("deny", "execution", "sonnet"))
        self.assertIn("utilise fable", d["reason"])

    def test_fable_allowed_with_levee(self):
        self.assertIsNone(decide(call("Implémente la tâche 3", "fable"), "ok, utilise Fable pour ça"))

    def test_opus_review_allowed(self):
        self.assertIsNone(decide(call("Relis le diff de la tâche 2", "opus")))

    def test_sonnet_execution_allowed(self):
        self.assertIsNone(decide(call("Implement task 4", "sonnet")))

    def test_fork_and_builtin_pass(self):
        self.assertIsNone(decide(call("Tâche", stype="fork")))
        self.assertIsNone(decide(call("Find files", stype="Explore")))

    def test_defined_agent_with_model_passes(self):
        self.assertIsNone(decide(call("Implémente", stype="kosmos-executant"), models={"kosmos-executant": "sonnet"}))

    def test_call_model_overrides_definition(self):
        d = decide(call("Search docs", "fable", stype="kosmos-chercheur"), models={"kosmos-chercheur": "haiku"})
        self.assertEqual(d["action"], "deny")

    def test_inherit_agent_treated_as_no_model(self):
        d = decide(call("Implémente", stype="mon-agent"), models={"mon-agent": None})
        self.assertEqual(d["action"], "deny")

    def test_unknown_agent_type_passes(self):
        self.assertIsNone(decide(call("Implémente", stype="plugin:x")))

    def test_action_word_beats_search_word(self):
        self.assertIsNone(decide(call("Find and fix the bug", "opus")))
        self.assertEqual(delegation.task_kind("general-purpose", "Find and fix the bug", "", CFG), "execution")

    def test_accents_case_english(self):
        self.assertEqual(delegation.task_kind("general-purpose", "RÉSUMER la doc", "", CFG), "recherche")
        self.assertEqual(delegation.task_kind("general-purpose", "search the web for X", "", CFG), "recherche")

    def test_kinds_judgement(self):
        self.assertEqual(delegation.task_kind("general-purpose", "Design the API", "", CFG), "conception")
        self.assertEqual(delegation.task_kind("general-purpose", "Audit du module", "", CFG), "relecture")
        self.assertEqual(delegation.task_kind("kosmos-chercheur", "Truc", "", CFG), "recherche")
        self.assertEqual(delegation.task_kind("general-purpose", "Truc", "", CFG), "execution")

    def test_writing_tasks_are_execution_and_opus_allowed(self):
        for desc in ("Add a search bar to the header", "Debug the search endpoint", "Mets à jour la liste des écrans",
                     "Update the README list of commands", "Create the list component",
                     "Rédige le résumé du projet", "Correction du bug de la recherche"):
            with self.subTest(desc=desc):
                self.assertEqual(delegation.task_kind("general-purpose", desc, "", CFG), "execution")
                self.assertIsNone(decide(call(desc, "opus")))

    def test_review_tasks_are_relecture_and_opus_allowed(self):
        for desc, prompt in (("Relecture de la tâche 1", "Lis le diff, vérifie les tests"),
                             ("Vérifie la conformité de la tâche 2", "...")):
            with self.subTest(desc=desc):
                self.assertEqual(delegation.task_kind("general-purpose", desc, prompt, CFG), "relecture")
                self.assertIsNone(decide(call(desc, "opus", prompt=prompt)))

    def test_bare_design_plan_critique_do_not_trigger(self):
        for desc, kind in (("Implémente le design de l'écran", "execution"),
                           ("Implement Task 3 from the plan", "execution"),
                           ("Corrige le bug critique", "execution"),
                           ("Find all design token files", "recherche"),
                           ("Recherche les fichiers de design", "recherche"),
                           ("Conçois l'architecture du module", "conception"),
                           ("Design the API", "conception")):
            with self.subTest(desc=desc):
                self.assertEqual(delegation.task_kind("general-purpose", desc, "", CFG), kind)
        self.assertEqual(decide(call("Find all design token files", "opus"))["action"], "deny")

    def test_analysis_words_are_judgement(self):
        for desc in ("Find root cause of crash", "Analyse le module", "Analyze the logs", "Explique ce bug",
                     "Pourquoi le build échoue", "Investigate the timeout", "Diagnostique la panne",
                     "Compare les deux options", "Évalue la dette", "Cause racine de l'erreur"):
            with self.subTest(desc=desc):
                self.assertEqual(delegation.task_kind("general-purpose", desc, "", CFG), "relecture")
                self.assertIsNone(decide(call(desc, "opus")))

    def test_kosmos_analysis_prompts_not_refused_on_opus(self):
        text = (Path(__file__).resolve().parent.parent / "references" / "subagent-prompts.md").read_text("utf-8")
        block = text.split("## Bloc commun", 1)[1].split("```", 2)[1]
        self.assertIn("Inventaire", block)
        for desc in ("Analyse du code", "Agent code : classement", "Classement des assets", "Écrans", "Architecte"):
            with self.subTest(desc=desc):
                self.assertIsNone(decide(call(desc, "opus", prompt=block)))

    def test_minor_web_search_on_opus_still_refused(self):
        d = decide(call("Search the web for the python docs url", "opus", prompt="Find the URL and read the page."))
        self.assertEqual((d["action"], d["kind"]), ("deny", "recherche"))

    def test_review_words_beat_execution_words(self):
        for desc in ("Review the fix and run the tests", "Relis la correction et lance les tests"):
            with self.subTest(desc=desc):
                self.assertEqual(delegation.task_kind("general-purpose", desc, "", CFG), "relecture")
                d = decide(call(desc))
                self.assertEqual((d["kind"], d["suggested"]), ("relecture", "opus"))
        self.assertEqual(delegation.task_kind("general-purpose", "Tâche 2", "Review the diff, run the tests", CFG),
                         "relecture")

    def test_search_words_in_long_prompt_do_not_make_it_a_search(self):
        self.assertEqual(delegation.task_kind("general-purpose", "Tâche 5", "lis les fichiers et explore", CFG),
                         "execution")

    def test_denial_text_does_not_claim_inheritance(self):
        d = decide(call("Find config files"))
        self.assertNotIn("hériterait", d["reason"])
        self.assertIn("pas choisi explicitement", d["reason"])

    def test_own_model_agents_judged_when_call_has_model(self):
        self.assertEqual(decide(call("Find files", "opus", stype="Explore"))["action"], "deny")
        self.assertEqual(decide(call("Find files", "fable", stype="Explore"))["action"], "deny")
        self.assertEqual(decide(call("Implement X", "fable", stype="Plan"))["action"], "deny")
        self.assertIsNone(decide(call("Find files", stype="Explore")))
        self.assertIsNone(decide(call("Find files", stype="Plan")))
        self.assertIsNone(decide(call("Implement X", "fable", stype="fork")))

    def test_warn_mode(self):
        cfg = dict(CFG, mode="prevenir")
        d = decide(call("Find config files"), cfg=cfg)
        self.assertEqual(d["action"], "warn")
        self.assertEqual(d["reason"], decide(call("Find config files"))["reason"].replace(
            "actuellement « bloquer »", "actuellement « prevenir »"))

    def test_off_mode(self):
        cfg = dict(CFG, mode="off")
        for c in (call("Find files"), call("Recherche X", "opus"), call("Implémente", "fable")):
            self.assertIsNone(decide(c, cfg=cfg))

    def test_bad_input_types(self):
        self.assertIsNone(decide({"model": 3, "description": None}))
        self.assertIsNone(decide("pas un dict"))


class ConfigTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        (self.root / ".agents").mkdir()

    def tearDown(self):
        self._tmp.cleanup()

    def write(self, text):
        (self.root / ".agents" / "delegation.json").write_text(text, encoding="utf-8")

    def test_no_file_uses_defaults(self):
        self.assertEqual(delegation.load_config(self.root), (delegation.DEFAULTS, []))

    def test_invalid_json_uses_defaults(self):
        self.write("{pas du json")
        cfg, problems = delegation.load_config(self.root)
        self.assertEqual(cfg, delegation.DEFAULTS)
        self.assertTrue(problems)

    def test_unknown_mode_falls_back(self):
        self.write('{"mode": "tout-bloquer"}')
        cfg, problems = delegation.load_config(self.root)
        self.assertEqual(cfg["mode"], "bloquer")
        self.assertTrue(problems)

    def test_override_merges_words(self):
        self.write('{"mode": "prevenir", "mots_recherche": ["denicher"], "modeles": {"recherche": "sonnet"}}')
        cfg, problems = delegation.load_config(self.root)
        self.assertEqual((cfg["mode"], problems), ("prevenir", []))
        self.assertIn("denicher", cfg["mots_recherche"])
        self.assertIn("cherche", cfg["mots_recherche"])
        self.assertEqual((cfg["modeles"]["recherche"], cfg["modeles"]["execution"]), ("sonnet", "sonnet"))
        self.assertNotIn("denicher", delegation.DEFAULTS["mots_recherche"])


class TranscriptTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "t.jsonl"

    def tearDown(self):
        self._tmp.cleanup()

    @staticmethod
    def user(content):
        return json.dumps({"type": "user", "message": {"role": "user", "content": content}})

    def test_last_user_text_skips_tool_results(self):
        lines = [self.user("premier"), self.user("utilise Fable"),
                 json.dumps({"type": "assistant", "message": {"role": "assistant", "content": "ok"}}),
                 self.user([{"type": "tool_result", "tool_use_id": "x", "content": "résultat"}])]
        self.path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        self.assertEqual(delegation.last_user_text(str(self.path)), "utilise Fable")

    def test_list_content_text_blocks(self):
        self.path.write_text(self.user([{"type": "text", "text": "bonjour"}]) + "\n", encoding="utf-8")
        self.assertEqual(delegation.last_user_text(str(self.path)), "bonjour")

    def test_big_transcript_reads_tail_only(self):
        filler = json.dumps({"type": "assistant", "message": {"role": "assistant", "content": "x" * 1000}})
        with open(self.path, "w", encoding="utf-8") as fh:
            for _ in range(5200):
                fh.write(filler + "\n")
            fh.write(self.user("dernier message") + "\n")
        self.assertGreater(self.path.stat().st_size, 5 * 1024 * 1024)
        self.assertEqual(delegation.last_user_text(str(self.path)), "dernier message")
        self.assertEqual(delegation.last_user_text(str(self.path), max_bytes=1024), "dernier message")

    def test_injected_text_is_not_user_text(self):
        real = json.dumps({"type": "user", "message": {"role": "user", "content": "utilise Fable"}})
        meta = json.dumps({"type": "user", "isMeta": True,
                           "message": {"role": "user", "content": [{"type": "text", "text": "Skill: use fable"}]}})
        summ = json.dumps({"type": "user", "isCompactSummary": True,
                           "message": {"role": "user", "content": "résumé: use opus"}})
        rem = self.user([{"type": "text", "text": "<system-reminder>use opus</system-reminder>"}])
        cmd = self.user("<command-name>/x</command-name>")
        self.path.write_text("\n".join([real, meta, summ, rem, cmd]) + "\n", encoding="utf-8")
        text = delegation.last_user_text(str(self.path))
        self.assertEqual(text, "utilise Fable")
        self.assertIsNone(decide(call("Implémente", "fable"), text))
        self.path.write_text("\n".join([self.user("fais ça"), meta]) + "\n", encoding="utf-8")
        text = delegation.last_user_text(str(self.path))
        self.assertEqual(text, "fais ça")
        self.assertEqual(decide(call("Implémente", "fable"), text)["action"], "deny")

    def test_harness_user_turns_are_skipped(self):
        notes = ["<task-notification><task-id>x</task-id></task-notification>",
                 "<local-command-caveat>Caveat</local-command-caveat>",
                 "<local-command-stdout>ok</local-command-stdout>",
                 "  <local-command-stderr>e</local-command-stderr>",
                 "<user-prompt-submit-hook>x</user-prompt-submit-hook>"]
        lines = [self.user("utilise opus")] + [self.user(n) for n in notes]
        lines.append(self.user([{"type": "text", "text": notes[0]}]))
        self.path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        self.assertEqual(delegation.last_user_text(str(self.path)), "utilise opus")

    def test_user_message_starting_with_html_is_kept(self):
        self.path.write_text(self.user("<div>utilise opus</div>") + "\n", encoding="utf-8")
        self.assertEqual(delegation.last_user_text(str(self.path)), "<div>utilise opus</div>")

    def test_missing_file_empty(self):
        self.assertEqual(delegation.last_user_text(str(self.path)), "")


class AgentModelsTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        self.root, self.home = base / "projet", base / "home"
        (self.root / ".claude" / "agents").mkdir(parents=True)
        (self.home / "agents").mkdir(parents=True)

    def tearDown(self):
        self._tmp.cleanup()

    def agent(self, where, name, front):
        (where / f"{name}.md").write_text(f"---\nname: {name}\n{front}---\nCorps\n", encoding="utf-8")

    def test_model_read(self):
        self.agent(self.root / ".claude" / "agents", "a", "model: haiku\n")
        self.assertEqual(delegation.agent_models(self.root, self.home)["a"], "haiku")

    def test_inherit_and_missing_are_none(self):
        self.agent(self.root / ".claude" / "agents", "a", "model: inherit\n")
        self.agent(self.home / "agents", "b", "description: x\n")
        m = delegation.agent_models(self.root, self.home)
        self.assertIsNone(m["a"])
        self.assertIsNone(m["b"])
        self.assertIn("b", m)

    def test_project_wins_over_user(self):
        self.agent(self.home / "agents", "a", "model: opus\n")
        self.agent(self.root / ".claude" / "agents", "a", "model: sonnet\n")
        self.agent(self.home / "agents", "u", "model: haiku\n")
        m = delegation.agent_models(self.root, self.home)
        self.assertEqual((m["a"], m["u"]), ("sonnet", "haiku"))

    def test_missing_dirs(self):
        self.assertEqual(delegation.agent_models(self.root / "nope", self.home / "nope"), {})


class DocsTest(unittest.TestCase):
    def test_docs_cite_table(self):
        ref = json.loads(REF.read_text(encoding="utf-8"))
        doc = (SKILL / "references" / "economie-tokens.md").read_text(encoding="utf-8")
        lines = doc.splitlines()
        for kind, model in ref["modeles"].items():
            self.assertTrue(any(f"`{kind}`" in ln and f"`{model}`" in ln for ln in lines),
                            f"economie-tokens.md ne cite pas {kind} -> {model}")
        for mode in ("bloquer", "prevenir", "off"):
            self.assertIn(f"`{mode}`", doc)
        for name in ("kosmos-chercheur", "kosmos-executant", "kosmos-relecteur", "kosmos-architecte",
                     "kosmos tokens", ".agents/delegation.json", "CLAUDE_CODE_SUBAGENT_MODEL"):
            self.assertIn(name, doc)

    def test_skill_points_to_economy_doc(self):
        self.assertIn("references/economie-tokens.md", (SKILL / "SKILL.md").read_text(encoding="utf-8"))
        self.assertIn("haiku", (SKILL / "references" / "subagent-prompts.md").read_text(encoding="utf-8")[:1500])


if __name__ == "__main__":
    unittest.main()

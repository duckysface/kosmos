#!/usr/bin/env python3
"""Tests : références et gabarits des parcours design (Créer, Améliorer, Réparer). Stdlib uniquement.

    python tests/test_design_docs.py
"""
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent

REFERENCES = [SKILL / "references" / f"design-{n}.md"
              for n in ("parcours", "directions", "craft", "qa", "package", "agents")]
TEMPLATES = [SKILL / "templates" / "design" / n
             for n in ("PRODUCT.md", "screen-brief.md", "component.prompt.md")]
NOTICE = SKILL / "NOTICE.md"
REPOS = (
    "github.com/pbakaus/impeccable",
    "github.com/vercel-labs/web-interface-guidelines",
    "github.com/leonxlnx/taste-skill",
    "github.com/emilkowalski/skills",
    "github.com/arvindrk/extract-design-system",
    "github.com/anthropics/skills",
    "github.com/designed-by-ai/skills",
    "github.com/mattpocock/skills",
)
AGENTS = ("art-director", "marque", "critique", "gout", "motion", "a11y", "tokens")


def read(path):
    return path.read_text(encoding="utf-8")


class DesignDocsTest(unittest.TestCase):
    def test_files_exist(self):
        for path in REFERENCES + TEMPLATES:
            self.assertTrue(path.is_file(), f"manquant : {path.relative_to(SKILL)}")

    def test_references_have_sources_and_stay_short(self):
        for path in REFERENCES:
            text = read(path)
            self.assertRegex(text, r"(?m)^## Sources\s*$", f"pas de section Sources : {path.name}")
            lines = text.count("\n") + (0 if text.endswith("\n") else 1)
            self.assertLessEqual(lines, 400, f"{path.name} : {lines} lignes")
            self.assertNotIn("\r", text, f"{path.name} : fin de ligne CRLF")

    def test_notice_cites_all_sources(self):
        text = read(NOTICE).lower()
        for repo in REPOS:
            self.assertIn(repo.lower(), text, f"NOTICE.md ne cite pas {repo}")
        for name in ("impeccable", "web-interface-guidelines", "design-taste-frontend", "emil-design-eng",
                     "apple-design", "extract-design-system", "brand-guidelines", "design-mobile-apps",
                     "codebase-design"):
            self.assertIn(name, text, f"NOTICE.md ne nomme pas {name}")
        self.assertIn("aucun fichier copié", text)
        self.assertIn("design-to-dev", text, "le contenu existant de NOTICE.md a disparu")

    def test_qa_thresholds(self):
        text = read(SKILL / "references" / "design-qa.md")
        self.assertIn("≥ 85", text)
        self.assertIn("24/30", text)
        for verdict in ("recapture", "rebuild", "fix", "ship"):
            self.assertIn(verdict, text)
        for width in ("390", "768", "1280", "1440"):
            self.assertIn(width, text)

    def test_agents_have_json_outputs(self):
        text = read(SKILL / "references" / "design-agents.md")
        blocks = re.findall(r"```json\n(.*?)```", text, re.S)
        self.assertGreaterEqual(len(blocks), len(AGENTS))
        for block in blocks:
            json.loads(block)
        for agent in AGENTS:
            self.assertRegex(text, rf"(?m)^## .*`{re.escape(agent)}`", f"agent absent : {agent}")
        art = json.loads(blocks[0])
        self.assertEqual(set(art), {"directions", "standard_categorie", "clusters_evites"})
        self.assertEqual(set(art["directions"][0]),
                         {"nom", "famille", "these", "palette", "polices", "signature", "risques"})

    def test_parcours_commands(self):
        text = read(SKILL / "references" / "design-parcours.md")
        for cmd in ("kosmos design seed", "kosmos design audit", "kosmos design qa", "kosmos design package",
                    "preprod_log.py decision"):
            self.assertIn(cmd, text)

    def test_directions_dna(self):
        text = read(SKILL / "references" / "design-directions.md")
        for i in range(1, 25):
            self.assertIn(f"ADN-{i:02d}", text)
        for preset in ("famille-a", "famille-b", "famille-c", "famille-d"):
            self.assertIn(preset, text)

    def test_docs_ui_kits_single_place(self):
        """Écrans générés : une seule place, `design-system/ui_kits/<plateforme>/`. Seules exceptions : la règle de
        rangement d'un export brut (`ui_kits/` → `prototypes/`) et l'arborescence dessinée sous `design-system/`."""
        files = sorted((SKILL / "references").glob("*.md")) + [SKILL / "SKILL.md"] + \
            sorted((SKILL / "templates").rglob("*.md"))
        bad = []
        for path in files:
            for n, line in enumerate(read(path).splitlines(), 1):
                if "ui_kits/" not in line or "prototype" in line or line.lstrip().startswith(("├", "└", "│")):
                    continue
                if re.search(r"(?<!design-system/)ui_kits/", line):
                    bad.append("%s:%d" % (path.relative_to(SKILL).as_posix(), n))
        self.assertEqual(bad, [])

    def test_docs_contradictions_resolved(self):
        parcours, agents, qa = (read(SKILL / "references" / f"design-{n}.md") for n in ("parcours", "agents", "qa"))
        self.assertIn("après la validation de la direction", agents)
        self.assertIn("après la validation de la direction", parcours)
        self.assertIn("--out", parcours.split("## 3.")[1].split("## 4.")[0])
        self.assertIn("seed", parcours.split("## 3.")[1].split("## 4.")[0])
        self.assertIn("non noté", qa)
        self.assertRegex(qa, r"[Aa]ucun navigateur")
        self.assertRegex(read(SKILL / "references" / "design-package.md"), r"`@media` ne lit pas les variables")

    def test_component_prompt_is_short(self):
        lines = [ln for ln in read(TEMPLATES[2]).splitlines() if ln.strip() and not ln.startswith("<!--")]
        self.assertLessEqual(len(lines), 10)

    def test_description_length(self):
        text = read(SKILL / "SKILL.md")
        m = re.match(r"---\n(.*?)\n---\n", text, re.S)
        self.assertIsNotNone(m)
        desc = re.search(r"(?m)^description:\s*(.+)$", m.group(1)).group(1).strip()
        if desc[:1] == '"':
            desc = json.loads(desc)
        elif desc[:1] == "'":
            desc = desc[1:-1].replace("''", "'")
        self.assertLessEqual(len(desc), 1024, f"description : {len(desc)} caractères")
        for trigger in ("crée un design", "modernise ce design", "répare ce design", "audit design"):
            self.assertIn(trigger, desc)

    def test_no_ignore_typo(self):
        files = [SKILL / "SKILL.md"] + sorted((SKILL / "references").glob("*.md"))
        for path in files:
            text = read(path)
            self.assertNotRegex(text, r"--status IGNORÉ(?!E)", path.name)
            self.assertNotIn('IGNORÉ"', text, path.name)

    def test_skill_mentions_parcours(self):
        self.assertIn("design-parcours.md", read(SKILL / "SKILL.md"))

    def test_skill_core_short(self):
        lines = read(SKILL / "SKILL.md").count("\n")
        self.assertLessEqual(lines, 110, f"SKILL.md : {lines} lignes")

    def test_workflow_parcours_paragraphs_point_to_parcours(self):
        text = read(SKILL / "references" / "workflow-steps.md")
        paras = [ln for ln in text.splitlines() if ln.startswith("**Parcours créer / améliorer / réparer.**")]
        self.assertEqual(len(paras), 10)
        for para in paras:
            self.assertIn("design-parcours.md", para)

    def test_changelog_links(self):
        text = read(SKILL / "CHANGELOG.md")
        version = json.loads(read(SKILL / "package.json"))["version"]
        first = re.search(r"(?m)^## \[(\d+\.\d+\.\d+)\]", text).group(1)
        self.assertEqual(first, version, "package.json et première entrée du CHANGELOG diffèrent")
        for v in ("2.7.0", "3.0.0"):
            self.assertRegex(text, rf"(?m)^\[{re.escape(v)}\]: https://github\.com/\S+/(compare|releases)/\S*v{re.escape(v)}$")

    def test_readmes_document_design_commands(self):
        for name in ("README.md", "README.fr.md", "docs/commands.md"):
            text = read(SKILL / name)
            for sub in ("audit", "tokens", "build", "seed", "package", "qa"):
                self.assertIn(f"design {sub}", text, f"{name} : design {sub} non documentée")

    def test_no_ai_traces(self):
        r = subprocess.run([sys.executable, "-I", str(SKILL / "scripts" / "ai_traces.py"), "scan", str(SKILL),
                            "--json"], capture_output=True, text=True, encoding="utf-8")
        data = json.loads(r.stdout)
        # examples/messy-export est l'export de démonstration, volontairement truffé de traces : hors périmètre.
        # Le job self-check de .github/workflows/ci.yml applique la même exclusion.
        removed = {f["path"]: f["removed"] for f in data["files"]
                   if f["removed"] and not f["path"].replace("\\", "/").startswith("examples/messy-export/")}
        self.assertEqual(removed, {}, "retraits automatiques possibles")
        self.assertEqual(data["refused"], [])

    def test_ci_self_check_passes_on_repo(self):                 # I7 : même exclusion que test_no_ai_traces
        import tempfile
        ci = read(SKILL / ".github" / "workflows" / "ci.yml")
        block = re.search(r"python - <<'EOF'\n(.*?)\n\s*EOF", ci, re.S).group(1)
        script = "\n".join(line[10:] if line.startswith(" " * 10) else line for line in block.splitlines())
        self.assertIn("examples/messy-export", script)
        scan = subprocess.run([sys.executable, "-I", str(SKILL / "scripts" / "ai_traces.py"), "scan", str(SKILL),
                               "--json"], capture_output=True, text=True, encoding="utf-8")
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "scan.json").write_text(scan.stdout, encoding="utf-8")
            r = subprocess.run([sys.executable, "-I", "-X", "utf8", "-c", script], cwd=tmp, capture_output=True, text=True,
                               encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


    def test_qa_lists_known_limitations(self):                   # limites connues, une ligne chacune
        text = read(SKILL / "references" / "design-qa.md")
        self.assertIn("## Limites connues (non vérifié par l'outil)", text)
        section = text.split("## Limites connues (non vérifié par l'outil)")[1].split("\n## ")[0]
        for word in ("alpha", "gamut", ".vue", "repli", "<label>", "emoji", ".drawer", "@font-face",
                     "type={'email'}", "peer-focus-visible", "oklab", "read_dts", "DOC-NAME", "$type", "@scope",
                     "fragments"):
            self.assertIn(word, section, word)

    def test_parcours_names_checked_guardrails(self):               # I10
        text = read(SKILL / "references" / "design-parcours.md")
        self.assertNotIn("G-01 à G-16", text)
        self.assertIn("G01–G05 et G07–G09", text)
        self.assertIn("non vérifiés par l'outil", text)
        self.assertNotIn("ADN-commun.md", read(SKILL / "templates" / "design" / "qa.md"))
        self.assertIn("references/design-qa.md", read(SKILL / "templates" / "design" / "qa.md"))

    def test_citations_match_sources(self):                         # D4
        directions = read(SKILL / "references" / "design-directions.md")
        self.assertIn("design-taste-frontend.md` §6", directions)
        self.assertNotIn("propre à Kosmos (`docs/04-synthese.md`)", directions)
        self.assertIn("« minimaliste, calme, Linear »", directions)
        self.assertNotIn("sobre »", directions)
        self.assertIn("variété 3–4, mouvement 2–3, densité 4–5", directions)
        self.assertIn("mouvement > 4", directions)
        craft = read(SKILL / "references" / "design-craft.md")
        self.assertNotIn("1,2× toléré", craft)
        self.assertIn("1024 px", craft)
        self.assertNotIn("réservé au ludique", craft)
        self.assertIn("après un lancer", craft)

    def test_readme_fr_plain_french(self):                          # D5
        text = read(SKILL / "README.fr.md")
        section = text.split("## Design : créer, améliorer, réparer")[1].split("\n## ")[0]
        self.assertNotIn("lint d'adhérence", section)
        self.assertIn("contrôle d'adhérence", section)
        for word in ("brief", "layout", "responsive"):
            self.assertNotIn(word, section, word)


if __name__ == "__main__":
    unittest.main()

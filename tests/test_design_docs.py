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

    def test_component_prompt_is_short(self):
        lines = [ln for ln in read(TEMPLATES[2]).splitlines() if ln.strip() and not ln.startswith("<!--")]
        self.assertLessEqual(len(lines), 10)

    def test_no_ai_traces(self):
        r = subprocess.run([sys.executable, "-I", str(SKILL / "scripts" / "ai_traces.py"), "scan", str(SKILL),
                            "--json"], capture_output=True, text=True, encoding="utf-8")
        data = json.loads(r.stdout)
        # examples/messy-export est l'export de démonstration, volontairement truffé de traces : hors périmètre.
        # Ce dossier fait déjà échouer le self-check CI amont ; il est traité à part, en fin de plan.
        removed = {f["path"]: f["removed"] for f in data["files"]
                   if f["removed"] and not f["path"].replace("\\", "/").startswith("examples/")}
        self.assertEqual(removed, {}, "retraits automatiques possibles")
        self.assertEqual(data["refused"], [])


if __name__ == "__main__":
    unittest.main()

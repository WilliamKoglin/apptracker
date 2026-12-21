import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException
from backend import main
from backend.latex import project_section


class ResumeTests(unittest.TestCase):
    def test_project_markup_and_order(self):
        projects = [
            {"name": "A & B", "start": "June", "end": "September 2026",
             "techstack": "Python, C++", "bullets": ["Saved 90% of time"]},
            {"name": "Second", "start": "October 2026", "end": "",
             "techstack": "React", "bullets": [r"Used \textbf{React}"], "latex_bullets": True},
        ]
        result = project_section(projects)
        self.assertIn(r"\textbf{A \& B} $|$ \emph{Python, C++}", result)
        self.assertIn(r"\resumeItem{Saved 90\% of time}", result)
        self.assertIn(r"\resumeItem{Used \textbf{React}}", result)
        self.assertIn("October 2026 -- Present", result)
        self.assertLess(result.index("A \\& B"), result.index("Second"))

    def test_saved_versions_and_projects(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(main, "DB_PATH", Path(directory) / "test.db"):
            main.initialize()
            placeholder = main.create_version(main.VersionInput(name="Engineering"))
            saved = main.save_latex_version(main.LatexVersion(name="Engineering", latex="Original text"))
            self.assertEqual(saved["id"], placeholder["id"])
            with self.assertRaises(HTTPException) as error:
                main.save_latex_version(main.LatexVersion(name="Engineering", latex="Changed"))
            self.assertEqual(error.exception.status_code, 409)
            project = main.create_project(main.ProjectInput(name="Demo", start="June 2026", bullets=["Built demo"]))
            result = main.generate_projects(main.ProjectSelection(ids=[project["id"]]))
            self.assertIn(r"\resumeItem{Built demo}", result["latex"])

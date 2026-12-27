"""Тесты заготовок набора файлов нового репозитория."""

import re
import unittest
from pathlib import Path

TEMPLATES = Path(__file__).resolve().parent.parent / "templates" / "repository"
EXPECTED = {
    ".devcontainer/devcontainer.json", ".gitattributes", ".gitignore", "AGENTS.md",
    "CLAUDE.md", "CONTRIBUTING.md", "docs/architecture.md", "docs/context.md",
    "docs/documentation.md", "docs/glossary.md", "docs/ssot.md",
}


def anchors(text):
    """Якоря заголовков по правилам GitHub."""
    return {re.sub(r"[^\w\- ]", "", heading.lower()).replace(" ", "-")
            for heading in re.findall(r"^#+ (.+)$", text, re.MULTILINE)}


class TemplatesTest(unittest.TestCase):
    def setUp(self):
        self.files = {
            path.relative_to(TEMPLATES).as_posix(): path.read_text(encoding="utf-8")
            for path in TEMPLATES.rglob("*") if path.is_file()}

    def test_file_set(self):
        self.assertEqual(set(self.files), {f"{name}.template" for name in EXPECTED})

    def test_links_lead_to_the_set_or_readme(self):
        for name, text in self.files.items():
            if not name.endswith(".md.template"):
                continue
            for link in re.findall(r"\]\(([^)\s]+)\)", text):
                if "://" in link:
                    continue
                with self.subTest(file=name, link=link):
                    target, _, anchor = link.partition("#")
                    path = (TEMPLATES / name).parent / target
                    path = path.resolve().relative_to(TEMPLATES).as_posix()
                    self.assertIn(path, EXPECTED | {"README.md"})
                    if anchor:
                        self.assertIn(anchor, anchors(self.files[f"{path}.template"]))

    def test_text_files_use_lf(self):
        self.assertEqual(self.files[".gitattributes.template"], "* text=auto eol=lf\n")

    def test_agents_set_the_project_for_new_issues(self):
        self.assertIn("gh issue create --project", self.files["AGENTS.md.template"])

    def test_commit_example_is_conventional(self):
        text = self.files["CONTRIBUTING.md.template"]
        example = re.search(r"```text\n(.+?)\n\nRefs: #\d+\n```", text)
        self.assertIsNotNone(example)
        self.assertRegex(example[1], r"^[a-z]+\([a-z-]+\): [a-z].*[^.]$")


if __name__ == "__main__":
    unittest.main()

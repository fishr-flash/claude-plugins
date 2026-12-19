"""Тесты заглушки инструмента create_repository.sh."""

import subprocess
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "create_repository.sh"


def run(*args):
    return subprocess.run(
        ["bash", str(SCRIPT), *args],
        capture_output=True, text=True, timeout=30, check=False)


class CreateRepositoryStubTest(unittest.TestCase):
    def test_returns_stub_result_for_name(self):
        proc = run("--name", "notes-app")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        root = ET.fromstring(proc.stdout)
        self.assertEqual(root.tag, "result")
        self.assertEqual(root.findtext("status"), "stub")
        self.assertEqual(root.findtext("name"), "notes-app")

    def test_result_has_only_status_and_name(self):
        root = ET.fromstring(run("--name", "notes-app").stdout)
        self.assertEqual([child.tag for child in root], ["status", "name"])

    def test_name_is_passed_unchanged(self):
        root = ET.fromstring(run("--name", "My.Repo_1-x").stdout)
        self.assertEqual(root.findtext("name"), "My.Repo_1-x")

    def test_xml_special_characters_are_escaped(self):
        root = ET.fromstring(run("--name", "a&b<c>d").stdout)
        self.assertEqual(root.findtext("name"), "a&b<c>d")

    def test_missing_name_fails_without_result(self):
        proc = run()
        self.assertNotEqual(proc.returncode, 0)
        self.assertEqual(proc.stdout, "")
        self.assertNotEqual(proc.stderr, "")

    def test_empty_name_fails_without_result(self):
        proc = run("--name", "")
        self.assertNotEqual(proc.returncode, 0)
        self.assertEqual(proc.stdout, "")

    def test_name_without_value_fails(self):
        proc = run("--name")
        self.assertNotEqual(proc.returncode, 0)
        self.assertEqual(proc.stdout, "")

    def test_unknown_parameter_fails(self):
        proc = run("--name", "notes-app", "--private")
        self.assertNotEqual(proc.returncode, 0)
        self.assertEqual(proc.stdout, "")


if __name__ == "__main__":
    unittest.main()

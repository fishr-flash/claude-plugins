"""Тесты .devcontainer/init_claude_settings.py.

Скрипт проверяет в `.claude/settings.local.json` параметр `syncClaudeAiPlugins`
(docs/development-environment.md, подраздел «Claude Code»). Каждый тест работает
во временном каталоге: реальные настройки не затрагиваются.
"""
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = (Path(__file__).resolve().parent.parent.parent
          / ".devcontainer" / "init_claude_settings.py")

sys.dont_write_bytecode = True  # тесты не оставляют __pycache__ в репозитории
_spec = importlib.util.spec_from_file_location("init_claude_settings", SCRIPT)
init = importlib.util.module_from_spec(_spec)
sys.modules["init_claude_settings"] = init
_spec.loader.exec_module(init)

KEY = "syncClaudeAiPlugins"


class InitClaudeSettingsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / ".claude" / "settings.local.json"

    def write(self, text):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(text, encoding="utf-8")

    def read(self):
        return json.loads(self.path.read_text(encoding="utf-8"))

    def test_creates_missing_file_and_directory(self):
        self.assertEqual(init.ensure_sync_disabled(self.path), "created")
        self.assertEqual(self.read(), {KEY: False})

    def test_adds_key_and_keeps_other_settings(self):
        original = {
            "skillOverrides": {"anthropic-skills:computer-use": "user-invocable-only"},
            "note": "русский текст",
        }
        self.write(json.dumps(original, ensure_ascii=False))
        self.assertEqual(init.ensure_sync_disabled(self.path), "added")
        self.assertEqual(self.read(), {**original, KEY: False})

    def test_adds_key_to_empty_object(self):
        self.write("{}")
        self.assertEqual(init.ensure_sync_disabled(self.path), "added")
        self.assertEqual(self.read(), {KEY: False})

    def test_keeps_existing_false_untouched(self):
        text = '{"syncClaudeAiPlugins":false,"a":1}'
        self.write(text)
        self.assertEqual(init.ensure_sync_disabled(self.path), "kept")
        self.assertEqual(self.path.read_text(encoding="utf-8"), text)

    def test_keeps_existing_true_untouched(self):
        text = '{"syncClaudeAiPlugins": true}'
        self.write(text)
        self.assertEqual(init.ensure_sync_disabled(self.path), "kept")
        self.assertEqual(self.path.read_text(encoding="utf-8"), text)

    def test_invalid_json_is_an_error_and_file_is_kept(self):
        self.write('{"a": ')
        with self.assertRaises(init.SettingsError):
            init.ensure_sync_disabled(self.path)
        self.assertEqual(self.path.read_text(encoding="utf-8"), '{"a": ')

    def test_non_object_json_is_an_error_and_file_is_kept(self):
        self.write("[1, 2]")
        with self.assertRaises(init.SettingsError):
            init.ensure_sync_disabled(self.path)
        self.assertEqual(self.path.read_text(encoding="utf-8"), "[1, 2]")

    def run_cli(self, *args, cwd=None):
        return subprocess.run(
            [sys.executable, "-B", str(SCRIPT), *args],
            cwd=cwd or self.root, capture_output=True, text=True)

    def test_cli_uses_default_path_in_current_directory(self):
        result = self.run_cli()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.read(), {KEY: False})

    def test_cli_accepts_explicit_path(self):
        target = self.root / "other.json"
        result = self.run_cli(str(target))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(target.read_text(encoding="utf-8")), {KEY: False})
        self.assertFalse(self.path.exists())

    def test_cli_reports_error_with_nonzero_exit_and_keeps_file(self):
        self.write("not json")
        result = self.run_cli()
        self.assertEqual(result.returncode, 1)
        self.assertIn("settings.local.json", result.stderr)
        self.assertEqual(self.path.read_text(encoding="utf-8"), "not json")


if __name__ == "__main__":
    unittest.main()

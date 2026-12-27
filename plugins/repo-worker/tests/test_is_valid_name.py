"""Тесты скрипта проверки имени репозитория is_valid_name.sh."""

import shutil
import string
import subprocess
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "is_valid_name.sh"
BASH = shutil.which("bash")
ALLOWED = string.ascii_letters + string.digits + "._-"


def run(stdin, *args, env=None):
    return subprocess.run(
        [BASH, str(SCRIPT), *args],
        input=stdin, capture_output=True, timeout=30, check=False, env=env)


def run_source(code, *args):
    """Подключает файл через source и выполняет code; имена — в $2 и далее."""
    return subprocess.run(
        [BASH, "-c", f'source "$1"\n{code}', "bash", str(SCRIPT), *args],
        input=b"stdin-data\n", capture_output=True, timeout=30, check=False)


class ContractCase(unittest.TestCase):
    def check_result(self, proc, code, status, reason=None):
        self.assertEqual(proc.returncode, code, proc)
        self.assertEqual(proc.stderr, b"")
        root = ET.fromstring(proc.stdout)
        self.assertEqual(root.tag, "result")
        self.assertEqual(root.findtext("status"), status)
        self.assertEqual(root.findtext("reason"), reason)
        tags = [child.tag for child in root]
        if reason is None:
            self.assertEqual(tags, ["status"])
        else:
            self.assertEqual(tags, ["status", "reason", "message"])
            self.assertTrue(root.findtext("message"))

    def check_valid(self, name, **kwargs):
        self.check_result(run(name.encode() + b"\n", **kwargs), 0, "valid")

    def check_invalid(self, name, reason, **kwargs):
        data = name if isinstance(name, bytes) else name.encode()
        self.check_result(run(data + b"\n", **kwargs), 10, "invalid", reason)


class NameRulesTest(ContractCase):
    def test_ordinary_names_are_valid(self):
        for name in ("notes-app", "My.Repo_1-x", ".github", "my--app", "-n",
                     "-e", "a", "0", "...", "_"):
            with self.subTest(name=name):
                self.check_valid(name)

    def test_every_allowed_character_is_valid(self):
        self.check_valid(ALLOWED)

    def test_every_other_ascii_character_is_invalid(self):
        for code in range(128):
            if chr(code) in ALLOWED:
                continue
            with self.subTest(code=code):
                self.check_invalid(b"a" + bytes([code]) + b"b", "invalid_characters")

    def test_forbidden_character_at_the_edges_is_invalid(self):
        for name in (" ab", "ab ", "\nab", "ab\n", "ab\r", " ", "*", "\n"):
            with self.subTest(name=name):
                self.check_invalid(name, "invalid_characters")

    def test_non_ascii_names_are_invalid_in_any_locale(self):
        names = ("заметки", "notes-\u0430pp", "caf\u00e9", "\uff41bc",
                 "\u0131", b"\xff", b"a\xc3")
        for locale in ("C", "C.UTF-8", "en_US.UTF-8"):
            for name in names:
                with self.subTest(locale=locale, name=name):
                    self.check_invalid(
                        name, "invalid_characters", env={"LC_ALL": locale})

    def test_allowed_characters_are_valid_in_any_locale(self):
        for locale in ("C", "C.UTF-8", "en_US.UTF-8"):
            with self.subTest(locale=locale):
                self.check_valid(ALLOWED, env={"LC_ALL": locale})

    def test_length_limit(self):
        self.check_valid("a" * 100)
        self.check_invalid("a" * 101, "too_long")

    def test_reserved_names(self):
        self.check_invalid(".", "reserved_name")
        self.check_invalid("..", "reserved_name")

    def test_reserved_suffixes(self):
        for name in ("notes.git", "notes.GIT", "notes.Git", ".git", "notes.wiki"):
            with self.subTest(name=name):
                self.check_invalid(name, "reserved_suffix")

    def test_names_similar_to_reserved_suffixes_are_valid(self):
        for name in ("git", "notes-git", "notes.git.x", ".github", "notes.WIKI",
                     "wiki", "notes.git-"):
            with self.subTest(name=name):
                self.check_valid(name)

    def test_invalid_characters_take_precedence_over_length(self):
        self.check_invalid("a" * 101 + "!", "invalid_characters")


class InputTest(ContractCase):
    def test_input_without_trailing_newline_is_accepted(self):
        self.check_result(run(b"notes-app"), 0, "valid")

    def test_nul_byte_is_invalid(self):
        for data in (b"notes\0app\n", b"notes\0", b"\0"):
            with self.subTest(data=data):
                self.check_result(run(data), 10, "invalid", "invalid_characters")

    def test_empty_name(self):
        for data in (b"", b"\n"):
            with self.subTest(data=data):
                self.check_result(run(data), 11, "invalid_arguments", "empty_name")

    def test_arguments_are_rejected(self):
        for args in (("notes-app",), ("--name", "notes-app"), ("",)):
            with self.subTest(args=args):
                self.check_result(
                    run(b"notes-app\n", *args),
                    11, "invalid_arguments", "unexpected_argument")

    def test_name_is_not_included_in_the_result(self):
        self.assertNotIn(b"SECRET", run(b"SECRET<&>\n").stdout)

    def test_works_without_external_commands(self):
        self.check_valid("notes-app", env={"PATH": ""})
        self.check_invalid("a b", "invalid_characters", env={"PATH": ""})

    def test_documented_command_passes_shell_characters_literally(self):
        name = "x'; echo INJECTED; '\"$(echo INJECTED)`echo INJECTED`\\"
        command = (f"bash \"{SCRIPT}\" <<'REPO_NAME_EOF'\n"
                   f"{name}\nREPO_NAME_EOF\n")
        proc = subprocess.run(
            [BASH, "-c", command], capture_output=True, timeout=30, check=False)
        self.check_result(proc, 10, "invalid", "invalid_characters")
        self.assertNotIn(b"INJECTED", proc.stdout)

    def test_output_failure_is_not_reported_as_valid(self):
        proc = subprocess.run(
            [BASH, "-c", 'bash "$1" >&-', "bash", str(SCRIPT)],
            input=b"notes-app\n", capture_output=True, timeout=30, check=False)
        self.assertNotIn(proc.returncode, (0, 10, 11))


class SourceTest(unittest.TestCase):
    def test_source_only_defines_the_function(self):
        proc = run_source(
            'IFS= read -r line; declare -F; echo "$line"')
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stderr, b"")
        self.assertEqual(
            proc.stdout, b"declare -f is_valid_name\nstdin-data\n")

    def test_function_accepts_valid_name_and_clears_step_variables(self):
        proc = run_source(
            'STEP_REASON=old; STEP_MESSAGE=old\n'
            'is_valid_name "$2"; echo "$?[$STEP_REASON][$STEP_MESSAGE]"',
            "notes-app")
        self.assertEqual(proc.stdout, b"0[][]\n")
        self.assertEqual(proc.stderr, b"")

    def test_function_reports_reason(self):
        for name, reason in (("a b", "invalid_characters"), ("a\n", "invalid_characters"),
                             ("a" * 101, "too_long"), ("..", "reserved_name"),
                             ("", "empty_name")):
            with self.subTest(name=name):
                proc = run_source(
                    'is_valid_name "$2"; echo "$? $STEP_REASON"; '
                    '[ -n "$STEP_MESSAGE" ]', name)
                self.assertEqual(proc.stdout.decode(), f"1 {reason}\n")
                self.assertEqual(proc.returncode, 0)

    def test_function_keeps_the_caller_locale(self):
        proc = run_source(
            'LC_ALL=C.UTF-8; is_valid_name "$2"; echo "$LC_ALL"; s=я; echo "${#s}"',
            "notes-app")
        self.assertEqual(proc.stdout, b"C.UTF-8\n1\n")


if __name__ == "__main__":
    unittest.main()

"""Тесты инструмента create_repository.sh. GitHub имитируется поддельным gh."""

import os
import shutil
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "create_repository.sh"
BASH = shutil.which("bash")

# Записывает аргументы вызова и отвечает по переменным FAKE_*.
FAKE_GH = f"""#!{BASH}
printf '%s\\n' "$*" >> "$FAKE_LOG"
case "$*" in
  *"--method POST"*)
    printf '%s' "$FAKE_CREATE_OUT"
    printf '%s' "$FAKE_CREATE_ERR" >&2
    exit "$FAKE_CREATE_RC" ;;
  *)
    printf '%s' "$FAKE_USER_OUT"
    printf '%s' "$FAKE_USER_ERR" >&2
    exit "$FAKE_USER_RC" ;;
esac
"""

URL = "https://github.com/owner/notes-app"
USER_OK = ("HTTP/2.0 200 OK\r\nX-Accepted-Oauth-Scopes: \r\n"
           "X-Oauth-Scopes: gist, read:org, repo\r\n\r\nowner\n")
TAKEN = ('{"message":"Repository creation failed.","errors":[{"field":"name",'
         '"message":"name already exists on this account"}],"status":"422"}')


def created(name="notes-app", private="true", url=URL):
    return f"repo_name={name} repo_private={private} repo_url={url}\n"


class CreateRepositoryTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.bin = Path(tmp.name) / "bin"
        self.bin.mkdir()
        self.log = Path(tmp.name) / "log"
        gh = self.bin / "gh"
        gh.write_text(FAKE_GH, encoding="utf-8")
        gh.chmod(0o755)

    def run_tool(self, *args, script=None, cwd=None, **fake):
        self.log.write_text("", encoding="utf-8")
        # В PATH только поддельный gh: настоящий недоступен ни в одном тесте.
        env = {
            "PATH": str(self.bin), "FAKE_LOG": str(self.log),
            "FAKE_USER_OUT": USER_OK, "FAKE_USER_ERR": "", "FAKE_USER_RC": "0",
            "FAKE_CREATE_OUT": created(), "FAKE_CREATE_ERR": "",
            "FAKE_CREATE_RC": "0",
        }
        env.update({f"FAKE_{k.upper()}": str(v) for k, v in fake.items()})
        return subprocess.run(
            [BASH, str(script or SCRIPT), *args], capture_output=True, text=True,
            timeout=30, check=False, env=env, cwd=cwd)

    def calls(self):
        return self.log.read_text(encoding="utf-8").splitlines()

    def creations(self):
        return [call for call in self.calls() if "--method POST" in call]

    def check(self, proc, code, status, reason=None):
        self.assertEqual(proc.returncode, code, proc)
        self.assertEqual(proc.stderr, "")
        root = ET.fromstring(proc.stdout)
        self.assertEqual(root.tag, "result")
        self.assertEqual(root.findtext("status"), status)
        self.assertEqual(root.findtext("reason"), reason)
        if reason is not None:
            self.assertTrue(root.findtext("message"))
        return root

    def steps(self, root, element):
        return [step.text for step in root.findall(f"{element}/step")]

    # Успешное создание

    def test_creates_private_repository_with_readme(self):
        root = self.check(self.run_tool("--name", "notes-app"), 0, "created")
        self.assertEqual(root.findtext("repository/name"), "notes-app")
        self.assertEqual(root.findtext("repository/url"), URL)
        self.assertEqual(
            self.steps(root, "done"), ["create_repository", "verify_repository"])
        self.assertEqual(
            [child.tag for child in root], ["status", "repository", "done"])
        self.assertEqual(len(self.calls()), 2)
        self.assertNotIn("--method", self.calls()[0])
        for part in ("--hostname github.com", " user/repos ", "-f name=notes-app ",
                     "-F private=true", "-F auto_init=true"):
            self.assertIn(part, self.calls()[1])

    def test_token_without_scopes_header_is_accepted(self):
        for out in ("HTTP/2.0 200 OK\r\n\r\nowner\n",
                    "HTTP/2.0 200 OK\r\nX-Oauth-Scopes: \r\n\r\nowner\n"):
            with self.subTest(out=out):
                self.check(
                    self.run_tool("--name", "notes-app", user_out=out), 0, "created")

    def test_gh_warnings_do_not_break_the_result(self):
        self.check(
            self.run_tool("--name", "notes-app", create_err="warning: x\n"),
            0, "created")

    def test_runs_from_the_script_directory(self):
        proc = self.run_tool(
            "--name", "notes-app", script="create_repository.sh", cwd=SCRIPT.parent)
        self.check(proc, 0, "created")

    # Отказ до обращения к GitHub

    def test_invalid_arguments(self):
        cases = {
            (): "missing_name",
            ("--name",): "missing_value",
            ("--name", ""): "empty_name",
            ("notes-app",): "unexpected_argument",
            ("--public",): "unexpected_argument",
            ("--name", "a", "--private"): "unexpected_argument",
            ("--name", "a", "--name", "b"): "unexpected_argument",
        }
        for args, reason in cases.items():
            with self.subTest(args=args):
                self.check(self.run_tool(*args), 11, "invalid_arguments", reason)
                self.assertEqual(self.calls(), [])

    def test_invalid_name_is_refused_without_calling_gh(self):
        for name in ("a b", "..", "a" * 101, "x<&>", "a\nb"):
            with self.subTest(name=name):
                self.check(
                    self.run_tool("--name", name), 10, "refused", "invalid_name")
                self.assertEqual(self.calls(), [])

    # Предварительные проверки

    def test_missing_gh_is_refused(self):
        (self.bin / "gh").unlink()
        self.check(
            self.run_tool("--name", "notes-app"), 10, "refused", "gh_not_found")

    def test_failed_preflight_prevents_creation(self):
        cases = (
            ({"user_rc": 4, "user_err": "run: gh auth login"}, "not_authenticated"),
            ({"user_rc": 1, "user_err": "gh: Bad credentials (HTTP 401)"},
             "not_authenticated"),
            ({"user_rc": 1, "user_err": "gh: Forbidden (HTTP 403)"},
             "access_forbidden"),
            ({"user_rc": 1, "user_err": "gh: Oops (HTTP 503)"}, "github_unavailable"),
            ({"user_rc": 1, "user_err": "connection refused"}, "github_unavailable"),
            ({"user_rc": 0,
              "user_out": "HTTP/2.0 200 OK\r\nX-Oauth-Scopes: gist, public_repo\r\n\r\n"},
             "insufficient_permissions"),
        )
        for fake, reason in cases:
            with self.subTest(fake=fake):
                proc = self.run_tool("--name", "notes-app", **{"user_out": "", **fake})
                self.check(proc, 10, "refused", reason)
                self.assertEqual(self.creations(), [])

    # Исходы создания

    def test_rejected_creation_is_refused(self):
        cases = (
            (1, TAKEN, "gh: Repository creation failed. (HTTP 422)", "name_taken"),
            (1, "{}", "gh: Validation Failed (HTTP 422)", "creation_rejected"),
            (1, "{}", "gh: Not Found (HTTP 404)", "creation_rejected"),
            (1, "{}", "gh: Forbidden (HTTP 403)", "access_forbidden"),
            (1, "{}", "gh: Bad credentials (HTTP 401)", "not_authenticated"),
            (4, "", "run: gh auth login", "not_authenticated"),
        )
        for code, out, err, reason in cases:
            with self.subTest(err=err):
                proc = self.run_tool(
                    "--name", "notes-app", create_rc=code, create_out=out,
                    create_err=err)
                self.check(proc, 10, "refused", reason)
                self.assertEqual(len(self.creations()), 1)

    def test_unconfirmed_creation_is_unknown(self):
        cases = (
            (1, "", "timeout", "no_confirmation"),
            (1, "", "gh: Server Error (HTTP 502)", "no_confirmation"),
            (1, "", "gh: Request Timeout (HTTP 408)", "no_confirmation"),
            (2, "", "", "no_confirmation"),
            (0, "", "", "unexpected_response"),
            (0, created(url="https://example.com/owner/notes-app"), "",
             "unexpected_response"),
            (0, created(name="<b>"), "", "unexpected_response"),
            (0, created(url="https://github.com/owner/other-repo"), "",
             "unexpected_response"),
            (0, created(url="https://github.com/owner/my-notes-app"), "",
             "unexpected_response"),
            (0, created(url=URL + "/extra?x=1"), "", "unexpected_response"),
            (0, "x" + created(), "", "unexpected_response"),
        )
        for code, out, err, reason in cases:
            with self.subTest(out=out, err=err):
                proc = self.run_tool(
                    "--name", "notes-app", create_rc=code, create_out=out,
                    create_err=err)
                root = self.check(proc, 13, "unknown", reason)
                self.assertEqual(root.findtext("repository/name"), "notes-app")
                self.assertIsNone(root.find("repository/url"))
                self.assertEqual(root.findtext("failed_step"), "create_repository")
                self.assertEqual(
                    self.steps(root, "unconfirmed"), ["create_repository"])
                self.assertEqual(self.steps(root, "not_done"), ["verify_repository"])
                self.assertIsNone(root.find("done"))
                self.assertEqual(len(self.creations()), 1)

    def test_mismatched_repository_is_partial(self):
        other = "https://github.com/owner/other"
        for out, name, url, reason in (
                (created(name="other", url=other), "other", other, "unexpected_name"),
                (created(private="false"), "notes-app", URL, "unexpected_visibility")):
            with self.subTest(out=out):
                root = self.check(
                    self.run_tool("--name", "notes-app", create_out=out),
                    12, "partial", reason)
                self.assertEqual(root.findtext("repository/name"), name)
                self.assertEqual(root.findtext("repository/url"), url)
                self.assertEqual(root.findtext("failed_step"), "verify_repository")
                self.assertEqual(self.steps(root, "done"), ["create_repository"])
                self.assertEqual(self.steps(root, "not_done"), ["verify_repository"])

    def test_gh_output_is_not_disclosed(self):
        proc = self.run_tool(
            "--name", "notes-app", create_rc=1, create_out="SECRET", create_err="SECRET")
        self.assertNotIn("SECRET", proc.stdout + proc.stderr)

    # Сбой инструмента

    def test_missing_module_is_not_success(self):
        for module in ("is_valid_name.sh", "lib/result.sh", "lib/preflight.sh",
                       "lib/repository.sh"):
            with self.subTest(module=module), tempfile.TemporaryDirectory() as tmp:
                scripts = Path(tmp) / "scripts"
                shutil.copytree(SCRIPT.parent, scripts)
                (scripts / module).unlink()
                proc = self.run_tool(
                    "--name", "notes-app", script=scripts / "create_repository.sh")
                self.assertNotIn(proc.returncode, (0, 10, 11, 12, 13))
                self.assertEqual(self.creations(), [])

    def test_output_failure_is_not_success(self):
        env = dict(os.environ, FAKE_LOG=str(self.log), PATH=str(self.bin),
                   FAKE_USER_OUT=USER_OK, FAKE_USER_ERR="", FAKE_USER_RC="0",
                   FAKE_CREATE_OUT=created(), FAKE_CREATE_ERR="", FAKE_CREATE_RC="0")
        proc = subprocess.run(
            [BASH, "-c", f'"{BASH}" "$1" --name notes-app >&-', "bash", str(SCRIPT)],
            capture_output=True, timeout=30, check=False, env=env)
        self.assertNotIn(proc.returncode, (0, 10, 11, 12, 13))


if __name__ == "__main__":
    unittest.main()

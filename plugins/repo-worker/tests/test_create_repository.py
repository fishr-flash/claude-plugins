"""Тесты инструмента create_repository.sh. GitHub имитируется поддельным gh."""

import os
import re
import shutil
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

PLUGIN = Path(__file__).resolve().parent.parent
SCRIPT = PLUGIN / "scripts" / "create_repository.sh"
TEMPLATES = PLUGIN / "templates" / "repository"
PROJECT_DOC = (PLUGIN.parents[1] / "docs/plugins/repo-worker/agents/repo-own-agent"
               / "repository-project.md")
BASH = shutil.which("bash")

# Записывает аргументы вызова одной строкой (перевод строки — как \n) и отвечает по переменным FAKE_*.
FAKE_GH = f"""#!{BASH}
args="$*"
printf '%s\\n' "${{args//$'\\n'/\\\\n}}" >> "$FAKE_LOG"
case "$*" in
  *"createProjectV2("*) step=PROJECT ;;
  *"updateProjectV2Field("*) step=BOARD ;;
  *"createProjectV2Field("*) step=CUSTOM ;;
  *" graphql "*) step=FIELDS ;;
  *"--method DELETE "*"/labels/"*) step=UNLABEL ;;
  *"--method POST "*"/labels "*) step=LABEL ;;
  *"/labels?"*) step=LABELS ;;
  *" user/repos "*) step=CREATE ;;
  *"/branches/"*) step=BRANCH ;;
  *"/git/trees "*) step=TREE ;;
  *"/git/commits "*) step=COMMIT ;;
  *"/git/refs/heads/"*) step=REF ;;
  *) step=USER ;;
esac
out="FAKE_${{step}}_OUT" err="FAKE_${{step}}_ERR" rc="FAKE_${{step}}_RC"
printf '%s' "${{!out}}"
printf '%s' "${{!err}}" >&2
exit "${{!rc}}"
"""

URL = "https://github.com/owner/notes-app"
USER_OK = ("HTTP/2.0 200 OK\r\nX-Accepted-Oauth-Scopes: \r\n"
           "X-Oauth-Scopes: gist, project, read:org, repo\r\n\r\nowner\n")
TAKEN = ('{"message":"Repository creation failed.","errors":[{"field":"name",'
         '"message":"name already exists on this account"}],"status":"422"}')


HEAD, TREE, NEW_TREE, COMMIT = (char * 40 for char in "abcd")
STEPS = ["create_repository", "verify_repository", "write_files",
         "configure_labels", "create_project", "configure_project"]
PROJECT_URL = "https://github.com/users/owner/projects/7"
LABELS = ["feature", "bug", "docs", "maintenance", "research", "blocked"]
# Ответ GraphQL об отказе: HTTP 200, gh завершается с кодом 1 без «(HTTP …)».
GRAPHQL_REFUSAL = {"out": '{"data":null,"errors":[{"type":"FORBIDDEN","message":"x"}]}',
                   "err": "gh: x", "rc": 1}


def created(name="notes-app", private="true", url=URL, branch="main"):
    return (f"repo_name={name} repo_private={private} repo_url={url} "
            f"repo_branch={branch} repo_id=R_1 owner_id=U_1=\n")


def project(url=PROJECT_URL, public="false"):
    return f"project_id=PVT_1 project_url={url} project_public={public}\n"


def fake_env(**fake):
    """Ответы поддельного gh: по умолчанию все запросы успешны."""
    env = {
        "USER_OUT": USER_OK, "CREATE_OUT": created(),
        "BRANCH_OUT": f"head_sha={HEAD} tree_sha={TREE}\n",
        "TREE_OUT": f"new_tree={NEW_TREE}\n",
        "COMMIT_OUT": f"new_commit={COMMIT}\n",
        "REF_OUT": f"ref_sha={COMMIT}\n",
        "LABELS_OUT": "labels_count=2\nlabel=bug\nlabel=good%20first%20issue\n",
        "UNLABEL_OUT": "", "LABEL_OUT": "label_created=x\n",
        "PROJECT_OUT": project(),
        "FIELDS_OUT": ("status_id=F_1 todo_id=o1 progress_id=o2 done_id=o3 "
                       "view_id=V_1\n"),
        "BOARD_OUT": "statuses=Backlog|Ready|In progress|Done view=BOARD_LAYOUT\n",
        "CUSTOM_OUT": "Priority=P0|P1|P2 Size=XS|S|M|L|XL\n",
    }
    for step in ("USER", "CREATE", "BRANCH", "TREE", "COMMIT", "REF", "LABELS",
                 "UNLABEL", "LABEL", "PROJECT", "FIELDS", "BOARD",
                 "CUSTOM"):
        env[f"{step}_ERR"] = ""
        env[f"{step}_RC"] = "0"
    env.update({key.upper(): str(value) for key, value in fake.items()})
    return {f"FAKE_{key}": value for key, value in env.items()}


def template_files(root=TEMPLATES):
    return {path.relative_to(root).as_posix().removesuffix(".template"): path
            for path in root.rglob("*") if path.is_file()}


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
        env = {"PATH": str(self.bin), "FAKE_LOG": str(self.log), **fake_env(**fake)}
        return subprocess.run(
            [BASH, str(script or SCRIPT), *args], capture_output=True, text=True,
            timeout=30, check=False, env=env, cwd=cwd)

    def calls(self):
        return self.log.read_text(encoding="utf-8").splitlines()

    def creations(self):
        return [call for call in self.calls() if " user/repos " in call]

    def copy_plugin(self):
        """Копия скриптов и заготовок, которую тест может испортить."""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name) / "plugin copy"
        for name in ("scripts", "templates"):
            shutil.copytree(PLUGIN / name, root / name)
        return root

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
        self.assertEqual(self.steps(root, "done"), STEPS)
        self.assertEqual(
            [child.tag for child in root],
            ["status", "repository", "project", "done"])
        self.assertEqual(len(self.calls()), 19)
        self.assertNotIn("--method", self.calls()[0])
        for call in self.calls():
            self.assertIn("--hostname github.com ", call)
        for part in (" user/repos ", "-f name=notes-app ",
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

    def test_missing_scopes_are_refused_with_a_command(self):
        for scopes, missing in (("gist, repo", "project"),
                                ("gist, read:project, repo", "project"),
                                ("gist, project", "repo"),
                                ("gist, public_repo", "repo,project")):
            with self.subTest(scopes=scopes):
                proc = self.run_tool(
                    "--name", "notes-app",
                    user_out=f"HTTP/2.0 200 OK\r\nX-Oauth-Scopes: {scopes}\r\n\r\n")
                root = self.check(proc, 10, "refused", "insufficient_permissions")
                self.assertTrue(root.findtext("message").endswith(
                    f"run: gh auth refresh -s {missing}"))
                self.assertEqual(len(self.calls()), 1)

    def test_missing_login_is_refused_with_a_command(self):
        for step in ("user", "create"):
            with self.subTest(step=step):
                proc = self.run_tool(
                    "--name", "notes-app", **{f"{step}_rc": 4, f"{step}_out": ""})
                root = self.check(proc, 10, "refused", "not_authenticated")
                self.assertTrue(root.findtext("message").endswith(
                    "run: gh auth login -s project"))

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
                self.assertEqual(self.steps(root, "not_done"), STEPS[1:])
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
                self.assertEqual(self.steps(root, "not_done"), STEPS[1:])
                self.assertEqual(len(self.calls()), 2)

    # Запись набора файлов

    def test_writes_all_templates_in_one_commit(self):
        self.check(self.run_tool("--name", "notes-app"), 0, "created")
        branch, tree, commit, ref = self.calls()[2:6]
        self.assertIn(" repos/owner/notes-app/branches/main ", branch)
        self.assertNotIn("--method", branch)

        self.assertIn("--method POST repos/owner/notes-app/git/trees ", tree)
        self.assertIn(f"-f base_tree={TREE} ", tree)
        # Настоящий gh обрабатывает все -f раньше всех -F: при смешении содержимое
        # досталось бы другому файлу.
        self.assertNotIn("-F ", tree.split(" -f tree[]")[1])
        sent = dict(re.findall(
            r"-f tree\[\]\[path\]=(\S+) -f tree\[\]\[mode\]=100644 "
            r"-f tree\[\]\[type\]=blob -f tree\[\]\[content\]=(.+?)"
            r"(?= -f tree\[\]\[path\]=| --jq )", tree))
        self.assertEqual(tree.count("tree[][path]="), len(sent))
        self.assertEqual(sent, {
            name: path.read_text(encoding="utf-8").replace("\n", "\\n")
            for name, path in template_files().items()})

        self.assertIn("--method POST repos/owner/notes-app/git/commits ", commit)
        for part in ("-f message=chore(repo): add predefined project files ",
                     f"-f tree={NEW_TREE} ", f"-f parents[]={HEAD} "):
            self.assertIn(part, commit)
        self.assertEqual(commit.count("parents[]"), 1)

        self.assertIn(
            "--method PATCH repos/owner/notes-app/git/refs/heads/main ", ref)
        for part in (f"-f sha={COMMIT} ", "-F force=false "):
            self.assertIn(part, ref)

    def test_uses_the_default_branch_from_github(self):
        proc = self.run_tool("--name", "notes-app", create_out=created(branch="trunk"))
        self.check(proc, 0, "created")
        self.assertIn("/branches/trunk ", self.calls()[2])
        self.assertIn("/git/refs/heads/trunk ", self.calls()[5])

    def test_unwritten_files_are_partial(self):
        failure = {"out": "", "err": "gh: Oops (HTTP 500)", "rc": 1}
        cases = [({"create_out": created(branch=branch)}, 2)
                 for branch in ("", "a?b", "a/../b")]
        for number, step in enumerate(("branch", "tree", "commit"), 3):
            cases.append(({f"{step}_{k}": v for k, v in failure.items()}, number))
            cases.append(({f"{step}_out": "unexpected"}, number))
        cases += [({"ref_out": "{}", "ref_err": err, "ref_rc": code}, 6)
                  for code, err in ((1, "gh: Not a fast forward (HTTP 422)"),
                                    (1, "gh: Forbidden (HTTP 403)"),
                                    (4, "run: gh auth login"))]
        for fake, calls in cases:
            with self.subTest(fake=fake):
                root = self.check(self.run_tool("--name", "notes-app", **fake),
                                  12, "partial", "files_not_written")
                self.assertEqual(root.findtext("repository/url"), URL)
                self.assertEqual(root.findtext("failed_step"), "write_files")
                self.assertEqual(self.steps(root, "done"), STEPS[:2])
                self.assertEqual(self.steps(root, "not_done"), STEPS[2:])
                self.assertIsNone(root.find("project"))
                self.assertIsNone(root.find("unconfirmed"))
                self.assertEqual(len(self.calls()), calls)

    def test_unconfirmed_files_are_partial(self):
        for code, out, err in ((1, "", "timeout"),
                               (1, "", "gh: Bad Gateway (HTTP 502)"),
                               (1, "", "gh: Request Timeout (HTTP 408)"),
                               (0, "", ""),
                               (0, f"ref_sha={HEAD}\n", "")):
            with self.subTest(out=out, err=err):
                root = self.check(
                    self.run_tool("--name", "notes-app", ref_rc=code, ref_out=out,
                                  ref_err=err),
                    12, "partial", "files_unconfirmed")
                self.assertEqual(root.findtext("failed_step"), "write_files")
                self.assertEqual(self.steps(root, "done"), STEPS[:2])
                self.assertEqual(self.steps(root, "unconfirmed"), ["write_files"])
                self.assertEqual(self.steps(root, "not_done"), STEPS[3:])
                self.assertEqual(len(self.calls()), 6)

    def test_missing_template_is_refused_without_calling_gh(self):
        for name in template_files():
            for spoil in (Path.unlink, lambda path: path.write_text("")):
                with self.subTest(name=name, spoil=spoil):
                    plugin = self.copy_plugin()
                    spoil(plugin / "templates/repository" / f"{name}.template")
                    proc = self.run_tool(
                        "--name", "notes-app",
                        script=plugin / "scripts/create_repository.sh")
                    self.check(proc, 10, "refused", "templates_unavailable")
                    self.assertEqual(self.calls(), [])

    # Лейблы и проект

    def check_stopped(self, step, bucket, reason, **fake):
        """Сбой на шаге step; шаг попадает в bucket, следующие — в not_done."""
        root = self.check(
            self.run_tool("--name", "notes-app", **fake), 12, "partial", reason)
        number = STEPS.index(step)
        self.assertEqual(root.findtext("repository/url"), URL)
        self.assertEqual(root.findtext("failed_step"), step)
        self.assertEqual(self.steps(root, "done"), STEPS[:number])
        rest = {"unconfirmed": [], "not_done": STEPS[number + 1:]}
        rest[bucket] = [step] + rest[bucket]
        for element, steps in rest.items():
            self.assertEqual(self.steps(root, element), steps)
        return root

    def test_replaces_labels(self):
        self.check(self.run_tool("--name", "notes-app"), 0, "created")
        calls = [call for call in self.calls() if "/labels" in call]
        self.assertIn(" repos/owner/notes-app/labels?per_page=100 ", calls[0])
        self.assertEqual(
            [call.split("/labels/")[1].split()[0] for call in calls[1:3]],
            ["bug", "good%20first%20issue"])
        created_labels = [re.search(r"-f name=(.+?) -f color=[0-9A-F]{6} "
                                    r"-f description=(.+?) --jq ", call).groups()
                          for call in calls[3:]]
        self.assertEqual([name for name, _ in created_labels], LABELS)
        doc = PROJECT_DOC.read_text(encoding="utf-8")
        for name, description in created_labels:
            self.assertIn(f"| `{name}` | {description} |", doc)

    def test_label_failure_is_partial(self):
        for step in ("labels", "unlabel", "label"):
            for fake in ({"rc": 1, "err": "timeout", "out": ""},
                         {"rc": 1, "err": "gh: Forbidden (HTTP 403)", "out": ""}):
                with self.subTest(step=step, fake=fake):
                    root = self.check_stopped(
                        "configure_labels", "unconfirmed", "labels_incomplete",
                        **{f"{step}_{key}": value for key, value in fake.items()})
                    self.assertIsNone(root.find("project"))

    def test_creates_linked_project_with_board(self):
        root = self.check(self.run_tool("--name", "notes-app"), 0, "created")
        self.assertEqual(root.findtext("project/url"), PROJECT_URL)
        self.assertEqual(
            root.findtext("project/workflows_url"), f"{PROJECT_URL}/workflows")
        create, fields, board, custom = self.calls()[-4:]
        for part in ("ownerId:$owner", "repositoryId:$repository", "title:$title",
                     "-f owner=U_1= ", "-f repository=R_1 ", "-f title=notes-app "):
            self.assertIn(part, create)
        self.assertIn("-f project=PVT_1 ", fields)
        self.assertNotIn("mutation", fields)
        self.assertRegex(
            board, r'\{id:\$todo,name:"Backlog".+\{name:"Ready".+'
                   r'\{id:\$progress,name:"In progress".+\{id:\$done,name:"Done"')
        for part in ('name:"Board",layout:BOARD_LAYOUT', "-f field=F_1 ", "-f todo=o1 ",
                     "-f progress=o2 ", "-f done=o3 ", "-f view=V_1 "):
            self.assertIn(part, board)
        self.assertIn("-f project=PVT_1 ", custom)
        for name, options in (("Priority", ["P0", "P1", "P2"]),
                              ("Size", ["XS", "S", "M", "L", "XL"])):
            field = custom.split(f'name:"{name}",singleSelectOptions:[')[1].split("]")[0]
            self.assertEqual(re.findall(r'name:"(\w+)"', field), options)
            row = ", ".join(f"`{option}`" for option in options)
            self.assertIn(f"| `{name}` | {row} |", PROJECT_DOC.read_text(encoding="utf-8"))

    def test_refused_project_is_partial(self):
        for fake in (GRAPHQL_REFUSAL,
                     {"out": "", "err": "gh: Forbidden (HTTP 403)", "rc": 1}):
            with self.subTest(fake=fake):
                root = self.check_stopped(
                    "create_project", "not_done", "project_not_created",
                    **{f"project_{key}": value for key, value in fake.items()})
                self.assertIsNone(root.find("project"))

    def test_unconfirmed_project_is_partial(self):
        timeout = '{"errors":[{"message":"Something went wrong, may be a timeout"}]}'
        for fake in ({"out": "", "err": "timeout", "rc": 1},
                     {"out": timeout, "err": "gh: x", "rc": 1},
                     {"out": ""},
                     {"out": project(url="https://example.com/projects/7")}):
            with self.subTest(fake=fake):
                root = self.check_stopped(
                    "create_project", "unconfirmed", "project_unconfirmed",
                    **{f"project_{key}": value for key, value in fake.items()})
                self.assertIsNone(root.find("project"))

    def test_public_project_is_partial(self):
        root = self.check_stopped(
            "create_project", "unconfirmed", "project_unconfirmed",
            project_out=project(public="true"))
        self.assertEqual(root.findtext("project/url"), PROJECT_URL)

    def test_incomplete_project_is_partial(self):
        cases = [(step, fake) for step in ("fields", "board", "custom")
                 for fake in (GRAPHQL_REFUSAL, {"out": "", "err": "timeout", "rc": 1})]
        cases += [
            ("fields", {"out": "status_id=F_1 todo_id= progress_id=o2 done_id=o3 "
                               "view_id=V_1\n"}),
            ("board", {"out": "statuses=Todo|Done view=BOARD_LAYOUT\n"}),
            ("board", {"out": "statuses=Backlog|Ready|In progress|Done "
                              "view=TABLE_LAYOUT\n"}),
            ("custom", {"out": "Priority=P0|P1|P2 Size=\n"}),
        ]
        for step, fake in cases:
            with self.subTest(step=step, fake=fake):
                root = self.check_stopped(
                    "configure_project", "unconfirmed", "project_incomplete",
                    **{f"{step}_{key}": value for key, value in fake.items()})
                self.assertEqual(root.findtext("project/url"), PROJECT_URL)

    def test_gh_output_is_not_disclosed(self):
        proc = self.run_tool(
            "--name", "notes-app", create_rc=1, create_out="SECRET", create_err="SECRET")
        self.assertNotIn("SECRET", proc.stdout + proc.stderr)

    # Сбой инструмента

    def test_missing_module_is_not_success(self):
        for module in ("is_valid_name.sh", "lib/result.sh", "lib/preflight.sh",
                       "lib/repository.sh", "lib/files.sh", "lib/project.sh"):
            with self.subTest(module=module):
                scripts = self.copy_plugin() / "scripts"
                (scripts / module).unlink()
                proc = self.run_tool(
                    "--name", "notes-app", script=scripts / "create_repository.sh")
                self.assertNotIn(proc.returncode, (0, 10, 11, 12, 13))
                self.assertEqual(self.creations(), [])

    def test_output_failure_is_not_success(self):
        env = dict(os.environ, FAKE_LOG=str(self.log), PATH=str(self.bin),
                   **fake_env())
        proc = subprocess.run(
            [BASH, "-c", f'"{BASH}" "$1" --name notes-app >&-', "bash", str(SCRIPT)],
            capture_output=True, timeout=30, check=False, env=env)
        self.assertNotIn(proc.returncode, (0, 10, 11, 12, 13))


if __name__ == "__main__":
    unittest.main()

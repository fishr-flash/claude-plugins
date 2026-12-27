"""Тесты scripts/check.py.

Каждый тест строит маленький репозиторий во временном каталоге и подменяет
`claude` фальшивым валидатором, поэтому тесты не ходят в сеть, не требуют
авторизации и не трогают реальный HOME. Тест с настоящим `claude`
(RealValidatorTest) пропускается, если `claude` не установлен.
"""
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "check.py"

sys.dont_write_bytecode = True  # тесты не оставляют __pycache__ в репозитории
_spec = importlib.util.spec_from_file_location("check", SCRIPT)
check = importlib.util.module_from_spec(_spec)
sys.modules["check"] = check
_spec.loader.exec_module(check)


FAKE_CLAUDE = r'''#!{python}
import json, os, sys
from pathlib import Path
here = Path(__file__).resolve().parent
cfg_file = here / "fake_config.json"
cfg = json.loads(cfg_file.read_text()) if cfg_file.exists() else {{}}
args = sys.argv[1:]
target = args[args.index("validate") + 1] if "validate" in args else ""
target = str(Path(target).resolve()) if target else ""
with open(here / "calls.jsonl", "a") as f:
    f.write(json.dumps({{"args": args, "target": target,
                         "home": os.environ.get("HOME"),
                         "env": sorted(os.environ)}}) + "\n")
mode = cfg.get("mode", "ok")
if mode == "crash":
    sys.stderr.write("boom\n")
    sys.exit(3)
if mode == "badjson":
    print("not json")
    sys.exit(0)
report = {{"success": True, "manifest": {{"errors": [], "warnings": []}},
          "contents": [], "directory": None}}
for key, rep in cfg.get("reports", {{}}).items():
    if key in target:
        report = json.loads(json.dumps(rep).replace("{{target}}", target))
print(json.dumps(report))
sys.exit(0 if report.get("success", True) else 1)
'''


def write(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(text).lstrip("\n"), encoding="utf-8")
    return path


PLUGIN_README = """
# demo

Демонстрационный плагин: приветствует пользователя.
"""


class RepoCase(unittest.TestCase):
    """Базовый класс: корректный репозиторий-образец и фальшивый claude."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        self.root = base / "repo"
        self.bin = base / "bin"
        self.home = base / "home"
        self.tmpdir = base / "tmp"
        for d in (self.root, self.bin, self.home, self.tmpdir):
            d.mkdir()
        self.claude = self.bin / "claude"
        self.claude.write_text(FAKE_CLAUDE.format(python=sys.executable))
        self.claude.chmod(0o755)
        self.build_repo()

    def tearDown(self):
        self._tmp.cleanup()

    # --- образец ---
    def build_repo(self):
        r = self.root
        desc = "Demo plugin that greets the user."
        write(r / ".claude-plugin/marketplace.json", json.dumps({
            "name": "fixture", "owner": {"name": "tester"},
            "plugins": [{"name": "demo", "source": "./plugins/demo", "description": desc}],
        }, indent=2))
        p = r / "plugins/demo"
        write(p / ".claude-plugin/plugin.json", json.dumps(
            {"name": "demo", "version": "0.1.0", "description": desc,
             "author": {"name": "tester"}}, indent=2))
        write(p / "README.md", PLUGIN_README)
        write(p / "skills/greet/SKILL.md", """
            ---
            name: greet
            description: Greets the user by name through the greeter agent. Use when the user asks for a greeting.
            metadata:
              requires: agent:greeter
            ---

            # Greet

            Delegate to `demo:greeter`.
            """)
        write(p / "skills/greet/README.md", "# greet\n\nПриветствует пользователя.\n")
        write(p / "agents/greeter.md", """
            ---
            name: greeter
            description: Writes a short friendly greeting. Use when a greeting text is needed.
            tools: Read
            ---

            Write a greeting.
            """)
        write(r / "docs/plugins/demo/agents/greeter/README.md", "# greeter\n\nПишет приветствие.\n")
        write(p / "hooks/hooks.json", json.dumps({"hooks": {"Stop": [{"hooks": [{
            "type": "command",
            "command": 'python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/hello.py"'}]}]}}, indent=2))
        write(p / "scripts/hello.py", """
            import json
            print(json.dumps({}))
            """)
        write(p / "tests/test_hello.py", """
            import unittest
            from pathlib import Path

            class HelloTest(unittest.TestCase):
                def test_script_exists(self):
                    self.assertTrue((Path(__file__).parent.parent / "scripts" / "hello.py").is_file())

            if __name__ == "__main__":
                unittest.main()
            """)

    # --- запуск ---
    def env(self):
        return {"PATH": os.environ.get("PATH", ""), "HOME": str(self.home),
                "TMPDIR": str(self.tmpdir), "LANG": "C.UTF-8"}

    def run_check(self, *extra, root=None, claude=None):
        args = [sys.executable, "-I", str(SCRIPT), "--json",
                "--root", str(root or self.root),
                "--claude", str(claude or self.claude), *extra]
        r = subprocess.run(args, capture_output=True, text=True, env=self.env(), timeout=300)
        findings = json.loads(r.stdout) if r.stdout.strip().startswith("[") else None
        return r, findings

    def findings(self):
        r, found = self.run_check()
        self.assertIsNotNone(found, f"stdout={r.stdout!r} stderr={r.stderr!r}")
        return found

    def rules(self, level=None):
        return {f["rule"] for f in self.findings() if level in (None, f["level"])}

    def assertRule(self, rule, level="ERROR", path_part=None):
        found = self.findings()
        hits = [f for f in found if f["rule"] == rule and f["level"] == level
                and (path_part is None or path_part in f["path"])]
        self.assertTrue(hits, f"нет {level} {rule} ({path_part}); есть: "
                        + json.dumps(found, ensure_ascii=False, indent=1))
        return hits

    def assertNoRule(self, rule):
        found = self.findings()
        hits = [f for f in found if f["rule"] == rule]
        self.assertFalse(hits, json.dumps(hits, ensure_ascii=False, indent=1))

    def fake(self, **cfg):
        (self.bin / "fake_config.json").write_text(json.dumps(cfg))

    def calls(self):
        f = self.bin / "calls.jsonl"
        return [json.loads(l) for l in f.read_text().splitlines()] if f.exists() else []

    # --- правка образца ---
    @property
    def plugin(self):
        return self.root / "plugins/demo"

    def manifest(self, **changes):
        m = self.plugin / ".claude-plugin/plugin.json"
        data = json.loads(m.read_text())
        for k, v in changes.items():
            if v is None:
                data.pop(k, None)
            else:
                data[k] = v
        m.write_text(json.dumps(data))

    def marketplace(self, mutate):
        m = self.root / ".claude-plugin/marketplace.json"
        data = json.loads(m.read_text())
        mutate(data)
        m.write_text(json.dumps(data))

# ---------------------------------------------------------------- парсер

class FrontmatterParserTest(unittest.TestCase):
    def parse(self, text):
        return check.parse_frontmatter(textwrap.dedent(text).lstrip("\n"))

    def test_scalars_and_quotes(self):
        fm, body, problems = self.parse("""
            ---
            name: demo
            description: "Quoted: with colon"
            other: 'it''s'
            ---
            Body
            """)
        self.assertEqual(problems, [])
        self.assertEqual(fm["name"], "demo")
        self.assertEqual(fm["description"], "Quoted: with colon")
        self.assertEqual(fm["other"], "it's")
        self.assertEqual(body.strip(), "Body")

    def test_yaml_types_are_not_strings(self):
        fm, _, _ = self.parse("""
            ---
            metadata:
              a: 1
              b: true
              c: null
              d: "1"
              e: 1.5
              f: plain text
            ---
            """)
        md = fm["metadata"]
        self.assertEqual(md["a"], 1)
        self.assertIs(md["b"], True)
        self.assertIsNone(md["c"])
        self.assertEqual(md["d"], "1")
        self.assertEqual(md["e"], 1.5)
        self.assertEqual(md["f"], "plain text")

    def test_nested_map_and_lists(self):
        fm, _, problems = self.parse("""
            ---
            metadata:
              nested:
                x: y
              flow: [a, b]
            tools:
              - Read
              - Glob
            ---
            """)
        self.assertEqual(problems, [])
        self.assertIsInstance(fm["metadata"]["nested"], dict)
        self.assertEqual(fm["metadata"]["flow"], ["a", "b"])
        self.assertEqual(fm["tools"], ["Read", "Glob"])

    def test_block_scalars(self):
        fm, _, _ = self.parse("""
            ---
            description: >
              Folded
              text.
            notes: |
              line1
              line2
            ---
            """)
        self.assertEqual(fm["description"], "Folded text.")
        self.assertEqual(fm["notes"], "line1\nline2")

    def test_comments_and_inline_comment(self):
        fm, _, problems = self.parse("""
            ---
            # comment
            name: demo # trailing
            ---
            """)
        self.assertEqual(problems, [])
        self.assertEqual(fm["name"], "demo")

    def test_inline_comment_needs_preceding_whitespace(self):
        fm, _, problems = self.parse("""
            ---
            a: demo \t  # trailing
            b: x#y
            c: 1   # number
            d:\t\tvalue
            ---
            """)
        self.assertEqual(problems, [])
        self.assertEqual(fm["a"], "demo")
        self.assertEqual(fm["b"], "x#y")
        self.assertEqual(fm["c"], 1)
        self.assertEqual(fm["d"], "value")

    def test_long_whitespace_is_parsed_in_linear_time(self):
        # Регулярки без катастрофического бэктрекинга: квадратичная версия
        # тратит на такие строки секунды.
        n = 50_000
        cases = [
            lambda: check.parse_frontmatter("---\nname: a" + " " * n + "b\n---\n"),
            lambda: check._KEY_RE.match("a:" + " " * n + "x\ny"),
        ]
        for case in cases:
            start = time.perf_counter()
            case()
            self.assertLess(time.perf_counter() - start, 0.5)

    def test_missing_frontmatter(self):
        fm, body, problems = check.parse_frontmatter("# Title\n")
        self.assertIsNone(fm)
        self.assertTrue(problems)
        self.assertEqual(body, "# Title\n")

    def test_unterminated_frontmatter(self):
        fm, _, problems = check.parse_frontmatter("---\nname: x\n")
        self.assertIsNone(fm)
        self.assertTrue(problems)

    def test_garbage_line_is_reported(self):
        _, _, problems = check.parse_frontmatter("---\nname: x\njust words\n---\n")
        self.assertTrue(problems)

    def test_empty_input(self):
        fm, _, problems = check.parse_frontmatter("")
        self.assertIsNone(fm)
        self.assertTrue(problems)


class SemverTest(unittest.TestCase):
    def test_semver(self):
        for v in ("0.1.0", "1.0.0", "10.20.30", "1.0.0-rc.1", "1.0.0+build.5"):
            self.assertTrue(check.valid_semver(v), v)
        for v in ("", "1", "1.0", "v1.0.0", "01.0.0", "1.0.0.0", 1):
            self.assertFalse(check.valid_semver(v), v)

    def test_precedence_order(self):
        # Порядок из спецификации SemVer 2.0.0, п. 11.
        order = ["1.0.0-alpha", "1.0.0-alpha.1", "1.0.0-alpha.beta", "1.0.0-beta",
                 "1.0.0-beta.2", "1.0.0-beta.11", "1.0.0-rc.1", "1.0.0", "1.0.1",
                 "1.1.0", "2.0.0", "10.0.0"]
        for lower, higher in zip(order, order[1:]):
            self.assertLess(check.compare_semver(lower, higher), 0, (lower, higher))
            self.assertGreater(check.compare_semver(higher, lower), 0, (higher, lower))

    def test_build_metadata_ignored(self):
        self.assertEqual(check.compare_semver("1.0.0+a", "1.0.0+b"), 0)
        self.assertEqual(check.compare_semver("1.0.0", "1.0.0+build.5"), 0)


# ---------------------------------------------------------------- весь прогон

class CleanRepoTest(RepoCase):
    def test_clean_repo_has_no_errors(self):
        r, found = self.run_check()
        errors = [f for f in found if f["level"] == "ERROR"]
        self.assertEqual(errors, [], json.dumps(found, ensure_ascii=False, indent=1))
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_text_output(self):
        self.manifest(version=None)
        r = subprocess.run([sys.executable, "-I", str(SCRIPT), "--root", str(self.root),
                            "--claude", str(self.claude)],
                           capture_output=True, text=True, env=self.env())
        self.assertEqual(r.returncode, 1)
        self.assertIn("ERROR", r.stdout)
        self.assertIn("version.semver", r.stdout)
        self.assertIn("plugins/demo", r.stdout)

    def test_repository_without_components(self):
        empty = self.root.parent / "empty"
        write(empty / ".claude-plugin/marketplace.json",
              json.dumps({"name": "fixture", "owner": {"name": "t"}, "plugins": []}))
        r, found = self.run_check(root=empty)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual([f for f in found if f["level"] == "ERROR"], [])


# ---------------------------------------------------------------- структура

class StructureTest(RepoCase):
    def test_plugin_name_differs_from_folder(self):
        self.manifest(name="other")
        self.assertRule("name.mismatch", path_part="plugins/demo")

    def test_skill_name_differs_from_folder(self):
        text = (self.plugin / "skills/greet/SKILL.md").read_text()
        (self.plugin / "skills/greet/SKILL.md").write_text(text.replace("name: greet", "name: hello"))
        self.assertRule("name.mismatch", path_part="skills/greet")

    def test_agent_name_differs_from_file(self):
        text = (self.plugin / "agents/greeter.md").read_text()
        (self.plugin / "agents/greeter.md").write_text(text.replace("name: greeter", "name: other"))
        self.assertRule("name.mismatch", path_part="agents/greeter.md")

    def test_plugin_not_registered(self):
        self.marketplace(lambda d: d.update(plugins=[]))
        self.assertRule("marketplace.missing", path_part="plugins/demo")

    def test_marketplace_source_wrong(self):
        self.marketplace(lambda d: d["plugins"][0].update(source="./plugins/other"))
        self.assertRule("marketplace.missing", path_part="plugins/demo")

    def test_invalid_plugin_json_does_not_crash(self):
        (self.plugin / ".claude-plugin/plugin.json").write_text("{broken")
        r, found = self.run_check()
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertTrue(any(f["rule"] == "manifest.invalid" for f in found))

    def test_missing_marketplace(self):
        (self.root / ".claude-plugin/marketplace.json").unlink()
        self.assertRule("marketplace.missing", path_part=".claude-plugin/marketplace.json")


# ---------------------------------------------------------------- метаданные

class MetadataTest(RepoCase):
    def skill(self, path="plugins/demo/skills/greet/SKILL.md"):
        return self.root / path

    def edit(self, path, old, new):
        f = self.root / path
        text = f.read_text()
        self.assertIn(old, text)
        f.write_text(text.replace(old, new))

    def test_description_missing(self):
        self.edit("plugins/demo/skills/greet/SKILL.md", "description: Greets the user by name through the greeter agent. Use when the user asks for a greeting.\n", "")
        self.assertRule("description.missing", path_part="skills/greet")

    def test_version_missing(self):
        self.manifest(version=None)
        self.assertRule("version.semver", path_part="plugins/demo")

    def test_version_invalid(self):
        self.manifest(version="1.0")
        self.assertRule("version.semver", path_part="plugins/demo")

    def test_author_missing(self):
        self.manifest(author=None)
        self.assertRule("author.missing", path_part="plugins/demo")

    def test_author_not_object(self):
        self.manifest(author="tester")
        self.assertRule("author.missing", path_part="plugins/demo")

    def test_author_name_empty(self):
        self.manifest(author={"name": " "})
        self.assertRule("author.missing", path_part="plugins/demo")

    def test_author_without_name(self):
        self.manifest(author={"email": "t@example.com"})
        self.assertRule("author.missing", path_part="plugins/demo")

    def test_author_present(self):
        self.assertNoRule("author.missing")

    def test_invalid_frontmatter(self):
        self.skill().write_text("# no frontmatter\n")
        self.assertRule("frontmatter.invalid", path_part="skills/greet")

    def test_non_utf8_file_does_not_crash(self):
        self.skill().write_bytes(b"---\nname: \xff\xfe\n---\n")
        r, found = self.run_check()
        self.assertIsNotNone(found, r.stderr)
        self.assertTrue(any(f["rule"] == "frontmatter.invalid" for f in found))


# ---------------------------------------------------------------- документация

class DocsTest(RepoCase):
    def test_sample_is_clean(self):
        self.assertNoRule("readme.missing")

    def test_readme_missing(self):
        (self.plugin / "README.md").unlink()
        self.assertRule("readme.missing", path_part="plugins/demo")

    def test_skill_readme_missing(self):
        (self.plugin / "skills/greet/README.md").unlink()
        hits = self.assertRule("readme.missing")
        paths = {f["path"] for f in hits}
        self.assertEqual(paths, {"plugins/demo/skills/greet"}, hits)

    def test_agent_readme_missing(self):
        (self.root / "docs/plugins/demo/agents/greeter/README.md").unlink()
        hits = self.assertRule("readme.missing")
        self.assertEqual({f["path"] for f in hits}, {"plugins/demo/agents/greeter.md"}, hits)
        self.assertIn("docs/plugins/demo/agents/greeter/README.md", hits[0]["message"])

    def test_only_contributing_rules_are_checked(self):
        # check.py проверяет только требования разделов 1–3 CONTRIBUTING.md.
        self.manifest(version="1.0.0", description="Demo plugin.")
        self.marketplace(lambda d: d["plugins"][0].update(description="Other text."))
        write(self.plugin / "README.md", "# demo\n\nСтатус: beta\n")
        write(self.plugin / ".claude-plugin/notes.txt", "x")
        write(self.plugin / ".env", "SECRET=1")
        write(self.plugin / "skills/greet/SKILL.md", f"""
            ---
            name: greet
            description: Writes a short friendly greeting. Use when a greeting text is needed. <b>{"d" * 1100}</b>
            metadata:
              requires: agent:missing, tool:x
              status: x
              n: 1
            ---

            Delegate to `demo:greeter` or `other:helper`.
            {"line" + chr(10) * 600}
            """)
        write(self.plugin / "hooks/hooks.json", json.dumps({"hooks": {"Stop": [{"hooks": [
            {"type": "command", "command": "echo hi"},
            {"type": "command", "command": 'python3 "${CLAUDE_PLUGIN_ROOT}/scripts/hello.py"'}]}]}}))
        write(self.plugin / "scripts/hello.py", 'import os\nprint({"additionalContext": os.environ["HOME"]})\ndef (:\n')
        write(self.plugin / "scripts/extra.sh", "echo hi\n")
        write(self.plugin / "tests/test_fail.py",
              "import unittest\nclass T(unittest.TestCase):\n    def test_x(self):\n        self.fail('boom')\n")
        docs = [f.relative_to(self.root).as_posix() for f in (self.root / "docs").rglob("*") if f.is_file()]
        self.assertEqual(docs, ["docs/plugins/demo/agents/greeter/README.md"])
        found = self.findings()
        self.assertEqual(found, [], json.dumps(found, ensure_ascii=False, indent=1))

    def test_skill_outside_plugin_not_checked(self):
        # Skill существует только в составе Plugin: skills/ в корне репозитория не проверяется.
        write(self.root / "skills/loose/SKILL.md", "---\nname: wrong\n---\n\nX.\n")
        found = self.findings()
        self.assertFalse([f for f in found if f["path"].startswith("skills/")],
                         json.dumps(found, ensure_ascii=False, indent=1))

    def test_internal_skill_not_checked(self):
        # .claude/skills — внутренние инструменты репозитория, не продукт: check.py их не проверяет.
        tool = self.root / ".claude/skills/helper"
        write(tool / "SKILL.md", "---\nname: wrong\n---\n\nHelp.\n")
        found = self.findings()
        self.assertFalse([f for f in found if ".claude/skills" in f["path"]],
                         json.dumps(found, ensure_ascii=False, indent=1))


# ---------------------------------------------------------------- повышение версии

@unittest.skipUnless(shutil.which("git"), "git не установлен")
class VersionBumpTest(RepoCase):
    """CONTRIBUTING.md §2: изменение файлов Plugin в индексе требует повышения version."""

    def setUp(self):
        super().setUp()
        self.git("init", "-q")
        self.commit_all()

    def git(self, *args, check=True):
        env = self.env()
        env.update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com",
                   GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.com",
                   GIT_CONFIG_NOSYSTEM="1")
        return subprocess.run(["git", "-C", str(self.root), *args], capture_output=True,
                              text=True, env=env, check=check)

    def commit_all(self):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "base")

    def stage(self, *paths):
        self.git("add", "-A", "--", *paths)

    def edit_readme(self, path="plugins/demo/README.md"):
        f = self.root / path
        f.write_text(f.read_text() + "\nНовая строка.\n")
        return path

    def bumps(self):
        return [f for f in self.findings() if f["rule"] == "version.bump"]

    def add_plugin(self, name, version="0.1.0"):
        p = self.root / "plugins" / name
        write(p / ".claude-plugin/plugin.json",
              json.dumps({"name": name, "version": version, "description": "Other plugin."}))
        write(p / "README.md", f"# {name}\n")
        self.marketplace(lambda d: d["plugins"].append(
            {"name": name, "source": f"./plugins/{name}", "description": "Other plugin."}))
        return p

    # --- без изменений плагинов ---
    def test_nothing_staged(self):
        self.assertEqual(self.bumps(), [])

    def test_change_outside_plugins(self):
        write(self.root / "docs/notes.md", "x\n")
        self.stage("docs")
        self.assertEqual(self.bumps(), [])

    def test_unstaged_change_ignored(self):
        self.edit_readme()
        self.assertEqual(self.bumps(), [])

    def test_not_a_git_repository(self):
        shutil.rmtree(self.root / ".git")
        self.edit_readme()
        self.assertEqual(self.bumps(), [])

    # --- изменение без повышения ---
    def test_plugin_readme_change_requires_bump(self):
        self.stage(self.edit_readme())
        hits = self.bumps()
        self.assertEqual([f["path"] for f in hits], ["plugins/demo"], hits)
        self.assertEqual(hits[0]["level"], "ERROR")

    def test_skill_readme_change_requires_bump(self):
        self.stage(self.edit_readme("plugins/demo/skills/greet/README.md"))
        self.assertEqual([f["path"] for f in self.bumps()], ["plugins/demo"])

    def test_new_file_in_plugin_requires_bump(self):
        write(self.plugin / "commands/hi.md", "---\nname: hi\ndescription: Say hi.\n---\n\nHi.\n")
        self.stage("plugins/demo")
        self.assertEqual([f["path"] for f in self.bumps()], ["plugins/demo"])

    def test_deleted_file_in_plugin_requires_bump(self):
        self.git("rm", "-q", "plugins/demo/scripts/hello.py")
        self.assertEqual([f["path"] for f in self.bumps()], ["plugins/demo"])

    def test_bump_only_in_working_tree_is_not_counted(self):
        self.stage(self.edit_readme())
        self.manifest(version="0.1.1")
        self.assertEqual([f["path"] for f in self.bumps()], ["plugins/demo"])

    def test_lower_version_message_names_plugin_and_versions(self):
        self.manifest(version="0.0.9")
        self.stage(self.edit_readme(), "plugins/demo/.claude-plugin/plugin.json")
        hits = self.bumps()
        self.assertEqual(len(hits), 1, hits)
        msg = hits[0]["message"]
        for part in ("demo", "0.1.0", "0.0.9"):
            self.assertIn(part, msg)

    def test_prerelease_of_same_version_is_lower(self):
        self.manifest(version="0.1.0-rc.1")
        self.stage("plugins/demo")
        self.assertEqual(len(self.bumps()), 1)

    def test_build_metadata_is_not_a_bump(self):
        self.manifest(version="0.1.0+build.2")
        self.stage("plugins/demo")
        self.assertEqual(len(self.bumps()), 1)

    def test_invalid_json_in_index(self):
        (self.plugin / ".claude-plugin/plugin.json").write_text("{broken")
        self.stage("plugins/demo")
        hits = self.bumps()
        self.assertEqual([f["path"] for f in hits], ["plugins/demo"], hits)

    # --- корректное повышение ---
    def test_staged_bump_passes(self):
        self.manifest(version="0.1.1")
        self.stage(self.edit_readme(), "plugins/demo/.claude-plugin/plugin.json")
        self.assertEqual(self.bumps(), [])

    def test_release_after_prerelease_passes(self):
        self.manifest(version="0.2.0-rc.1")
        self.commit_all()
        self.manifest(version="0.2.0")
        self.stage("plugins/demo")
        self.assertEqual(self.bumps(), [])

    # --- несколько плагинов ---
    def test_each_plugin_checked_separately(self):
        self.add_plugin("other")
        self.commit_all()
        self.manifest(version="0.2.0")
        self.edit_readme()
        self.edit_readme("plugins/other/README.md")
        self.stage("plugins")
        hits = self.bumps()
        self.assertEqual([f["path"] for f in hits], ["plugins/other"], hits)
        self.assertIn("other", hits[0]["message"])

    # --- новый и удалённый плагин ---
    def test_new_plugin_with_valid_version_passes(self):
        self.add_plugin("fresh", "0.1.0")
        self.stage("plugins/fresh", ".claude-plugin")
        self.assertEqual(self.bumps(), [])

    def test_new_plugin_with_invalid_version_fails(self):
        self.add_plugin("fresh", "1.0")
        self.stage("plugins/fresh", ".claude-plugin")
        hits = self.bumps()
        self.assertEqual([f["path"] for f in hits], ["plugins/fresh"], hits)
        self.assertIn("1.0", hits[0]["message"])

    def test_repository_without_commits(self):
        shutil.rmtree(self.root / ".git")
        self.git("init", "-q")
        self.stage(".")
        self.assertEqual(self.bumps(), [])

    def test_deleted_plugin_needs_no_bump(self):
        self.git("rm", "-rq", "plugins/demo")
        self.marketplace(lambda d: d.update(plugins=[]))
        self.stage(".claude-plugin")
        self.assertEqual(self.bumps(), [])

    def test_manifest_removed_from_remaining_plugin_fails(self):
        self.git("rm", "-q", "plugins/demo/.claude-plugin/plugin.json")
        self.assertEqual([f["path"] for f in self.bumps()], ["plugins/demo"])

    # --- без побочных эффектов ---
    def test_check_does_not_touch_index(self):
        self.stage(self.edit_readme())
        index = (self.root / ".git/index").read_bytes()
        self.run_check()
        self.assertEqual((self.root / ".git/index").read_bytes(), index)


# ---------------------------------------------------------------- пути hooks

class HookPathTest(RepoCase):
    def hooks(self, command, kind="command"):
        write(self.plugin / "hooks/hooks.json", json.dumps({"hooks": {"Stop": [{"hooks": [
            {"type": kind, "command": command}]}]}}))

    def test_hook_absolute_path(self):
        self.hooks('python3 -I /Users/someone/hello.py')
        self.assertRule("hooks.path", path_part="hooks/hooks.json")

    def test_hook_parent_path(self):
        self.hooks('python3 -I "${CLAUDE_PLUGIN_ROOT}/../x/hello.py"')
        self.assertRule("hooks.path", path_part="hooks/hooks.json")

    def test_hook_missing_script(self):
        self.hooks('python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/nope.py"')
        self.assertRule("hooks.path", path_part="hooks/hooks.json")

    def test_hooks_invalid_json(self):
        (self.plugin / "hooks/hooks.json").write_text("{")
        self.assertRule("hooks.invalid", path_part="hooks/hooks.json")


# ---------------------------------------------------------------- валидатор

class ValidatorTest(RepoCase):
    def test_all_targets_are_validated_with_json(self):
        self.run_check()
        calls = self.calls()
        targets = [c["target"] for c in calls]
        self.assertTrue(any(t.endswith("plugins/demo") for t in targets), targets)
        self.assertTrue(any(t == str(self.root.resolve()) for t in targets), targets)
        self.assertEqual(len(calls), 2, targets)  # плагин, маркетплейс
        for c in calls:
            self.assertIn("--json", c["args"])

    def test_validator_runs_without_profile(self):
        self.run_check()
        plugin_calls = [c for c in self.calls() if c["target"].endswith("plugins/demo")]
        self.assertTrue(plugin_calls)
        self.assertNotIn("--profile", plugin_calls[-1]["args"])

    def test_validator_runs_without_user_home_and_credentials(self):
        env = self.env()
        env["ANTHROPIC_API_KEY"] = "secret"
        env["CLAUDE_CODE_OAUTH_TOKEN"] = "secret"
        subprocess.run([sys.executable, "-I", str(SCRIPT), "--json", "--root", str(self.root),
                        "--claude", str(self.claude)], capture_output=True, env=env, timeout=300)
        for c in self.calls():
            self.assertNotEqual(c["home"], str(self.home))
            self.assertFalse(Path(c["home"]).exists(), "временный HOME не удалён")
            self.assertNotIn("ANTHROPIC_API_KEY", c["env"])
            self.assertNotIn("CLAUDE_CODE_OAUTH_TOKEN", c["env"])

    def test_validator_errors_and_warnings(self):
        self.fake(reports={"plugins/demo": {
            "success": False,
            "manifest": {"errors": [{"path": "name", "message": "bad name"}],
                         "warnings": [{"path": "author", "message": "no author"}]},
            "contents": [{"file": "{target}/agents/greeter.md",
                          "errors": [], "warnings": [{"path": "description", "message": "short"}]}],
            "directory": None}})
        found = self.findings()
        err = [f for f in found if f["rule"] == "validator.error"]
        warn = [f for f in found if f["rule"] == "validator.warning"]
        self.assertTrue(any("bad name" in f["message"] and f["level"] == "ERROR" for f in err), found)
        self.assertTrue(any("no author" in f["message"] and f["level"] == "WARN" for f in warn))
        self.assertTrue(any(f["path"] == "plugins/demo/agents/greeter.md" for f in warn), warn)

    def test_directory_findings_ignored(self):
        report = {"success": True, "manifest": {"errors": [], "warnings": []}, "contents": [],
                  "directory": {"findings": [
                      {"code": "LICENSE_MISSING", "severity": "error", "blocking": True,
                       "file": "LICENSE", "message": "License missing"},
                      {"code": "ICON_MISSING", "severity": "warning", "blocking": False,
                       "message": "No icon"}],
                      "failure": "would refuse"}}
        self.fake(reports={"plugins/demo": report})
        found = self.findings()
        self.assertFalse([f for f in found if f["rule"].startswith("validator.")],
                         json.dumps(found, ensure_ascii=False, indent=1))

    def test_unsuccessful_report_without_details(self):
        self.fake(reports={"plugins/demo": {"success": False, "manifest": None,
                                            "contents": [], "directory": None}})
        self.assertRule("validator.failed", path_part="plugins/demo")

    def test_marketplace_plugin_entries_not_duplicated(self):
        self.fake(reports={"repo": {"success": True, "manifest": {"errors": [], "warnings": [
            {"path": "plugins[0] plugin.json → author", "message": "No author"},
            {"path": "owner", "message": "owner email"}]}, "contents": [], "directory": None}})
        warn = [f for f in self.findings() if f["rule"] == "validator.warning"
                and f["path"] == ".claude-plugin/marketplace.json"]
        self.assertEqual([w["message"] for w in warn], ["owner: owner email"])

    def test_bad_json(self):
        self.fake(mode="badjson")
        self.assertRule("validator.failed")

    def test_validator_crash(self):
        self.fake(mode="crash")
        hits = self.assertRule("validator.failed")
        self.assertIn("boom", hits[0]["message"])

    def test_claude_missing(self):
        r, _ = self.run_check(claude=self.bin / "nope")
        self.assertEqual(r.returncode, 2)
        self.assertIn("claude", r.stderr)


class CliTest(RepoCase):
    def test_root_missing(self):
        r, _ = self.run_check(root=self.root / "nope")
        self.assertEqual(r.returncode, 2)

    def test_exit_code_one_on_errors(self):
        self.manifest(version=None)
        r, _ = self.run_check()
        self.assertEqual(r.returncode, 1)

    def test_warnings_do_not_fail(self):
        self.fake(reports={"plugins/demo": {"success": True, "manifest": {"errors": [],
                  "warnings": [{"path": "author", "message": "no author"}]},
                  "contents": [], "directory": None}})
        r, found = self.run_check()
        self.assertTrue(any(f["level"] == "WARN" for f in found))
        self.assertEqual(r.returncode, 0, json.dumps(found, ensure_ascii=False))

    def test_claude_from_environment(self):
        env = self.env()
        env["CHECK_CLAUDE"] = str(self.claude)
        r = subprocess.run([sys.executable, "-I", str(SCRIPT), "--json", "--root", str(self.root)],
                           capture_output=True, text=True, env=env, timeout=300)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(self.calls())

    def test_findings_are_sorted_and_relative(self):
        found = self.findings()
        for f in found:
            self.assertFalse(Path(f["path"]).is_absolute(), f)
        keys = [(f["path"], f["rule"], f["message"]) for f in found]
        self.assertEqual(keys, sorted(keys))


# ---------------------------------------------------------------- побочные эффекты

class SideEffectsTest(RepoCase):
    def snapshot(self, root):
        out = {}
        for p in sorted(Path(root).rglob("*")):
            rel = str(p.relative_to(root))
            out[rel] = hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else "dir"
        return out

    def test_check_changes_nothing(self):
        self.manifest(version=None)  # есть нарушения — всё равно ничего не меняем
        before = self.snapshot(self.root)
        self.run_check()
        self.assertEqual(self.snapshot(self.root), before)
        self.assertEqual(list(self.home.iterdir()), [], "HOME пользователя изменён")
        self.assertEqual(list(self.tmpdir.iterdir()), [], "временные файлы не удалены")


# ---------------------------------------------------------------- настоящий claude

@unittest.skipUnless(shutil.which("claude"), "claude не установлен")
class RealValidatorTest(RepoCase):
    def test_sample_repo_passes_real_validator(self):
        r, found = self.run_check(claude=shutil.which("claude"))
        self.assertIsNotNone(found, r.stderr)
        errors = [f for f in found if f["level"] == "ERROR"]
        self.assertEqual(errors, [], json.dumps(found, ensure_ascii=False, indent=1))

    def test_real_validator_finds_broken_manifest(self):
        self.manifest(name="Bad Name!")
        r, found = self.run_check(claude=shutil.which("claude"))
        self.assertTrue(any(f["rule"].startswith("validator.") and f["level"] == "ERROR"
                            for f in found), json.dumps(found, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    unittest.main()

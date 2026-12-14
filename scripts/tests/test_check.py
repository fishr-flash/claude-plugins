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

Статус: experimental

Демонстрационный плагин: приветствует пользователя.
"""

DEPS = "Python 3.10+, только стандартная библиотека.\n"

# Техническая документация Plugin: docs/plugins/demo/<документ>.
PLUGIN_DOCS = {
    "dependencies.md": "# demo: зависимости\n\n" + DEPS,
    "testing.md": "# demo: тесты\n\npython3 -m unittest discover -s tests\n",
    "behavior-checks.md": "# demo: проверка поведения\n\n"
                          "Запрос «поздоровайся» — Skill greet делегирует Subagent greeter.\n",
}

RELEASE_README = """
# demo

Статус: release

Демонстрационный плагин: приветствует пользователя.

## Поведение и данные

Хук печатает приветствие, ничего не записывает.
"""

RELEASE_DOCS = dict(PLUGIN_DOCS, **{
    "architecture.md": "# demo: архитектура\n\ngreet, greeter, hello.py.\n"})

SKILL_DOCS = {"behavior-checks.md": "# tidy: проверка поведения\n\nЗапрос «выровняй таблицу».\n"}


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
        desc = "Experimental: Demo plugin that greets the user."
        write(r / ".claude-plugin/marketplace.json", json.dumps({
            "name": "fixture", "owner": {"name": "tester"},
            "plugins": [{"name": "demo", "source": "./plugins/demo", "description": desc}],
        }, indent=2))
        p = r / "plugins/demo"
        write(p / ".claude-plugin/plugin.json", json.dumps(
            {"name": "demo", "version": "0.1.0", "description": desc}, indent=2))
        write(p / "README.md", PLUGIN_README)
        self.write_docs(PLUGIN_DOCS)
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
        write(r / "skills/tidy/SKILL.md", """
            ---
            name: tidy
            description: Tidies Markdown tables and lists. Use when the user asks to clean up Markdown formatting.
            metadata:
              status: experimental
              targets: claude-code, claude-ai
            ---

            # Tidy

            Align tables.
            """)
        write(r / "skills/tidy/README.md", "# tidy\n\nПриводит в порядок Markdown.\n")
        for name, text in SKILL_DOCS.items():
            write(r / "docs/skills/tidy" / name, text)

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

    @property
    def docs(self):
        return self.root / "docs/plugins/demo"

    @property
    def deps_doc(self):
        return self.docs / "dependencies.md"

    def write_docs(self, docs):
        shutil.rmtree(self.docs, ignore_errors=True)
        for name, text in docs.items():
            write(self.docs / name, text)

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

    def make_release(self, author=True, network=True):
        desc = "Demo plugin that greets the user."
        changes = {"version": "1.0.0", "description": desc}
        if author:
            changes["author"] = {"name": "tester"}
        if network:
            changes["network"] = {"hosts": []}
        self.manifest(**changes)
        self.marketplace(lambda d: d["plugins"][0].update(description=desc))
        write(self.plugin / "README.md", RELEASE_README)
        self.write_docs(RELEASE_DOCS)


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


class NameRuleTest(unittest.TestCase):
    def test_valid(self):
        for name in ("a", "demo", "repo-worker", "a1-b2", "x" * 64):
            self.assertTrue(check.valid_name(name), name)

    def test_invalid(self):
        for name in ("", "Demo", "-a", "a-", "a--b", "a_b", "a b", "x" * 65, "й"):
            self.assertFalse(check.valid_name(name), name)


class SemverTest(unittest.TestCase):
    def test_semver(self):
        for v in ("0.1.0", "1.0.0", "10.20.30", "1.0.0-rc.1", "1.0.0+build.5"):
            self.assertTrue(check.valid_semver(v), v)
        for v in ("", "1", "1.0", "v1.0.0", "01.0.0", "1.0.0.0", 1):
            self.assertFalse(check.valid_semver(v), v)


# ---------------------------------------------------------------- весь прогон

class CleanRepoTest(RepoCase):
    def test_clean_repo_has_no_errors(self):
        r, found = self.run_check()
        errors = [f for f in found if f["level"] == "ERROR"]
        self.assertEqual(errors, [], json.dumps(found, ensure_ascii=False, indent=1))
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_text_output(self):
        write(self.plugin / ".env", "SECRET=1")
        r = subprocess.run([sys.executable, "-I", str(SCRIPT), "--root", str(self.root),
                            "--claude", str(self.claude)],
                           capture_output=True, text=True, env=self.env())
        self.assertEqual(r.returncode, 1)
        self.assertIn("ERROR", r.stdout)
        self.assertIn("forbidden.file", r.stdout)
        self.assertIn("plugins/demo/.env", r.stdout)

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

    def test_bad_name_format(self):
        bad = self.root / "skills/Bad--Name"
        shutil.copytree(self.root / "skills/tidy", bad)
        text = (bad / "SKILL.md").read_text()
        (bad / "SKILL.md").write_text(text.replace("name: tidy", "name: Bad--Name")
                                      .replace("Tidies", "Formats"))
        self.assertRule("name.format", path_part="skills/Bad--Name")

    def test_name_length_boundary(self):
        for length, expect in ((64, False), (65, True)):
            name = "a" * length
            d = self.root / "skills" / name
            shutil.copytree(self.root / "skills/tidy", d)
            text = (d / "SKILL.md").read_text().replace("name: tidy", f"name: {name}")
            (d / "SKILL.md").write_text(text.replace("Tidies", f"Variant {length} tidies"))
            hits = [f for f in self.findings() if f["rule"] == "name.format" and name in f["path"]]
            self.assertEqual(bool(hits), expect, length)
            shutil.rmtree(d)

    def test_extra_file_in_manifest_dir(self):
        write(self.plugin / ".claude-plugin/notes.txt", "x")
        self.assertRule("plugin.manifest-dir", path_part=".claude-plugin/notes.txt")

    def test_icon_allowed_in_manifest_dir(self):
        (self.plugin / ".claude-plugin/icon.png").write_bytes(b"\x89PNG")
        self.assertNoRule("plugin.manifest-dir")

    def test_plugin_not_registered(self):
        self.marketplace(lambda d: d.update(plugins=[]))
        self.assertRule("marketplace.missing", path_part="plugins/demo")

    def test_marketplace_source_wrong(self):
        self.marketplace(lambda d: d["plugins"][0].update(source="./plugins/other"))
        self.assertRule("marketplace.missing", path_part="plugins/demo")

    def test_marketplace_description_differs(self):
        self.marketplace(lambda d: d["plugins"][0].update(description="Experimental: other"))
        self.assertRule("marketplace.description", path_part="plugins/demo")

    def test_experimental_prefix_required(self):
        desc = "Demo plugin that greets the user."
        self.manifest(description=desc)
        self.marketplace(lambda d: d["plugins"][0].update(description=desc))
        self.assertRule("marketplace.experimental-prefix", path_part="plugins/demo")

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
    def skill(self, path="skills/tidy/SKILL.md"):
        return self.root / path

    def edit(self, path, old, new):
        f = self.root / path
        text = f.read_text()
        self.assertIn(old, text)
        f.write_text(text.replace(old, new))

    def test_description_missing(self):
        self.edit("skills/tidy/SKILL.md",
                  "description: Tidies Markdown tables and lists. Use when the user asks to clean up Markdown formatting.\n", "")
        self.assertRule("description.missing", path_part="skills/tidy")

    def test_description_length_boundary(self):
        for length, expect in ((1024, False), (1025, True)):
            write(self.skill(), f"""
                ---
                name: tidy
                description: {"d" * length}
                metadata:
                  status: experimental
                  targets: claude-code
                ---
                body
                """)
            hits = [f for f in self.findings() if f["rule"] == "description.length"]
            self.assertEqual(bool(hits), expect, length)

    def test_description_xml(self):
        self.edit("skills/tidy/SKILL.md", "Tidies Markdown", "Tidies <b>Markdown</b>")
        self.assertRule("description.xml", path_part="skills/tidy")

    def test_description_duplicate(self):
        agent_desc = "Writes a short friendly greeting. Use when a greeting text is needed."
        self.edit("skills/tidy/SKILL.md",
                  "Tidies Markdown tables and lists. Use when the user asks to clean up Markdown formatting.",
                  agent_desc)
        hits = self.assertRule("description.duplicate")
        paths = {h["path"] for h in hits}
        self.assertTrue(any("agents/greeter.md" in p for p in paths), paths)
        self.assertTrue(any("skills/tidy" in p for p in paths), paths)

    def test_description_with_only_use_when_is_allowed(self):
        self.edit("skills/tidy/SKILL.md", "Tidies Markdown tables and lists. Use when",
                  "Use when")
        found = [f for f in self.findings() if f["rule"].startswith("description.")]
        self.assertEqual(found, [])

    def test_metadata_values_must_be_strings(self):
        for value in ("1", "true", "null", "[a, b]", "\n    x: y"):
            self.skill().write_text(
                "---\nname: tidy\ndescription: Tidies Markdown tables. Use when asked to clean up "
                "Markdown.\nmetadata:\n  status: experimental\n  targets: claude-code\n"
                f"  custom: {value}\n---\nbody\n")
            hits = [f for f in self.findings() if f["rule"] == "metadata.type"]
            self.assertTrue(hits, value)

    def test_custom_metadata_keys_allowed(self):
        self.edit("skills/tidy/SKILL.md", "  status: experimental",
                  '  status: experimental\n  author: someone\n  version: "1.0"')
        self.assertNoRule("metadata.type")
        self.assertNoRule("metadata.key")

    def test_metadata_must_be_mapping(self):
        write(self.skill(), """
            ---
            name: tidy
            description: Tidies Markdown tables. Use when asked to clean up Markdown.
            metadata: plain
            ---
            body
            """)
        self.assertRule("metadata.type", path_part="skills/tidy")

    def test_status_value_invalid(self):
        self.edit("skills/tidy/SKILL.md", "status: experimental", "status: beta")
        self.assertRule("metadata.value", path_part="skills/tidy")

    def test_standalone_status_missing(self):
        self.edit("skills/tidy/SKILL.md", "  status: experimental\n", "")
        self.assertRule("status.missing", path_part="skills/tidy")

    def test_standalone_targets_missing(self):
        self.edit("skills/tidy/SKILL.md", "  targets: claude-code, claude-ai\n", "")
        self.assertRule("targets.missing", path_part="skills/tidy")

    def test_targets_value_invalid(self):
        self.edit("skills/tidy/SKILL.md", "claude-code, claude-ai", "claude-code, desktop")
        self.assertRule("metadata.value", path_part="skills/tidy")

    def test_plugin_skill_must_not_set_status(self):
        self.edit("plugins/demo/skills/greet/SKILL.md", "  requires: agent:greeter",
                  "  requires: agent:greeter\n  status: experimental")
        self.assertRule("metadata.key", path_part="plugins/demo/skills/greet")

    def test_version_missing(self):
        self.manifest(version=None)
        self.assertRule("version.semver", path_part="plugins/demo")

    def test_version_invalid(self):
        self.manifest(version="1.0")
        self.assertRule("version.semver", path_part="plugins/demo")

    def test_plugin_status_missing(self):
        write(self.plugin / "README.md", PLUGIN_README.replace("Статус: experimental", ""))
        self.assertRule("status.missing", path_part="plugins/demo")

    def test_status_mismatch_experimental_label_release_version(self):
        self.manifest(version="1.0.0")
        self.assertRule("status.mismatch", path_part="plugins/demo")

    def test_status_mismatch_release_label_zero_version(self):
        write(self.plugin / "README.md", RELEASE_README)
        self.assertRule("status.mismatch", path_part="plugins/demo")

    def test_skill_body_length_boundary(self):
        head = ("---\nname: tidy\ndescription: Tidies Markdown tables. Use when asked to "
                "clean up Markdown.\nmetadata:\n  status: experimental\n  targets: claude-code\n---\n")
        for lines, expect in ((500, False), (501, True)):
            self.skill().write_text(head + "line\n" * lines)
            hits = [f for f in self.findings() if f["rule"] == "skill.body-length"]
            self.assertEqual(bool(hits), expect, lines)
            if hits:
                self.assertEqual(hits[0]["level"], "WARN")

    def test_invalid_frontmatter(self):
        self.skill().write_text("# no frontmatter\n")
        self.assertRule("frontmatter.invalid", path_part="skills/tidy")

    def test_non_utf8_file_does_not_crash(self):
        self.skill().write_bytes(b"---\nname: \xff\xfe\n---\n")
        r, found = self.run_check()
        self.assertIsNotNone(found, r.stderr)
        self.assertTrue(any(f["rule"] == "frontmatter.invalid" for f in found))


# ---------------------------------------------------------------- документация

class DocsTest(RepoCase):
    def documents(self):
        return {(f["path"], f["message"]) for f in self.findings() if f["rule"] == "docs.document"}

    def test_sample_is_clean(self):
        self.assertNoRule("readme.section")
        self.assertNoRule("docs.document")
        self.assertNoRule("docs.missing")
        self.assertNoRule("readme.missing")

    def test_readme_missing(self):
        (self.plugin / "README.md").unlink()
        self.assertRule("readme.missing", path_part="plugins/demo")

    def test_doc_dir_missing(self):
        shutil.rmtree(self.docs)
        msg = self.assertRule("docs.missing", path_part="plugins/demo")[0]["message"]
        self.assertIn("docs/plugins/demo/", msg)
        for name in ("dependencies.md", "testing.md", "behavior-checks.md"):
            self.assertIn(name, msg)

    def test_old_single_doc_does_not_count(self):
        shutil.rmtree(self.docs)
        write(self.root / "docs/demo.md", "".join(PLUGIN_DOCS.values()))
        self.assertRule("docs.missing", path_part="plugins/demo")

    def test_experimental_documents(self):
        for name in ("dependencies.md", "testing.md", "behavior-checks.md"):
            self.write_docs({k: v for k, v in PLUGIN_DOCS.items() if k != name})
            self.assertIn((f"docs/plugins/demo/{name}", f"нет документа {name}"),
                          self.documents(), name)

    def test_readme_needs_no_detailed_sections(self):
        write(self.plugin / "README.md", "# demo\n\nСтатус: experimental\n")
        self.assertNoRule("readme.section")

    def test_behaviour_checks_not_needed_without_skills_agents_commands(self):
        shutil.rmtree(self.plugin / "skills")
        shutil.rmtree(self.plugin / "agents")
        self.write_docs({k: v for k, v in PLUGIN_DOCS.items() if k != "behavior-checks.md"})
        self.assertNoRule("docs.document")

    def test_release_documents(self):
        self.make_release()
        self.assertNoRule("readme.section")
        self.assertNoRule("docs.document")
        self.write_docs(PLUGIN_DOCS)
        self.assertIn(("docs/plugins/demo/architecture.md", "нет документа architecture.md"),
                      self.documents())

    def test_release_documents_not_required_for_experimental(self):
        self.assertNoRule("docs.document")

    def test_standalone_skill_behaviour_checks(self):
        (self.root / "docs/skills/tidy/behavior-checks.md").unlink()
        self.assertIn(("docs/skills/tidy/behavior-checks.md", "нет документа behavior-checks.md"),
                      self.documents())
        shutil.rmtree(self.root / "docs/skills/tidy")
        msg = self.assertRule("docs.missing", path_part="skills/tidy")[0]["message"]
        self.assertIn("docs/skills/tidy/", msg)

    def test_skill_readme_missing(self):
        for skill in (self.plugin / "skills/greet", self.root / "skills/tidy"):
            (skill / "README.md").unlink()
        hits = self.assertRule("readme.missing")
        paths = {f["path"] for f in hits}
        self.assertEqual(paths, {"plugins/demo/skills/greet", "skills/tidy"}, hits)

    def test_internal_skill_needs_readme_only(self):
        tool = self.root / ".claude/skills/helper"
        write(tool / "SKILL.md", "---\nname: helper\ndescription: Internal helper.\n---\n\nHelp.\n")
        hits = self.assertRule("readme.missing", path_part=".claude/skills/helper")
        self.assertEqual(len(hits), 1, hits)
        write(tool / "README.md", "# helper\n\nВнутренний инструмент.\n")
        found = self.findings()
        self.assertFalse([f for f in found if ".claude/skills" in f["path"]],
                         json.dumps(found, ensure_ascii=False, indent=1))


# ---------------------------------------------------------------- зависимости

class DependencyTest(RepoCase):
    def greet(self, metadata_line, body="Delegate to `demo:greeter`."):
        write(self.plugin / "skills/greet/SKILL.md", f"""
            ---
            name: greet
            description: Greets the user by name through the greeter agent. Use when the user asks for a greeting.
            metadata:
              {metadata_line}
            ---

            {body}
            """)

    def test_requires_unresolved_agent(self):
        self.greet("requires: agent:missing")
        self.assertRule("requires.unresolved", path_part="skills/greet")

    def test_requires_bad_syntax(self):
        self.greet("requires: greeter")
        self.assertRule("metadata.value", path_part="skills/greet")

    def test_requires_unknown_kind(self):
        self.greet("requires: tool:x")
        self.assertRule("metadata.value", path_part="skills/greet")

    def test_requires_skill_in_plugin(self):
        self.greet("requires: agent:greeter, skill:greet")
        self.assertNoRule("requires.unresolved")

    def test_requires_command_in_plugin(self):
        write(self.plugin / "commands/hi.md", "---\nname: hi\ndescription: Says hi now. Use when the user types hi.\n---\nhi\n")
        self.greet("requires: agent:greeter, command:hi")
        self.assertNoRule("requires.unresolved")

    def test_undeclared_reference_in_body(self):
        self.greet("custom: x")
        self.assertRule("requires.undeclared", path_part="skills/greet")

    def test_cross_plugin_reference(self):
        other = self.root / "plugins/other"
        write(other / ".claude-plugin/plugin.json", json.dumps(
            {"name": "other", "version": "0.1.0", "description": "Experimental: Other plugin."}))
        write(other / "agents/helper.md", "---\nname: helper\ndescription: Helps with things. Use when help is needed.\n---\nx\n")
        self.greet("requires: agent:greeter", body="Delegate to `demo:greeter` or `other:helper`.")
        self.assertRule("requires.cross-plugin", path_part="skills/greet")

    def standalone(self, metadata, body="Body."):
        lines = [l.strip() for l in metadata.strip().splitlines() if l.strip()]
        md = "".join(f"  {l}\n" for l in lines)
        (self.root / "skills/tidy/SKILL.md").write_text(
            "---\nname: tidy\ndescription: Tidies Markdown tables and lists. Use when the user "
            f"asks to clean up Markdown formatting.\nmetadata:\n{md}---\n\n{body}\n")

    def test_standalone_agent_dep_requires_claude_code_only(self):
        self.standalone("""
            status: experimental
            targets: claude-code, claude-ai
            requires: agent:greeter
            """)
        self.assertRule("requires.target", path_part="skills/tidy")

    def test_standalone_agent_dep_without_copies(self):
        self.standalone("""
            status: experimental
            targets: claude-code
            requires: agent:greeter
            """)
        self.assertRule("requires.unresolved", path_part="skills/tidy")

    def test_standalone_agent_dep_resolved_in_copy(self):
        self.standalone("""
            status: experimental
            targets: claude-code
            requires: agent:greeter
            """)
        shutil.copytree(self.root / "skills/tidy", self.plugin / "skills/tidy")
        self.assertNoRule("requires.unresolved")
        self.assertNoRule("copy.differs")
        self.assertNoRule("metadata.key")
        self.assertNoRule("description.duplicate")

    def test_copy_differs_from_source(self):
        shutil.copytree(self.root / "skills/tidy", self.plugin / "skills/tidy")
        with open(self.plugin / "skills/tidy/SKILL.md", "a") as f:
            f.write("edited\n")
        self.assertRule("copy.differs", path_part="plugins/demo/skills/tidy")

    def test_standalone_skill_dep(self):
        self.standalone("""
            status: experimental
            targets: claude-code, claude-ai
            requires: skill:other
            """)
        self.assertRule("requires.unresolved", path_part="skills/tidy")
        write(self.root / "skills/other/SKILL.md", """
            ---
            name: other
            description: Another helper skill. Use when another helper is needed.
            metadata:
              status: experimental
              targets: claude-code
            ---
            x
            """)
        self.assertRule("requires.target", path_part="skills/tidy")

    def test_standalone_script_needs_python_and_packages(self):
        write(self.root / "skills/tidy/scripts/fmt.py", "import json\nimport yaml\n")
        write(self.root / "skills/tidy/tests/test_fmt.py",
              "import unittest\nclass T(unittest.TestCase):\n    def test_x(self):\n        'fmt.py'\n")
        hits = self.assertRule("deps.undeclared", path_part="skills/tidy")
        text = " ".join(h["message"] for h in hits)
        self.assertIn("python", text.lower())
        self.assertIn("yaml", text)
        self.standalone("""
            status: experimental
            targets: claude-code, claude-ai
            requires: bin:python3, pkg:yaml
            """)
        self.assertNoRule("deps.undeclared")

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

    def test_hook_inline_command(self):
        self.hooks('echo hi')
        self.assertRule("hooks.inline", path_part="hooks/hooks.json")

    def test_hook_python_without_isolation(self):
        self.hooks('python3 "${CLAUDE_PLUGIN_ROOT}/scripts/hello.py"')
        self.assertRule("hooks.python-isolated", path_part="hooks/hooks.json")

    def test_hooks_invalid_json(self):
        (self.plugin / "hooks/hooks.json").write_text("{")
        self.assertRule("hooks.invalid", path_part="hooks/hooks.json")

    def test_plugin_python_not_declared(self):
        write(self.deps_doc, "Нет.\n")
        self.assertRule("deps.undeclared", path_part="plugins/demo")

    def test_plugin_package_not_declared(self):
        write(self.plugin / "scripts/hello.py", "import json\nimport requests\nfrom . import x\n")
        hits = self.assertRule("deps.undeclared", path_part="plugins/demo")
        self.assertTrue(any("requests" in h["message"] for h in hits))
        write(self.deps_doc, "Python 3.10+, пакет requests.\n")
        self.assertNoRule("deps.undeclared")

    def test_local_module_import_is_not_a_package(self):
        write(self.plugin / "scripts/helper.py", "X = 1\n")
        write(self.plugin / "scripts/hello.py", "import helper\n")
        write(self.plugin / "tests/test_helper.py",
              "import unittest\nclass T(unittest.TestCase):\n    def test_x(self):\n        'helper.py'\n")
        self.assertNoRule("deps.undeclared")

    def test_script_syntax_error_reported(self):
        write(self.plugin / "scripts/hello.py", "def (:\n")
        self.assertRule("script.invalid", path_part="scripts/hello.py")


# ---------------------------------------------------------------- влияние на поведение и данные

class BehaviourAndDataTest(RepoCase):
    """Раздел 4 CONTRIBUTING: «Влияние на поведение Claude и данные пользователя».

    Раскрытие поведения — в README Plugin, сценарии проверки поведения и зависимости —
    в технической документации docs/plugins/<plugin>/.
    """

    DISCLOSURE = ("readme.section", "нет раздела '## Поведение и данные'")
    SCENARIOS = ("docs.document", "нет документа behavior-checks.md")

    def setUp(self):
        super().setUp()
        # плагин только с хуком: требования к разделам задаёт сам хук
        shutil.rmtree(self.plugin / "skills")
        shutil.rmtree(self.plugin / "agents")
        self.write_docs({k: v for k, v in PLUGIN_DOCS.items() if k != "behavior-checks.md"})

    def hook_script(self, text):
        write(self.plugin / "scripts/hello.py", text)

    def sections(self):
        return {(f["rule"], f["message"]) for f in self.findings()
                if f["rule"] in ("readme.section", "docs.document")}

    def test_plain_hook_needs_no_disclosure(self):
        self.assertEqual(self.sections(), set())

    def test_context_hook_needs_disclosure_and_scenarios(self):
        for marker in ("additionalContext", "systemMessage", "permissionDecision", '"decision"'):
            self.hook_script(f'import json\nprint(json.dumps({{{marker if marker.startswith(chr(34)) else repr(marker)}: "x"}}))\n')
            found = self.sections()
            self.assertIn(self.DISCLOSURE, found, marker)
            self.assertIn(self.SCENARIOS, found, marker)

    def test_blocking_hook_needs_disclosure(self):
        self.hook_script("import sys\nsys.exit(2)\n")
        self.assertIn(self.DISCLOSURE, self.sections())

    def test_disclosed_context_hook_is_clean(self):
        self.hook_script('import json\nprint(json.dumps({"additionalContext": "x"}))\n')
        write(self.plugin / "README.md", PLUGIN_README
              + "\n## Поведение и данные\n\nДобавляет подсказку в контекст.\n")
        self.write_docs(PLUGIN_DOCS)
        self.assertEqual(self.sections(), set())

    def test_disclosure_in_doc_does_not_replace_readme(self):
        self.hook_script('import json\nprint(json.dumps({"additionalContext": "x"}))\n')
        write(self.docs / "behavior-and-data.md", "# Поведение и данные\n\nДобавляет подсказку в контекст.\n")
        self.assertIn(self.DISCLOSURE, self.sections())

    def test_marker_in_unrelated_script_is_ignored(self):
        write(self.plugin / "scripts/notes.py", 'TEXT = "additionalContext"\n')
        write(self.plugin / "tests/test_notes.py",
              "import unittest\nclass T(unittest.TestCase):\n    def test_x(self):\n        'notes.py'\n")
        self.assertNotIn(self.SCENARIOS, self.sections())

    def test_home_access_needs_disclosure(self):
        for code in ('import os\nP = os.path.expanduser("~/x.log")\n',
                     "from pathlib import Path\nP = Path.home() / 'x'\n",
                     'import os\nP = os.environ["HOME"]\n',
                     'import os\nP = os.environ.get("HOME")\n'):
            self.hook_script(code)
            found = self.sections()
            self.assertIn(self.DISCLOSURE, found, code)
            self.assertNotIn(self.SCENARIOS, found, code)

    def test_home_access_in_any_plugin_script(self):
        write(self.plugin / "scripts/util.py", 'import os\nP = os.path.expanduser("~")\n')
        write(self.plugin / "tests/test_util.py",
              "import unittest\nclass T(unittest.TestCase):\n    def test_x(self):\n        'util.py'\n")
        self.assertIn(self.DISCLOSURE, self.sections())

    def test_home_access_in_tests_is_ignored(self):
        write(self.plugin / "tests/test_env.py",
              "import os, unittest\nclass T(unittest.TestCase):\n    def test_x(self):\n"
              "        self.assertTrue(os.environ['HOME'])\n")
        self.assertEqual(self.sections(), set())

    def test_claude_internal_files_need_version(self):
        self.hook_script('import os\nP = os.path.join(os.path.expanduser("~"), ".claude", "plugins")\n')
        hits = self.assertRule("deps.claude-internal", path_part="plugins/demo")
        self.assertIn("docs/plugins/demo/dependencies.md", hits[0]["message"])
        write(self.deps_doc, DEPS + "Читает ~/.claude/plugins (Claude Code).\n")
        self.assertRule("deps.claude-internal", path_part="plugins/demo")
        write(self.deps_doc, DEPS + "Читает ~/.claude/plugins, проверено на Claude Code 2.1.346.\n")
        self.assertNoRule("deps.claude-internal")

    def test_claude_version_in_readme_does_not_count(self):
        self.hook_script('import os\nP = os.path.join(os.path.expanduser("~"), ".claude", "plugins")\n')
        write(self.plugin / "README.md", PLUGIN_README
              + "\n## Зависимости\n\nЧитает ~/.claude/plugins, проверено на Claude Code 2.1.346.\n")
        self.assertRule("deps.claude-internal", path_part="plugins/demo")

    def test_claude_internal_fstring_path(self):
        self.hook_script('import os\nHOME = os.path.expanduser("~")\nP = f"{HOME}/.claude/skills"\n')
        self.assertRule("deps.claude-internal", path_part="plugins/demo")

    def test_project_claude_dir_is_not_internal(self):
        self.hook_script('import sys\nP = sys.argv[1] + "/.claude/skills"\n')
        self.assertNoRule("deps.claude-internal")

    def test_missing_files_list_required_sections(self):
        self.hook_script('import json\nprint(json.dumps({"additionalContext": "x"}))\n')
        (self.plugin / "README.md").unlink()
        shutil.rmtree(self.docs)
        msg = self.assertRule("readme.missing", path_part="plugins/demo")[0]["message"]
        self.assertIn("'## Поведение и данные'", msg)
        msg = self.assertRule("docs.missing", path_part="plugins/demo")[0]["message"]
        for name in ("dependencies.md", "testing.md", "behavior-checks.md"):
            self.assertIn(name, msg)

    def test_claude_internal_reported_without_doc(self):
        self.hook_script('import os\nP = os.path.join(os.path.expanduser("~"), ".claude")\n')
        shutil.rmtree(self.docs)
        self.assertRule("deps.claude-internal", path_part="plugins/demo")

    def test_release_plain_hook_needs_no_disclosure(self):
        # Раскрытие любых хуков и скриптов для release требовал только Claude Directory.
        self.make_release()
        write(self.plugin / "README.md", RELEASE_README.replace("## Поведение и данные", "## Прочее"))
        self.assertNotIn(self.DISCLOSURE, self.sections())

    def test_release_context_hook_needs_disclosure(self):
        self.make_release()
        self.hook_script('import json\nprint(json.dumps({"additionalContext": "x"}))\n')
        write(self.plugin / "README.md", RELEASE_README.replace("## Поведение и данные", "## Прочее"))
        self.assertIn(self.DISCLOSURE, self.sections())


# ---------------------------------------------------------------- тесты компонентов

class ComponentTestsTest(RepoCase):
    def test_script_without_test(self):
        write(self.plugin / "scripts/extra.sh", "echo hi\n")
        self.assertRule("tests.missing", path_part="scripts/extra.sh")

    def test_failing_tests(self):
        write(self.plugin / "tests/test_fail.py",
              "import unittest\nclass T(unittest.TestCase):\n    def test_x(self):\n        self.fail('boom')\n")
        hits = self.assertRule("tests.failed", path_part="plugins/demo")
        self.assertIn("boom", hits[0]["message"])

    def test_tests_dir_without_tests(self):
        shutil.rmtree(self.plugin / "tests")
        (self.plugin / "tests").mkdir()
        self.assertRule("tests.missing", path_part="scripts/hello.py")

    def test_component_tests_get_isolated_home(self):
        write(self.plugin / "tests/test_home.py", f"""
            import os, unittest
            class T(unittest.TestCase):
                def test_home(self):
                    self.assertNotEqual(os.environ["HOME"], {str(self.home)!r})
                    self.assertTrue(os.path.isdir(os.environ["HOME"]))
            """)
        self.assertNoRule("tests.failed")

    def test_hanging_tests_time_out(self):
        write(self.plugin / "tests/test_hang.py",
              "import time, unittest\nclass T(unittest.TestCase):\n    def test_x(self):\n        time.sleep(30)\n")
        r, found = self.run_check("--test-timeout", "2")
        hits = [f for f in found if f["rule"] == "tests.failed"]
        self.assertTrue(hits, found)
        self.assertIn("timeout", hits[0]["message"].lower())


# ---------------------------------------------------------------- запреты

class ForbiddenFilesTest(RepoCase):
    def test_forbidden_files(self):
        for rel in ("plugins/demo/.env", "plugins/demo/.env.local", "dist.zip",
                    "plugins/demo/run.log", ".claude/settings.local.json", "CLAUDE.local.md"):
            write(self.root / rel, "x")
        hits = self.assertRule("forbidden.file")
        paths = {h["path"] for h in hits}
        for rel in ("plugins/demo/.env", "plugins/demo/.env.local", "dist.zip",
                    "plugins/demo/run.log", ".claude/settings.local.json", "CLAUDE.local.md"):
            self.assertIn(rel, paths)

    @unittest.skipUnless(shutil.which("git"), "git не установлен")
    def test_gitignored_files_are_not_reported(self):
        git = lambda *a: subprocess.run(["git", "-C", str(self.root), *a],
                                        capture_output=True, check=True, env=self.env())
        git("init", "-q")
        write(self.root / ".gitignore", "*.log\n")
        write(self.root / "ignored.log", "x")
        write(self.root / "visible.zip", "x")
        paths = {f["path"] for f in self.findings() if f["rule"] == "forbidden.file"}
        self.assertNotIn("ignored.log", paths)
        self.assertIn("visible.zip", paths)


# ---------------------------------------------------------------- release

class ReleaseTest(RepoCase):
    def test_clean_release(self):
        self.make_release()
        found = self.findings()
        self.assertEqual([f for f in found if f["level"] == "ERROR"], [],
                         json.dumps(found, ensure_ascii=False, indent=1))

    def test_release_requires_author(self):
        self.make_release(author=False)
        self.assertRule("release.author", path_part="plugins/demo")

    def test_release_requires_network_hosts(self):
        self.make_release(network=False)
        self.assertRule("release.network", path_part="plugins/demo")

    def test_experimental_does_not_require_release_fields(self):
        rules = self.rules()
        self.assertNotIn("release.author", rules)
        self.assertNotIn("release.network", rules)

    def test_validator_profile_does_not_depend_on_status(self):
        for release in (False, True):
            if release:
                (self.bin / "calls.jsonl").unlink()
                self.make_release()
            self.run_check()
            plugin_calls = [c for c in self.calls() if c["target"].endswith("plugins/demo")]
            self.assertTrue(plugin_calls)
            self.assertNotIn("--profile", plugin_calls[-1]["args"])


# ---------------------------------------------------------------- валидатор

class ValidatorTest(RepoCase):
    def test_all_targets_are_validated_with_json(self):
        self.run_check()
        calls = self.calls()
        targets = [c["target"] for c in calls]
        self.assertTrue(any(t.endswith("plugins/demo") for t in targets), targets)
        self.assertTrue(any(t == str(self.root.resolve()) for t in targets), targets)
        self.assertEqual(len(calls), 3, targets)  # плагин, маркетплейс, skills
        for c in calls:
            self.assertIn("--json", c["args"])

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
        for release in (False, True):
            if release:
                self.make_release()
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

    def test_standalone_skill_paths_mapped_back(self):
        self.fake(reports={"check-skills": {"success": True, "manifest": None, "contents": [
            {"file": "{target}/skills/tidy/SKILL.md", "errors": [],
             "warnings": [{"path": "description", "message": "hmm"}]}], "directory": None}})
        warn = [f for f in self.findings() if f["rule"] == "validator.warning"]
        self.assertTrue(any(f["path"] == "skills/tidy/SKILL.md" for f in warn), warn)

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
        write(self.plugin / ".env", "x")  # есть нарушения — всё равно ничего не меняем
        before = self.snapshot(self.root)
        self.run_check()
        self.assertEqual(self.snapshot(self.root), before)
        self.assertEqual(list(self.home.iterdir()), [], "HOME пользователя изменён")
        self.assertEqual(list(self.tmpdir.iterdir()), [], "временные файлы не удалены")

    def test_component_tests_cannot_touch_user_home(self):
        write(self.plugin / "tests/test_write_home.py", """
            import os, unittest
            class T(unittest.TestCase):
                def test_write(self):
                    open(os.path.join(os.environ["HOME"], "touched"), "w").close()
            """)
        self.run_check()
        self.assertFalse((self.home / "touched").exists())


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

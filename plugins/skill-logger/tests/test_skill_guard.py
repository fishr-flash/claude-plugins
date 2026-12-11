import json, os, subprocess, sys, tempfile, unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "skill_guard.py"


class SkillGuardTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        (self.home / ".claude").mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    # --- подготовка поддельного окружения ---
    def add_plugin(self, name, kind):
        m = self.home / ".claude/plugins/synced/acc/manifest.json"
        m.parent.mkdir(parents=True, exist_ok=True)
        data = json.loads(m.read_text()) if m.exists() else {"plugins": []}
        data["plugins"].append({"name": name, "marketplaceKind": kind})
        m.write_text(json.dumps(data))

    def add_synced_skill(self, name, source):
        m = self.home / ".claude/skills/synced/acc/manifest.json"
        m.parent.mkdir(parents=True, exist_ok=True)
        data = json.loads(m.read_text()) if m.exists() else {"skills": []}
        data["skills"].append({"name": name, "source": source})
        m.write_text(json.dumps(data))

    # --- запуск скрипта ---
    def run_guard(self, stdin_text):
        return subprocess.run(
            [sys.executable, "-I", str(SCRIPT)],
            input=stdin_text, capture_output=True, text=True,
            env={"HOME": str(self.home), "PATH": os.environ["PATH"]},
        )

    def context_for(self, skill, cwd="."):
        r = self.run_guard(json.dumps({"tool_input": {"skill": skill, "args": "x"}, "cwd": str(cwd)}))
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)["hookSpecificOutput"]
        self.assertEqual(out["hookEventName"], "PostToolUse")
        return out["additionalContext"]

    # --- сами проверки ---
    def test_own_uploaded_plugin_stops(self):
        self.add_plugin("repo-worker", "account_uploads")
        self.assertIn("SKILL STOP", self.context_for("repo-worker:repo-worker"))

    def test_third_party_plugin_only_notices(self):
        self.add_plugin("someone-tool", "marketplace")
        ctx = self.context_for("someone-tool:x")
        self.assertIn("SKILL NOTICE", ctx)
        self.assertNotIn("SKILL STOP", ctx)

    def test_anthropic_skill_only_notices(self):
        self.add_synced_skill("pdf", "anthropic")
        self.assertIn("SKILL NOTICE", self.context_for("anthropic-skills:pdf"))

    def test_local_project_skill_is_own(self):
        proj = self.home / "proj"
        (proj / ".claude/skills/my-skill").mkdir(parents=True)
        (proj / ".claude/skills/my-skill/SKILL.md").write_text("x")
        self.assertIn("SKILL STOP", self.context_for("my-skill", cwd=proj))

    def test_unknown_skill_is_treated_as_own(self):
        self.assertIn("SKILL STOP", self.context_for("nobody-knows"))

    def test_garbage_input_never_breaks_session(self):
        r = self.run_guard("not json at all")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout, "")
        log = (self.home / ".claude/skill-calls.log").read_text()
        self.assertIn("GUARD ERROR", log)

    def test_every_call_is_logged(self):
        self.add_plugin("repo-worker", "account_uploads")
        self.context_for("repo-worker:repo-worker")
        log = (self.home / ".claude/skill-calls.log").read_text()
        self.assertIn("own", log)
        self.assertIn("repo-worker:repo-worker", log)


if __name__ == "__main__":
    unittest.main()
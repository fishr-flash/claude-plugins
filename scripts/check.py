#!/usr/bin/env python3
"""Проверка компонентов репозитория на соответствие CONTRIBUTING.md.

Запускает штатный валидатор `claude plugin validate --json` (с временным HOME,
без учётных данных) и дополняет его проверкой требований разделов 1–3
CONTRIBUTING.md, которые валидатор не проверяет. Повышение версий (§2)
проверяется по изменениям в индексе git относительно HEAD, то есть перед
коммитом. Только стандартная библиотека Python 3.10+.

Коды выхода: 0 — ошибок нет, 1 — есть ошибки, 2 — проверку нельзя выполнить.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path

ERROR, WARN = "ERROR", "WARN"

SEMVER_RE = re.compile(
    r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?$")
VALIDATOR_TIMEOUT = 120
GIT_TIMEOUT = 60


@dataclass(frozen=True)
class Finding:
    level: str
    rule: str
    path: str
    message: str


class CheckError(Exception):
    """Проверку нельзя выполнить (код выхода 2)."""


# ------------------------------------------------------------------ frontmatter

def _scalar(raw: str):
    """Значение YAML-скаляра по правилам YAML 1.2 core schema."""
    s = raw.strip()
    if not s:
        return None
    if s[0] == '"':
        try:
            return json.loads(s)
        except ValueError:
            return s.strip('"')
    if s[0] == "'":
        return s[1:-1].replace("''", "'") if s.endswith("'") and len(s) > 1 else s
    comment = re.search(r"\s#", s)
    if comment:
        s = s[:comment.start()].rstrip()
    if s.startswith("[") and s.endswith("]"):
        inner = s[1:-1].strip()
        return [_scalar(x) for x in inner.split(",")] if inner else []
    if s.startswith("{") and s.endswith("}"):
        out = {}
        for part in filter(None, (p.strip() for p in s[1:-1].split(","))):
            k, _, v = part.partition(":")
            out[k.strip()] = _scalar(v)
        return out
    if s in ("null", "Null", "NULL", "~"):
        return None
    if s in ("true", "True", "TRUE"):
        return True
    if s in ("false", "False", "FALSE"):
        return False
    if re.fullmatch(r"[-+]?(0|[1-9]\d*)", s):
        return int(s)
    if re.fullmatch(r"[-+]?(\d+\.\d*|\.\d+)([eE][-+]?\d+)?|[-+]?\d+[eE][-+]?\d+", s):
        return float(s)
    return s


_KEY_RE = re.compile(r"^([A-Za-z0-9_-]+):(?:\s(.*))?$")


def _parse_block(lines, start, indent, problems):
    """Разбирает отображение с данным отступом; возвращает (dict, следующий индекс)."""
    out, i = {}, start
    while i < len(lines):
        line = lines[i]
        if not line.strip() or line.lstrip().startswith("#"):
            i += 1
            continue
        cur = len(line) - len(line.lstrip(" "))
        if cur < indent:
            break
        if cur > indent:
            problems.append(f"неожиданный отступ: {line.strip()!r}")
            i += 1
            continue
        m = _KEY_RE.match(line.strip())
        if not m:
            problems.append(f"непонятная строка: {line.strip()!r}")
            i += 1
            continue
        key, rest = m.group(1), (m.group(2) or "").strip()
        i += 1
        if rest in ("|", "|-", "|+", ">", ">-", ">+"):
            block = []
            while i < len(lines) and (not lines[i].strip()
                                      or len(lines[i]) - len(lines[i].lstrip(" ")) > indent):
                block.append(lines[i].strip())
                i += 1
            while block and not block[-1]:
                block.pop()
            out[key] = ("\n" if rest[0] == "|" else " ").join(block)
        elif rest and not rest.startswith("#"):
            out[key] = _scalar(rest)
        else:
            j = i
            while j < len(lines) and (not lines[j].strip() or lines[j].lstrip().startswith("#")):
                j += 1
            if j < len(lines) and len(lines[j]) - len(lines[j].lstrip(" ")) > indent:
                child = len(lines[j]) - len(lines[j].lstrip(" "))
                if lines[j].strip().startswith("- ") or lines[j].strip() == "-":
                    items = []
                    while j < len(lines):
                        s = lines[j].strip()
                        ind = len(lines[j]) - len(lines[j].lstrip(" "))
                        if not s or s.startswith("#"):
                            j += 1
                            continue
                        if ind != child or not s.startswith("-"):
                            break
                        items.append(_scalar(s[1:]))
                        j += 1
                    out[key], i = items, j
                else:
                    out[key], i = _parse_block(lines, j, child, problems)
            else:
                out[key] = None
    return out, i


def parse_frontmatter(text: str):
    """Возвращает (поля или None, тело, список проблем)."""
    if text.startswith("﻿"):
        text = text[1:]
    lines = text.split("\n")
    if not lines or lines[0].strip() != "---":
        return None, text, ["нет YAML-frontmatter в начале файла"]
    for end in range(1, len(lines)):
        if lines[end].strip() == "---":
            break
    else:
        return None, text, ["frontmatter не закрыт строкой ---"]
    problems: list[str] = []
    fields, _ = _parse_block(lines[1:end], 0, 0, problems)
    return fields, "\n".join(lines[end + 1:]), problems


def valid_semver(version) -> bool:
    return isinstance(version, str) and bool(SEMVER_RE.match(version))


def _semver_key(version: str):
    core, _, pre = version.split("+", 1)[0].partition("-")
    major, minor, patch = (int(x) for x in core.split("."))
    # Версия без pre-release выше любой своей pre-release (SemVer 2.0.0, п. 11).
    pre_key = (1,) if not pre else (0, *(
        (0, int(p), "") if p.isdigit() else (1, 0, p) for p in pre.split(".")))
    return (major, minor, patch), pre_key


def compare_semver(a: str, b: str) -> int:
    """Сравнивает версии SemVer по старшинству: <0, 0 или >0. Build metadata не учитывается."""
    ka, kb = _semver_key(a), _semver_key(b)
    if ka[0] != kb[0]:
        return -1 if ka[0] < kb[0] else 1
    pa, pb = ka[1], kb[1]
    if pa[0] != pb[0]:
        return -1 if pa[0] < pb[0] else 1
    # Обе pre-release: поля по порядку; более короткий набор при равном префиксе младше.
    for x, y in zip(pa[1:], pb[1:]):
        if x != y:
            return -1 if x < y else 1
    return (len(pa) > len(pb)) - (len(pa) < len(pb))


# ------------------------------------------------------------------ модель

@dataclass
class Component:
    kind: str            # skill | agent | command
    name: str            # имя по файлу или папке
    path: Path           # SKILL.md или файл агента/команды
    plugin: "Plugin | None"
    fields: dict | None
    body: str


@dataclass
class Plugin:
    name: str
    path: Path
    manifest: dict | None
    readme: str | None
    skills: dict
    agents: dict
    commands: dict


class Checker:
    def __init__(self, root: Path, claude: str):
        self.root = root.resolve()
        self.claude = claude
        self.findings: list[Finding] = []
        self.plugins: dict[str, Plugin] = {}

    # --- общее ---
    def rel(self, path) -> str:
        p = Path(path)
        try:
            return p.resolve().relative_to(self.root).as_posix()
        except ValueError:
            return p.as_posix()

    def add(self, level, rule, path, message):
        self.findings.append(Finding(level, rule, self.rel(path) if path else ".", message))

    def read(self, path: Path, rule="frontmatter.invalid"):
        try:
            return path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            self.add(ERROR, rule, path, "файл не в кодировке UTF-8")
        except OSError as e:
            self.add(ERROR, rule, path, f"не удалось прочитать: {e}")
        return None

    def load_json(self, path: Path, rule):
        text = self.read(path, rule)
        if text is None:
            return None
        try:
            return json.loads(text)
        except ValueError as e:
            self.add(ERROR, rule, path, f"некорректный JSON: {e}")
            return None

    # --- сбор ---
    def load_component(self, kind, name, path, plugin):
        text = self.read(path)
        fields, body, problems = (None, "", []) if text is None else parse_frontmatter(text)
        if text is not None and (fields is None or problems):
            self.add(ERROR, "frontmatter.invalid", path, "; ".join(problems))
        return Component(kind, name, path, plugin, fields if isinstance(fields, dict) else None, body)

    def collect(self):
        for d in sorted((self.root / "plugins").glob("*/")):
            if d.name.startswith("."):
                continue
            manifest_file = d / ".claude-plugin/plugin.json"
            manifest = self.load_json(manifest_file, "manifest.invalid") if manifest_file.is_file() else None
            if not manifest_file.is_file():
                self.add(ERROR, "manifest.invalid", d, "нет .claude-plugin/plugin.json")
            if manifest is not None and not isinstance(manifest, dict):
                self.add(ERROR, "manifest.invalid", manifest_file, "манифест не является объектом JSON")
                manifest = None
            readme_file = d / "README.md"
            readme = self.read(readme_file, "readme.missing") if readme_file.is_file() else None
            plugin = Plugin(d.name, d, manifest, readme, {}, {}, {})
            for s in sorted((d / "skills").glob("*/SKILL.md")):
                plugin.skills[s.parent.name] = self.load_component("skill", s.parent.name, s, plugin)
            for a in sorted((d / "agents").glob("*.md")):
                plugin.agents[a.stem] = self.load_component("agent", a.stem, a, plugin)
            for c in sorted((d / "commands").glob("*.md")):
                plugin.commands[c.stem] = self.load_component("command", c.stem, c, plugin)
            self.plugins[d.name] = plugin

    def components(self):
        for p in self.plugins.values():
            yield from p.skills.values()
            yield from p.agents.values()
            yield from p.commands.values()

    # ------------------------------------------------------------------ валидатор
    def validate(self):
        for p in self.plugins.values():
            report = self.run_validator(p.path, [])
            if report is not None:
                self.report_findings(report, p.path, p.path)
        market = self.root / ".claude-plugin/marketplace.json"
        if market.is_file():
            report = self.run_validator(self.root, [])
            if report is not None:
                self.report_findings(report, market, self.root, skip_plugin_entries=True)

    def run_validator(self, target: Path, extra, label=None):
        label = label or target
        home = tempfile.mkdtemp(prefix="check-home-")
        env = {"PATH": os.environ.get("PATH", ""), "HOME": home,
               "TMPDIR": tempfile.gettempdir(), "LANG": os.environ.get("LANG", "C.UTF-8")}
        try:
            r = subprocess.run([self.claude, "plugin", "validate", str(target), "--json", *extra],
                               capture_output=True, text=True, env=env, timeout=VALIDATOR_TIMEOUT,
                               cwd=self.root)
        except FileNotFoundError:
            raise CheckError(f"не найден claude: {self.claude}")
        except subprocess.TimeoutExpired:
            self.add(ERROR, "validator.failed", label, f"валидатор не ответил за {VALIDATOR_TIMEOUT} с")
            return None
        finally:
            shutil.rmtree(home, ignore_errors=True)
        try:
            report = json.loads(r.stdout)
            if not isinstance(report, dict):
                raise ValueError("не объект")
        except ValueError:
            tail = (r.stderr or r.stdout).strip()[-500:]
            self.add(ERROR, "validator.failed", label,
                     f"валидатор завершился с кодом {r.returncode} без JSON-отчёта: {tail}")
            return None
        return report

    def report_findings(self, report, label, base: Path, skip_plugin_entries=False):
        """Переносит отчёт валидатора в находки.

        Находки каталога (поле directory отчёта) не учитываются: требования,
        обусловленные только публикацией в Claude Directory, проект не предъявляет.
        """
        before = len(self.findings)
        base = Path(base).resolve()

        def where(file):
            if not file:
                return label
            f = Path(file)
            if not f.is_absolute():
                f = base / f
            return f

        sections = []
        if isinstance(report.get("manifest"), dict):
            sections.append(report["manifest"])
        sections += [c for c in report.get("contents") or [] if isinstance(c, dict)]
        for sec in sections:
            path = where(sec.get("file"))
            if sec is report.get("manifest") and Path(str(sec.get("file", ""))).is_dir():
                path = label
            for level, key, rule in ((ERROR, "errors", "validator.error"),
                                     (WARN, "warnings", "validator.warning")):
                for item in sec.get(key) or []:
                    p = str(item.get("path") or "")
                    if skip_plugin_entries and p.startswith("plugins[") and "plugin.json" in p:
                        continue
                    msg = f"{p}: {item.get('message', '')}" if p else str(item.get("message", ""))
                    self.add(level, rule, path, msg)
        new_errors = any(f.level == ERROR for f in self.findings[before:])
        if report.get("success") is False and not new_errors:
            self.add(ERROR, "validator.failed", label, "валидатор сообщил о неудаче")

    # ------------------------------------------------------------------ структура
    def check_structure(self):
        market_file = self.root / ".claude-plugin/marketplace.json"
        market = None
        if market_file.is_file():
            market = self.load_json(market_file, "marketplace.invalid")
        elif self.plugins:
            self.add(ERROR, "marketplace.missing", market_file, "нет каталога плагинов")
        entries = {}
        if isinstance(market, dict):
            for e in market.get("plugins") or []:
                if isinstance(e, dict):
                    entries[e.get("name")] = e
        for p in self.plugins.values():
            m = p.manifest or {}
            if p.manifest is not None and m.get("name") != p.name:
                self.add(ERROR, "name.mismatch", p.path,
                         f"name в plugin.json ({m.get('name')!r}) не совпадает с папкой {p.name!r}")
            entry = entries.get(p.name)
            src = str((entry or {}).get("source", "")).rstrip("/")
            if market is not None and (entry is None or src not in (f"./plugins/{p.name}", f"plugins/{p.name}")):
                self.add(ERROR, "marketplace.missing", p.path,
                         f"плагин не зарегистрирован в marketplace.json с source ./plugins/{p.name}")
        for c in self.components():
            if c.fields is None:
                continue
            target = c.path.parent if c.kind == "skill" else c.path
            name = c.fields.get("name")
            if name is None and c.kind != "command":
                self.add(ERROR, "name.mismatch", target, "нет name во frontmatter")
            elif name is not None and name != c.name:
                self.add(ERROR, "name.mismatch", target,
                         f"name {name!r} не совпадает с {'папкой' if c.kind == 'skill' else 'файлом'} {c.name!r}")

    # ------------------------------------------------------------------ метаданные
    def check_metadata(self):
        for p in self.plugins.values():
            if p.manifest is None:
                continue
            v = p.manifest.get("version")
            if not valid_semver(v):
                self.add(ERROR, "version.semver", p.path, f"version {v!r} не semver")
            a = p.manifest.get("author")
            if not (isinstance(a, dict) and isinstance(a.get("name"), str) and a["name"].strip()):
                self.add(ERROR, "author.missing", p.path, "нет author с непустым name в plugin.json")
        for c in self.components():
            if c.fields is None:
                continue
            d = c.fields.get("description")
            if d is None or (isinstance(d, str) and not d.strip()):
                self.add(ERROR, "description.missing", c.path, "нет description")
            elif not isinstance(d, str):
                self.add(ERROR, "description.missing", c.path, "description должен быть строкой")

    # ------------------------------------------------------------------ документация
    def check_docs(self):
        """README Plugins, Skills и Subagents."""
        for c in self.components():
            if c.kind == "skill" and not (c.path.parent / "README.md").is_file():
                self.add(ERROR, "readme.missing", c.path.parent, "нет README.md Skill")
            if c.kind == "agent":
                readme = self.root / "docs/plugins" / c.plugin.name / "agents" / c.name / "README.md"
                if not readme.is_file():
                    self.add(ERROR, "readme.missing", c.path, f"нет README.md Subagent: {self.rel(readme)}")
        for p in self.plugins.values():
            if p.readme is None:
                self.add(ERROR, "readme.missing", p.path, "нет README.md Plugin")

    # ------------------------------------------------------------------ пути hooks
    def check_hooks(self, p: Plugin):
        f = p.path / "hooks/hooks.json"
        if not f.is_file():
            return
        data = self.load_json(f, "hooks.invalid")
        if data is None:
            return
        hooks = data.get("hooks") if isinstance(data, dict) else None
        if not isinstance(hooks, dict):
            self.add(ERROR, "hooks.invalid", f, "нет объекта hooks")
            return
        for event, groups in hooks.items():
            for group in groups if isinstance(groups, list) else []:
                for h in (group.get("hooks") or []) if isinstance(group, dict) else []:
                    if isinstance(h, dict) and h.get("type") == "command":
                        self.check_hook_command(p, f, event, str(h.get("command", "")))

    def check_hook_command(self, p: Plugin, f: Path, event: str, command: str):
        try:
            tokens = shlex.split(command)
        except ValueError as e:
            self.add(ERROR, "hooks.invalid", f, f"{event}: не разобрать команду: {e}")
            return
        for t in tokens:
            if "${CLAUDE_PLUGIN_ROOT}" in t:
                rel = t.split("${CLAUDE_PLUGIN_ROOT}", 1)[1].lstrip("/")
                if ".." in Path(rel).parts:
                    self.add(ERROR, "hooks.path", f, f"{event}: путь выходит за пределы плагина: {t}")
                elif not (p.path / rel).is_file():
                    self.add(ERROR, "hooks.path", f, f"{event}: нет файла {rel}")
            elif t.startswith(("/", "~")) or ".." in Path(t).parts:
                self.add(ERROR, "hooks.path", f,
                         f"{event}: абсолютный или внешний путь {t}; используйте ${{CLAUDE_PLUGIN_ROOT}}")

    # ------------------------------------------------------------------ повышение версии
    def git(self, *args, stdin: bytes = b"") -> subprocess.CompletedProcess:
        env = dict(os.environ, GIT_OPTIONAL_LOCKS="0")  # только чтение: индекс не обновляется
        try:
            return subprocess.run(["git", "-C", str(self.root), *args], input=stdin,
                                  capture_output=True, env=env, timeout=GIT_TIMEOUT)
        except subprocess.TimeoutExpired:
            raise CheckError(f"git {args[0]} не ответил за {GIT_TIMEOUT} с")

    def git_text(self, *args, stdin: bytes = b"") -> str:
        r = self.git(*args, stdin=stdin)
        if r.returncode != 0:
            raise CheckError(f"git {' '.join(args)}: {r.stderr.decode('utf-8', 'replace').strip()}")
        return r.stdout.decode("utf-8")

    def git_version(self, spec: str):
        """(found, version, problem) манифеста из ревизии или индекса."""
        r = self.git("show", spec)
        if r.returncode != 0:
            return False, None, None
        try:
            data = json.loads(r.stdout.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as e:
            return True, None, f"некорректный JSON: {e}"
        if not isinstance(data, dict):
            return True, None, "манифест не является объектом JSON"
        return True, data.get("version"), None

    def check_version_bumps(self):
        """CONTRIBUTING.md §2: изменения Plugin в индексе требуют повышения version.

        Сравнивает индекс с базовой ревизией HEAD. Вне git-репозитория
        проверка не выполняется.
        """
        if shutil.which("git") is None:
            if (self.root / ".git").exists():
                raise CheckError("не найден git: проверить повышение версий нельзя")
            return
        r = self.git("rev-parse", "--is-inside-work-tree")
        if r.returncode != 0 or r.stdout.strip() != b"true":
            return
        has_head = self.git("rev-parse", "--verify", "-q", "HEAD").returncode == 0
        base = "HEAD" if has_head else self.git_text("hash-object", "-t", "tree", "--stdin").strip()
        changed = self.git_text("diff", "--cached", "--name-only", "--no-renames", "--relative",
                                "-z", base).split("\0")
        names = sorted({parts[1] for parts in (Path(p).parts for p in changed if p)
                        if len(parts) >= 3 and parts[0] == "plugins"})
        for name in names:
            plugin_dir = f"plugins/{name}"
            if not self.git_text("ls-files", "--cached", "-z", "--", f"{plugin_dir}/"):
                continue  # плагин удалён целиком
            manifest = f"./{plugin_dir}/.claude-plugin/plugin.json"
            base_v = self.git_version(f"HEAD:{manifest}")[1] if has_head else None
            base_v = base_v if valid_semver(base_v) else None
            base_label = f"{base_v} (HEAD)" if base_v else "нет"
            found, new_v, problem = self.git_version(f":{manifest}")
            where = self.root / plugin_dir
            if not found or problem:
                self.add(ERROR, "version.bump", where,
                         f"плагин {name}: в индексе "
                         f"{'некорректный plugin.json (' + problem + ')' if problem else 'нет plugin.json'}; "
                         f"базовая версия {base_label}, проверяемая — нет")
            elif not valid_semver(new_v):
                self.add(ERROR, "version.bump", where,
                         f"плагин {name}: проверяемая версия {new_v!r} в индексе не semver; "
                         f"базовая версия {base_label}")
            elif base_v and compare_semver(new_v, base_v) <= 0:
                self.add(ERROR, "version.bump", where,
                         f"плагин {name}: версия в индексе {new_v} не выше базовой {base_v} (HEAD); "
                         f"повысьте version в plugin.json в том же наборе изменений")

    # ------------------------------------------------------------------ запуск
    def run(self) -> list[Finding]:
        self.collect()
        self.validate()
        self.check_structure()
        self.check_metadata()
        self.check_docs()
        for p in self.plugins.values():
            self.check_hooks(p)
        self.check_version_bumps()
        unique = sorted(set(self.findings), key=lambda f: (f.path, f.rule, f.message))
        return unique


def run_checks(root: Path, claude: str) -> list[Finding]:
    return Checker(root, claude).run()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Проверка компонентов на соответствие CONTRIBUTING.md")
    ap.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent,
                    help="корень репозитория (по умолчанию — родитель scripts/)")
    ap.add_argument("--claude", default=os.environ.get("CHECK_CLAUDE", "claude"),
                    help="команда claude (по умолчанию $CHECK_CLAUDE или claude)")
    ap.add_argument("--json", action="store_true", help="вывести находки в JSON")
    args = ap.parse_args(argv)
    if not args.root.is_dir():
        print(f"check.py: нет каталога {args.root}", file=sys.stderr)
        return 2
    if shutil.which(args.claude) is None:
        print(f"check.py: не найден claude ({args.claude}); установите Claude Code или укажите --claude",
              file=sys.stderr)
        return 2
    try:
        findings = run_checks(args.root, args.claude)
    except CheckError as e:
        print(f"check.py: {e}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps([asdict(f) for f in findings], ensure_ascii=False, indent=1))
    else:
        for f in findings:
            print(f"{f.level:5} {f.path}: [{f.rule}] {f.message}")
        e = sum(f.level == ERROR for f in findings)
        w = sum(f.level == WARN for f in findings)
        print(f"\nИтого: {e} ошибок, {w} предупреждений")
    return 1 if any(f.level == ERROR for f in findings) else 0


if __name__ == "__main__":
    sys.exit(main())

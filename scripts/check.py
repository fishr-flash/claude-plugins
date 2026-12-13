#!/usr/bin/env python3
"""Проверка компонентов репозитория на соответствие CONTRIBUTING.md.

Запускает штатный валидатор `claude plugin validate --json` (с временным HOME,
без учётных данных) и дополняет его проверками стандартов проекта
(раздел 5.4 CONTRIBUTING.md). Только стандартная библиотека Python 3.10+.

Коды выхода: 0 — ошибок нет, 1 — есть ошибки, 2 — проверку нельзя выполнить.
"""
from __future__ import annotations

import argparse
import ast
import fnmatch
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

NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
SEMVER_RE = re.compile(
    r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
    r"(?:-[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?$")
STATUS_RE = re.compile(r"^Статус:\s*(\S+)\s*$", re.M)
XML_RE = re.compile(r"</?[A-Za-z][^>]*>")
REQUIRE_RE = re.compile(r"^(skill|agent|command|bin|pkg):([A-Za-z0-9._+-]+)$")
REFERENCE_RE = re.compile(r"`([a-z0-9-]+):([a-z0-9-]+)`")
# Хук, влияющий на поведение Claude (CONTRIBUTING, раздел 4): поля вывода или код 2.
BEHAVIOUR_RE = re.compile(r"additionalContext|systemMessage|permissionDecision|[\"']decision[\"']"
                          r"|exit\(\s*2\s*\)|\bexit\s+2\b")
# Обращение к домашнему каталогу пользователя.
HOME_RE = re.compile(r"expanduser\(|Path\.home\(|environ(?:\.get)?\(\s*[\"']HOME|environ\[\s*[\"']HOME"
                     r"|\$\{?HOME\b|[\"']~/")
CLAUDE_DIR_RE = re.compile(r"\.claude\b")
CLAUDE_VERSION_RE = re.compile(r"Claude Code\s+v?\d+\.\d+\.\d+")

STATUSES = ("experimental", "release")
TARGETS = ("claude-code", "claude-ai", "api")
MANIFEST_DIR_ALLOWED = {"plugin.json", "icon.png", "icon.jpg", "icon.jpeg"}
FORBIDDEN = ("*.zip", ".env", ".env.*", "*.log", "CLAUDE.local.md")
FORBIDDEN_PATHS = (".claude/settings.local.json",)

# Разделы технической документации плагина docs/<name>.md (CONTRIBUTING, раздел 4).
SECTIONS_ALWAYS = ("Зависимости", "Тесты")
SECTION_BEHAVIOUR = "Проверка поведения"
SECTIONS_RELEASE = ("Назначение", "Компоненты", "Установка")
# Раздел README плагина: раскрытие поведения, которое Claude Directory ждёт в README.
SECTION_DISCLOSURE = "Поведение и данные"
DOCS_DIR = "docs"

MAX_NAME, MAX_DESCRIPTION, MAX_BODY_LINES = 64, 1024, 500
VALIDATOR_TIMEOUT = 120
DEFAULT_TEST_TIMEOUT = 300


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
    s = re.sub(r"\s+#.*$", "", s)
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


_KEY_RE = re.compile(r"^([A-Za-z0-9_-]+):(?:\s+(.*))?$")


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


def valid_name(name) -> bool:
    return isinstance(name, str) and 0 < len(name) <= MAX_NAME and bool(NAME_RE.match(name))


def valid_semver(version) -> bool:
    return isinstance(version, str) and bool(SEMVER_RE.match(version))


def _split(value: str) -> list[str]:
    return [x.strip() for x in value.split(",") if x.strip()]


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
    status: str
    skills: dict
    agents: dict
    commands: dict
    label: str | None = None
    doc: str | None = None   # техническая документация docs/<name>.md


class Checker:
    def __init__(self, root: Path, claude: str, test_timeout: int):
        self.root = root.resolve()
        self.claude = claude
        self.test_timeout = test_timeout
        self.findings: list[Finding] = []
        self.plugins: dict[str, Plugin] = {}
        self.standalone: dict[str, Component] = {}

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
            m = STATUS_RE.search(readme or "")
            status = m.group(1) if m and m.group(1) in STATUSES else "experimental"
            doc_file = self.doc_path(d.name)
            doc = self.read(doc_file, "docs.missing") if doc_file.is_file() else None
            plugin = Plugin(d.name, d, manifest, readme, status, {}, {}, {},
                            m.group(1) if m else None, doc)
            for s in sorted((d / "skills").glob("*/SKILL.md")):
                plugin.skills[s.parent.name] = self.load_component("skill", s.parent.name, s, plugin)
            for a in sorted((d / "agents").glob("*.md")):
                plugin.agents[a.stem] = self.load_component("agent", a.stem, a, plugin)
            for c in sorted((d / "commands").glob("*.md")):
                plugin.commands[c.stem] = self.load_component("command", c.stem, c, plugin)
            self.plugins[d.name] = plugin
        for s in sorted((self.root / "skills").glob("*/SKILL.md")):
            self.standalone[s.parent.name] = self.load_component("skill", s.parent.name, s, None)

    def doc_path(self, name: str) -> Path:
        return self.root / DOCS_DIR / f"{name}.md"

    def components(self):
        for p in self.plugins.values():
            yield from p.skills.values()
            yield from p.agents.values()
            yield from p.commands.values()
        yield from self.standalone.values()

    def is_copy(self, comp: Component) -> bool:
        """Копия общего skill: в плагине, есть источник с тем же именем и он совпадает."""
        src = self.standalone.get(comp.name)
        return (comp.kind == "skill" and comp.plugin is not None and src is not None
                and _same_tree(src.path.parent, comp.path.parent))

    # ------------------------------------------------------------------ валидатор
    def validate(self):
        for p in self.plugins.values():
            args = ["--profile", "directory"] if p.status == "release" else []
            report = self.run_validator(p.path, args)
            if report is not None:
                self.report_findings(report, p.path, p.path, directory=p.status == "release")
        market = self.root / ".claude-plugin/marketplace.json"
        if market.is_file():
            report = self.run_validator(self.root, [])
            if report is not None:
                self.report_findings(report, market, self.root, skip_plugin_entries=True)
        if self.standalone:
            tmp = Path(tempfile.mkdtemp(prefix="check-skills-"))
            try:
                shutil.copytree(self.root / "skills", tmp / "skills",
                                ignore=shutil.ignore_patterns("__pycache__"))
                report = self.run_validator(tmp, [], label=self.root / "skills")
                if report is not None:
                    self.report_findings(report, self.root / "skills", tmp.resolve(),
                                         map_to=self.root)
            finally:
                shutil.rmtree(tmp, ignore_errors=True)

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

    def report_findings(self, report, label, base: Path, skip_plugin_entries=False, map_to=None,
                        directory=False):
        """Переносит отчёт валидатора в находки.

        Проверки каталога (directory) учитываются только при --profile directory:
        валидатор показывает их и без профиля, но для experimental они не обязательны.
        """
        before = len(self.findings)
        base = Path(base).resolve()

        def where(file):
            if not file:
                return label
            f = Path(file)
            if not f.is_absolute():
                f = base / f
            if map_to is not None:
                try:
                    return map_to / f.resolve().relative_to(base)
                except ValueError:
                    return label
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
        directory = report.get("directory") if directory else None
        if isinstance(directory, dict):
            for f in directory.get("findings") or []:
                level = ERROR if f.get("blocking") or f.get("severity") == "error" else WARN
                self.add(level, "validator.directory", label,
                         f"{f.get('code', '')}: {f.get('message', '')}")
        new_errors = any(f.level == ERROR for f in self.findings[before:])
        if report.get("success") is False and not new_errors:
            reason = (directory or {}).get("failure") if isinstance(directory, dict) else None
            self.add(ERROR, "validator.failed", label, reason or "валидатор сообщил о неудаче")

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
            if not valid_name(p.name):
                self.add(ERROR, "name.format", p.path, f"имя папки {p.name!r} не kebab-case")
            m = p.manifest or {}
            if p.manifest is not None and m.get("name") != p.name:
                self.add(ERROR, "name.mismatch", p.path,
                         f"name в plugin.json ({m.get('name')!r}) не совпадает с папкой {p.name!r}")
            mdir = p.path / ".claude-plugin"
            for f in sorted(mdir.iterdir()) if mdir.is_dir() else []:
                if f.name not in MANIFEST_DIR_ALLOWED:
                    self.add(ERROR, "plugin.manifest-dir", f,
                             "в .claude-plugin/ допустимы только plugin.json и иконка")
            entry = entries.get(p.name)
            src = str((entry or {}).get("source", "")).rstrip("/")
            if market is not None and (entry is None or src not in (f"./plugins/{p.name}", f"plugins/{p.name}")):
                self.add(ERROR, "marketplace.missing", p.path,
                         f"плагин не зарегистрирован в marketplace.json с source ./plugins/{p.name}")
            desc = m.get("description")
            if entry is not None and p.manifest is not None and entry.get("description") != desc:
                self.add(ERROR, "marketplace.description", p.path,
                         "описание в marketplace.json не совпадает с plugin.json")
            if p.status == "experimental" and isinstance(desc, str) and not desc.startswith("Experimental:"):
                self.add(ERROR, "marketplace.experimental-prefix", p.path,
                         "описание experimental-плагина должно начинаться с 'Experimental:'")
        for c in self.components():
            if c.fields is None:
                continue
            target = c.path.parent if c.kind == "skill" else c.path
            if not valid_name(c.name):
                self.add(ERROR, "name.format", target,
                         f"имя {c.name!r}: 1–{MAX_NAME} символов, a-z, 0-9 и одиночные дефисы")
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
            if p.readme is not None and p.label is None:
                self.add(ERROR, "status.missing", p.path, "в README нет строки 'Статус: experimental|release'")
            elif p.label is not None and p.label not in STATUSES:
                self.add(ERROR, "status.missing", p.path, f"неизвестный статус {p.label!r}")
            if valid_semver(v) and p.label in STATUSES:
                major = int(v.split(".")[0])
                if (major == 0) != (p.label == "experimental"):
                    self.add(ERROR, "status.mismatch", p.path,
                             f"версия {v} не соответствует статусу {p.label}")
        seen: dict[str, list[Component]] = {}
        for c in self.components():
            if c.fields is None:
                continue
            d = c.fields.get("description")
            if d is None or (isinstance(d, str) and not d.strip()):
                self.add(ERROR, "description.missing", c.path, "нет description")
            elif not isinstance(d, str):
                self.add(ERROR, "description.missing", c.path, "description должен быть строкой")
            else:
                if c.kind == "skill" and len(d) > MAX_DESCRIPTION:
                    self.add(ERROR, "description.length", c.path,
                             f"description длиннее {MAX_DESCRIPTION} символов ({len(d)})")
                if c.kind == "skill" and XML_RE.search(d):
                    self.add(ERROR, "description.xml", c.path, "description содержит XML-теги")
                if not self.is_copy(c):
                    seen.setdefault(" ".join(d.lower().split()), []).append(c)
            if c.kind == "skill":
                self.check_skill_metadata(c)
                lines = c.body.strip("\n").count("\n") + 1 if c.body.strip() else 0
                if lines > MAX_BODY_LINES:
                    self.add(WARN, "skill.body-length", c.path,
                             f"тело SKILL.md — {lines} строк, ориентир до {MAX_BODY_LINES}")
        for group in seen.values():
            if len(group) > 1:
                others = ", ".join(self.rel(g.path) for g in group)
                for g in group:
                    self.add(ERROR, "description.duplicate", g.path, f"одинаковые description: {others}")

    def check_skill_metadata(self, c: Component):
        md = c.fields.get("metadata")
        standalone = c.plugin is None
        if md is None:
            md = {}
        elif not isinstance(md, dict):
            self.add(ERROR, "metadata.type", c.path, "metadata должен быть отображением ключ → строка")
            md = {}
        for k, v in md.items():
            if not isinstance(v, str):
                self.add(ERROR, "metadata.type", c.path,
                         f"metadata.{k}: значения metadata — только строки (получено {type(v).__name__})")
        if not standalone and not self.is_copy(c):
            for k in ("status", "targets"):
                if k in md:
                    self.add(ERROR, "metadata.key", c.path,
                             f"metadata.{k} задаётся только у skills из skills/; статус равен статусу плагина")
        if standalone:
            status = md.get("status")
            if status is None:
                self.add(ERROR, "status.missing", c.path, "нет metadata.status")
            elif isinstance(status, str) and status not in STATUSES:
                self.add(ERROR, "metadata.value", c.path, f"metadata.status: {status!r} не из {STATUSES}")
            targets = md.get("targets")
            if targets is None:
                self.add(ERROR, "targets.missing", c.path, "нет metadata.targets")
            elif isinstance(targets, str):
                vals = _split(targets)
                bad = [t for t in vals if t not in TARGETS]
                if not vals or bad:
                    self.add(ERROR, "metadata.value", c.path,
                             f"metadata.targets: недопустимо {bad or targets!r}; допустимо {TARGETS}")
        req = md.get("requires")
        if isinstance(req, str):
            for item in _split(req):
                if not REQUIRE_RE.match(item):
                    self.add(ERROR, "metadata.value", c.path,
                             f"metadata.requires: {item!r} не в формате <skill|agent|command|bin|pkg>:<имя>")

    def requires(self, c: Component):
        md = (c.fields or {}).get("metadata")
        req = md.get("requires") if isinstance(md, dict) else None
        out = set()
        for item in _split(req) if isinstance(req, str) else []:
            m = REQUIRE_RE.match(item)
            if m:
                out.add((m.group(1), m.group(2)))
        return out

    def targets(self, c: Component):
        md = (c.fields or {}).get("metadata")
        t = md.get("targets") if isinstance(md, dict) else None
        return {x for x in _split(t) if x in TARGETS} if isinstance(t, str) else set()

    # ------------------------------------------------------------------ документация
    def check_docs(self):
        """README плагина — сопроводительный документ, подробности — в docs/<name>.md."""
        for p in self.plugins.values():
            need = list(SECTIONS_ALWAYS)
            readme_need = []
            affects = any(BEHAVIOUR_RE.search(self.read_quiet(f)) for f in self.hook_targets(p))
            home = any(HOME_RE.search(self.read_quiet(f)) for f in self.script_files(p))
            if p.skills or p.agents or p.commands or affects:
                need.append(SECTION_BEHAVIOUR)
            if affects or home:
                readme_need.append(SECTION_DISCLOSURE)
            if p.status == "release":
                need += SECTIONS_RELEASE
                if (p.path / "hooks/hooks.json").exists() or (p.path / "scripts").is_dir():
                    readme_need.append(SECTION_DISCLOSURE)
            need = list(dict.fromkeys(need))
            readme_need = list(dict.fromkeys(readme_need))
            doc_file = self.doc_path(p.name)
            if p.doc is None:
                self.add(ERROR, "docs.missing", p.path,
                         f"нет технической документации {self.rel(doc_file)}; нужны разделы: "
                         + ", ".join(f"'## {x}'" for x in need))
            else:
                self.require_sections(p.doc, need, doc_file, "docs.section")
            if p.readme is None:
                extra = ("; нужны разделы: " + ", ".join(f"'## {x}'" for x in readme_need)
                         if readme_need else "")
                self.add(ERROR, "readme.missing", p.path,
                         "нет README.md плагина с меткой статуса и кратким описанием" + extra)
                self.add(ERROR, "status.missing", p.path, "нет README.md с меткой статуса")
                continue
            self.require_sections(p.readme, readme_need, p.path / "README.md", "readme.section")

    def require_sections(self, text: str, need, path: Path, rule: str):
        headings = {h.strip() for h in re.findall(r"^##\s+(.+?)\s*$", text, re.M)}
        for x in need:
            if x not in headings:
                self.add(ERROR, rule, path, f"нет раздела '## {x}'")

    def read_quiet(self, path: Path) -> str:
        """Текст файла для эвристик; ошибки чтения сообщают другие проверки."""
        try:
            return path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return ""

    def script_files(self, p: Plugin) -> list[Path]:
        """Скрипты плагина: всё в scripts/ и файлы, которые вызывают хуки."""
        files = {f for f in (p.path / "scripts").rglob("*")
                 if f.is_file() and "__pycache__" not in f.parts and f.suffix != ".pyc"}
        return sorted(files | set(self.hook_targets(p)))

    def hook_targets(self, p: Plugin) -> list[Path]:
        """Существующие файлы, вызываемые из hooks.json через ${CLAUDE_PLUGIN_ROOT}."""
        try:
            data = json.loads((p.path / "hooks/hooks.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        out = []
        hooks = data.get("hooks") if isinstance(data, dict) else None
        for groups in hooks.values() if isinstance(hooks, dict) else []:
            for group in groups if isinstance(groups, list) else []:
                for h in (group.get("hooks") or []) if isinstance(group, dict) else []:
                    if not (isinstance(h, dict) and h.get("type") == "command"):
                        continue
                    try:
                        tokens = shlex.split(str(h.get("command", "")))
                    except ValueError:
                        continue
                    for t in tokens:
                        if "${CLAUDE_PLUGIN_ROOT}" in t:
                            rel = t.split("${CLAUDE_PLUGIN_ROOT}", 1)[1].lstrip("/")
                            f = p.path / rel
                            if ".." not in Path(rel).parts and f.is_file():
                                out.append(f)
        return sorted(set(out))

    def check_claude_internals(self, p: Plugin):
        """Чтение ~/.claude/ — зависимость с версией Claude Code (раздел 3)."""
        users = [f for f in self.script_files(p)
                 if HOME_RE.search(t := self.read_quiet(f)) and CLAUDE_DIR_RE.search(t)]
        if users and not CLAUDE_VERSION_RE.search(self.doc_section(p, "Зависимости")):
            names = ", ".join(self.rel(f) for f in users)
            self.add(ERROR, "deps.claude-internal", p.path,
                     f"скрипты используют ~/.claude/ ({names}), но в {self.rel(self.doc_path(p.name))} "
                     "'## Зависимости' нет версии 'Claude Code X.Y.Z', на которой это проверено")

    def doc_section(self, p: Plugin, title: str) -> str:
        """Текст раздела технической документации плагина docs/<name>.md."""
        m = re.search(rf"^##\s+{re.escape(title)}\s*$(.*?)(?=^##\s|\Z)", p.doc or "", re.M | re.S)
        return m.group(1) if m else ""

    # ------------------------------------------------------------------ зависимости
    def check_dependencies(self):
        for c in self.components():
            if c.kind == "skill" and c.fields is not None:
                self.check_skill_requires(c)
        for name, src in self.standalone.items():
            for p in self.plugins.values():
                copy = p.skills.get(name)
                if copy is not None and not _same_tree(src.path.parent, copy.path.parent):
                    self.add(ERROR, "copy.differs", copy.path.parent,
                             f"копия общего skill не совпадает с источником skills/{name}")
        for p in self.plugins.values():
            self.check_hooks(p)
            self.check_python(p.path, plugin=p)
            self.check_claude_internals(p)
        for c in self.standalone.values():
            self.check_python(c.path.parent, skill=c)

    def check_skill_requires(self, c: Component):
        reqs = self.requires(c)
        if c.plugin is not None and not self.is_copy(c):
            holders = [c.plugin]
        elif c.plugin is not None:
            return  # копия проверяется через источник
        else:
            holders = [p for p in self.plugins.values() if c.name in p.skills]
        tg = self.targets(c)
        for kind, name in sorted(reqs):
            if kind in ("bin", "pkg"):
                continue
            if kind == "skill" and c.plugin is None:
                dep = self.standalone.get(name)
                if dep is None:
                    self.add(ERROR, "requires.unresolved", c.path, f"skill:{name} нет в skills/")
                elif not tg <= self.targets(dep):
                    self.add(ERROR, "requires.target", c.path,
                             f"skill:{name} не распространяется во все targets ({', '.join(sorted(tg))})")
                continue
            if c.plugin is None and tg - {"claude-code"}:
                self.add(ERROR, "requires.target", c.path,
                         f"{kind}:{name} доступен только в claude-code, а targets: {', '.join(sorted(tg))}")
            if not holders:
                self.add(ERROR, "requires.unresolved", c.path,
                         f"{kind}:{name}: нет плагина с копией skill, где была бы эта зависимость")
            for p in holders:
                store = {"skill": p.skills, "agent": p.agents, "command": p.commands}[kind]
                if name not in store:
                    self.add(ERROR, "requires.unresolved", c.path,
                             f"{kind}:{name} нет в плагине {p.name}")
        index = {}
        for p in self.plugins.values():
            for kind, store in (("agent", p.agents), ("skill", p.skills), ("command", p.commands)):
                for n in store:
                    index.setdefault((p.name, n), set()).add(kind)
        for prefix, n in sorted(set(REFERENCE_RE.findall(c.body))):
            kinds = index.get((prefix, n))
            if not kinds:
                continue
            if c.plugin is not None and prefix != c.plugin.name:
                self.add(ERROR, "requires.cross-plugin", c.path,
                         f"ссылка на компонент другого плагина `{prefix}:{n}`")
            elif not any((k, n) in reqs for k in kinds):
                self.add(ERROR, "requires.undeclared", c.path,
                         f"ссылка `{prefix}:{n}` не объявлена в metadata.requires "
                         f"({' или '.join(f'{k}:{n}' for k in sorted(kinds))})")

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
        scripts, bad_path = [], False
        for t in tokens:
            if "${CLAUDE_PLUGIN_ROOT}" in t:
                rel = t.split("${CLAUDE_PLUGIN_ROOT}", 1)[1].lstrip("/")
                if ".." in Path(rel).parts:
                    self.add(ERROR, "hooks.path", f, f"{event}: путь выходит за пределы плагина: {t}")
                    bad_path = True
                elif not (p.path / rel).is_file():
                    self.add(ERROR, "hooks.path", f, f"{event}: нет файла {rel}")
                    bad_path = True
                else:
                    scripts.append(rel)
            elif t.startswith(("/", "~")) or ".." in Path(t).parts:
                self.add(ERROR, "hooks.path", f,
                         f"{event}: абсолютный или внешний путь {t}; используйте ${{CLAUDE_PLUGIN_ROOT}}")
                bad_path = True
        if not scripts and not bad_path:
            self.add(ERROR, "hooks.inline", f,
                     f"{event}: обработчик должен быть скриптом плагина через ${{CLAUDE_PLUGIN_ROOT}}: {command}")
        if tokens and re.match(r"^python[0-9.]*$", Path(tokens[0]).name):
            options = []
            for t in tokens[1:]:
                if not t.startswith("-"):
                    break
                options.append(t)
            if "-I" not in options:
                self.add(ERROR, "hooks.python-isolated", f, f"{event}: Python запускается без -I")

    def check_python(self, base: Path, plugin: Plugin | None = None, skill: Component | None = None):
        files = [f for f in sorted(base.rglob("*.py"))
                 if "tests" not in f.relative_to(base).parts and "__pycache__" not in f.parts]
        if not files:
            return
        packages: dict[str, Path] = {}
        for f in files:
            text = self.read(f, "script.invalid")
            if text is None:
                continue
            try:
                tree = ast.parse(text, filename=str(f))
            except SyntaxError as e:
                self.add(ERROR, "script.invalid", f, f"синтаксическая ошибка: {e.msg} (строка {e.lineno})")
                continue
            local = {x.stem for x in f.parent.iterdir()} | {x.name for x in f.parent.iterdir() if x.is_dir()}
            for node in ast.walk(tree):
                names = []
                if isinstance(node, ast.Import):
                    names = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom) and not node.level and node.module:
                    names = [node.module]
                for n in names:
                    top = n.split(".")[0]
                    if top not in sys.stdlib_module_names and top not in local and top != "__future__":
                        packages.setdefault(top, f)
        if plugin is not None:
            section = self.doc_section(plugin, "Зависимости")
            where = f"{self.rel(self.doc_path(plugin.name))} '## Зависимости'"
            if plugin.doc is not None and not re.search(r"python", section, re.I):
                self.add(ERROR, "deps.undeclared", plugin.path,
                         f"в {where} не указан Python, хотя в плагине есть Python-скрипты")
            for pkg, f in sorted(packages.items()):
                if plugin.doc is not None and not re.search(rf"\b{re.escape(pkg)}\b", section):
                    self.add(ERROR, "deps.undeclared", plugin.path,
                             f"пакет {pkg} ({self.rel(f)}) не указан в {where}")
        elif skill is not None and skill.fields is not None:
            reqs = self.requires(skill)
            if not any(k == "bin" and re.match(r"^python", n) for k, n in reqs):
                self.add(ERROR, "deps.undeclared", skill.path,
                         "есть Python-скрипты, но в metadata.requires нет bin:python3")
            for pkg, f in sorted(packages.items()):
                if ("pkg", pkg) not in reqs:
                    self.add(ERROR, "deps.undeclared", skill.path,
                             f"пакет {pkg} ({self.rel(f)}) не объявлен как pkg:{pkg}")

    # ------------------------------------------------------------------ тесты
    def check_tests(self):
        units = [(p.path, p.path) for p in self.plugins.values()]
        units += [(c.path.parent, c.path) for c in self.standalone.values()]
        for base, label in units:
            scripts_dir = base / "scripts"
            tests_dir = base / "tests"
            test_text = ""
            test_files = []
            if tests_dir.is_dir():
                for t in sorted(tests_dir.rglob("*")):
                    if t.is_file() and "__pycache__" not in t.parts:
                        test_text += (self.read(t, "tests.missing") or "") + "\n"
                        if t.suffix == ".py" and t.name.startswith("test"):
                            test_files.append(t)
            if scripts_dir.is_dir():
                for s in sorted(scripts_dir.rglob("*")):
                    if s.is_file() and "__pycache__" not in s.parts and s.suffix != ".pyc":
                        if s.name not in test_text:
                            self.add(ERROR, "tests.missing", s,
                                     f"нет теста в tests/, упоминающего {s.name}")
            if test_files:
                self.run_unit_tests(base, label)

    def run_unit_tests(self, base: Path, label: Path):
        home = tempfile.mkdtemp(prefix="check-test-home-")
        env = dict(os.environ, HOME=home, PYTHONDONTWRITEBYTECODE="1")
        try:
            r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"],
                               cwd=base, capture_output=True, text=True, env=env,
                               timeout=self.test_timeout)
        except subprocess.TimeoutExpired:
            self.add(ERROR, "tests.failed", label,
                     f"timeout: тесты не завершились за {self.test_timeout} с")
            return
        finally:
            shutil.rmtree(home, ignore_errors=True)
        if r.returncode != 0:
            tail = "\n".join((r.stderr or r.stdout).strip().splitlines()[-15:])
            self.add(ERROR, "tests.failed", label, f"модульные тесты не прошли (код {r.returncode}):\n{tail}")

    # ------------------------------------------------------------------ запреты и release
    def check_forbidden(self):
        files = None
        if shutil.which("git"):
            r = subprocess.run(["git", "-C", str(self.root), "ls-files", "-co", "--exclude-standard", "-z"],
                               capture_output=True, text=True)
            top = subprocess.run(["git", "-C", str(self.root), "rev-parse", "--show-toplevel"],
                                 capture_output=True, text=True)
            if r.returncode == 0 and top.returncode == 0 and Path(top.stdout.strip()).resolve() == self.root:
                files = [x for x in r.stdout.split("\0") if x]
        if files is None:
            files = [p.relative_to(self.root).as_posix() for p in self.root.rglob("*")
                     if p.is_file() and ".git" not in p.relative_to(self.root).parts]
        for rel in sorted(files):
            name = rel.rsplit("/", 1)[-1]
            if any(fnmatch.fnmatch(name, pat) for pat in FORBIDDEN) or \
                    any(rel == fp or rel.endswith("/" + fp) for fp in FORBIDDEN_PATHS):
                self.add(ERROR, "forbidden.file", self.root / rel, "файл не должен попадать в репозиторий")

    def check_release(self):
        for p in self.plugins.values():
            if p.status != "release" or p.manifest is None:
                continue
            if not p.manifest.get("author"):
                self.add(ERROR, "release.author", p.path, "для release нужен author в plugin.json")
            net = p.manifest.get("network")
            if not (isinstance(net, dict) and isinstance(net.get("hosts"), list)):
                self.add(ERROR, "release.network", p.path,
                         "для release нужен network.hosts в plugin.json (пустой список, если сети нет)")

    # ------------------------------------------------------------------ запуск
    def run(self) -> list[Finding]:
        self.collect()
        self.validate()
        self.check_structure()
        self.check_metadata()
        self.check_docs()
        self.check_dependencies()
        self.check_tests()
        self.check_forbidden()
        self.check_release()
        unique = sorted(set(self.findings), key=lambda f: (f.path, f.rule, f.message))
        return unique


def _same_tree(a: Path, b: Path) -> bool:
    def listing(d):
        return {p.relative_to(d).as_posix(): p for p in d.rglob("*")
                if p.is_file() and "__pycache__" not in p.parts}
    la, lb = listing(a), listing(b)
    return la.keys() == lb.keys() and all(la[k].read_bytes() == lb[k].read_bytes() for k in la)


def run_checks(root: Path, claude: str, test_timeout: int = DEFAULT_TEST_TIMEOUT) -> list[Finding]:
    return Checker(root, claude, test_timeout).run()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Проверка компонентов на соответствие CONTRIBUTING.md")
    ap.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent,
                    help="корень репозитория (по умолчанию — родитель scripts/)")
    ap.add_argument("--claude", default=os.environ.get("CHECK_CLAUDE", "claude"),
                    help="команда claude (по умолчанию $CHECK_CLAUDE или claude)")
    ap.add_argument("--json", action="store_true", help="вывести находки в JSON")
    ap.add_argument("--test-timeout", type=int, default=DEFAULT_TEST_TIMEOUT,
                    help="таймаут модульных тестов одного компонента, с")
    args = ap.parse_args(argv)
    if not args.root.is_dir():
        print(f"check.py: нет каталога {args.root}", file=sys.stderr)
        return 2
    if shutil.which(args.claude) is None:
        print(f"check.py: не найден claude ({args.claude}); установите Claude Code или укажите --claude",
              file=sys.stderr)
        return 2
    try:
        findings = run_checks(args.root, args.claude, args.test_timeout)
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

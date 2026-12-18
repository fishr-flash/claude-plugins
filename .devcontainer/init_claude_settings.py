#!/usr/bin/env python3
"""Отключает синхронизацию плагинов claude.ai в `.claude/settings.local.json`.

Правило описано в docs/development-environment.md, подраздел «Claude Code»:
  - файла нет — он создаётся с параметром `"syncClaudeAiPlugins": false`;
  - файл есть, параметра нет — параметр добавляется, остальное сохраняется;
  - параметр задан — файл не изменяется.

Использование: init_claude_settings.py [путь]
Путь по умолчанию — `.claude/settings.local.json` в текущем каталоге.
Только стандартная библиотека.
"""
import json
import sys
from pathlib import Path

KEY = "syncClaudeAiPlugins"
DEFAULT_PATH = Path(".claude") / "settings.local.json"


class SettingsError(Exception):
    """Файл настроек нельзя безопасно изменить."""


def _write(path, settings):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(settings, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")


def ensure_sync_disabled(path):
    """Приводит файл к правилу выше; возвращает created, added или kept."""
    path = Path(path)
    if not path.exists():
        _write(path, {KEY: False})
        return "created"
    try:
        settings = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise SettingsError(f"{path}: не удалось прочитать JSON: {error}") from error
    if not isinstance(settings, dict):
        raise SettingsError(f"{path}: ожидается JSON-объект")
    if KEY in settings:
        return "kept"
    settings[KEY] = False
    _write(path, settings)
    return "added"


def main(argv):
    path = Path(argv[0]) if argv else DEFAULT_PATH
    try:
        action = ensure_sync_disabled(path)
    except SettingsError as error:
        print(f"Ошибка: {error}", file=sys.stderr)
        return 1
    print(f"{path}: {action}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

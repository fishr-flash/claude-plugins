# CLAUDE.md

Monorepo пользовательских расширений Claude и маркетплейс плагинов Claude Code.
Обзор и команды — в README.md.

## Раскладка

- `plugins/<name>/` — один плагин = одна независимая единица распространения.
  Манифест: `plugins/<name>/.claude-plugin/plugin.json`.
  Компоненты в корне плагина (не внутри `.claude-plugin/`): `skills/`, `agents/`,
  `commands/`, `hooks/hooks.json`, `scripts/`, `tests/`.
- `skills/<name>/SKILL.md` — самостоятельные Agent Skills вне плагинов.
- `scripts/` — служебные скрипты уровня репозитория.
- `.claude-plugin/marketplace.json` — каталог; каждый плагин в `plugins/` должен быть
  в нём зарегистрирован (`"source": "./plugins/<name>"`). Имя маркетплейса —
  `fishr-flash-plugins` (имя `claude-plugins` зарезервировано Anthropic, валидатор его отклоняет).

## Соглашения

- Имена плагинов, skills и агентов — kebab-case; имя папки совпадает с `name` в манифесте
  или frontmatter.
- `SKILL.md` и агенты начинаются с YAML-frontmatter с `name` и `description`;
  `description` объясняет, что делает компонент и когда его применять.
- Пути внутри плагина (хуки, скрипты) — через `${CLAUDE_PLUGIN_ROOT}`, без абсолютных путей.
- Плагины не зависят друг от друга по файлам; общий код копируется, а не импортируется
  через `../`.
- Версия плагина — semver в `plugin.json`; повышайте её при каждом изменении
  поведения, релизный тег — `claude plugin tag` (`<name>--v<version>`).
- Тесты плагина лежат в `plugins/<name>/tests/` и запускаются из корня плагина.
- Не коммитить: ZIP-архивы, `.env`, `.claude/settings.local.json`.

## Проверка перед коммитом

```bash
claude plugin validate ./plugins/<name>
claude plugin validate .
```

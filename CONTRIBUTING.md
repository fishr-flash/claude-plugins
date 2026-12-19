# CONTRIBUTING

Правила разработки компонентов репозитория: Plugins Claude Code и входящих в них
Skills, Subagents, команд и hooks. Обзор и установка — в [README.md](README.md),
правила для агентов — в [AGENTS.md](AGENTS.md).

Компоненты устанавливаются в Claude Code из маркетплейса этого репозитория.
Окружение разработки — Dev Container: [docs/development-environment.md](docs/development-environment.md).

## 1. Структура

- Один Plugin — одна папка `plugins/<name>/`. Манифест —
  `plugins/<name>/.claude-plugin/plugin.json` с полями `name`, `version` (semver),
  `description` и `author` (объект с непустым `name`).
- Компоненты лежат в корне Plugin: `skills/<skill>/SKILL.md`, `agents/<agent>.md`,
  `commands/<cmd>.md`, `hooks/hooks.json`, `scripts/`, `tests/`.
- Skills существуют только в составе Plugins.
- `SKILL.md`, файлы Subagents и команд начинаются с YAML-frontmatter с `name`
  и `description`. Имя папки Skill (для Subagents и команд — имя файла без `.md`)
  совпадает с `name`.

## 2. Маркетплейс и версии

- Каждый Plugin записан в `.claude-plugin/marketplace.json`
  с `"source": "./plugins/<name>"`.
- Любое изменение файлов Plugin сопровождается повышением `version` в `plugin.json`
  в том же коммите: без этого Claude Code не обновит установленный Plugin.
- Состояние Plugin определяется его версией: `0.y.z` — в разработке (может
  содержать заглушки или незавершённые инструкции), от `1.0.0` — выпущен в работу.
  Выпуск — повышение версии до `1.0.0`. Отдельный статус в README, `description`
  и исполняемых промптах не указывается.
- Plugin самодостаточен: при установке копируется только его папка. Пути внутри
  Plugin — через `${CLAUDE_PLUGIN_ROOT}`, без абсолютных путей и `..`.

## 3. Документация

README Plugin и каждого Skill обязателен; его назначение и связь с технической
документацией — в [«Обязательные документы»](docs/documentation.md#обязательные-документы).

## 4. Тесты

- **Код.** Каждый скрипт Plugin покрыт юнит-тестами в `plugins/<name>/tests/`.
  Запуск из корня Plugin: `python3 -m unittest discover -s tests`. Тесты не трогают
  реальный `~` и не оставляют файлов в репозитории.
- **Хуки.** Обработчик хука — файл скрипта, вызываемый из `hooks.json`
  через `${CLAUDE_PLUGIN_ROOT}/…`, чтобы его можно было протестировать.
- **Структура.** `scripts/check.py` проверяет требования разделов 1–3: запускает
  штатный валидатор `claude plugin validate` и дополняет его тем, что валидатор
  не проверяет. Тесты самого `check.py` — в `scripts/tests/`.

Перед коммитом:

```bash
python3 scripts/check.py                        
python3 -m unittest discover -s scripts/tests   
```

## 5. Статический анализ кода

Для статического анализа исходного кода используется SonarQube Cloud. Анализ
выполняется сервисом автоматически после публикации изменений в GitHub.

Результаты анализа рассматривает владелец проекта, который определяет
необходимость устранения выявленных замечаний.

Анализ SonarQube не входит в критерии выполнения задач агентами. Интеграция
с агентами и GitHub Actions не предусматривается.

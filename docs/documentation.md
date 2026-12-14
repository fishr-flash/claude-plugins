# Техническая документация проекта

Что представляет собой проект, какую задачу он решает и каким образом, описано
в [README проекта](../README.md).

## Архитектура проекта

Проект состоит из следующих частей:

| Часть | Расположение | Роль |
| --- | --- | --- |
| Маркетплейс | `.claude-plugin/marketplace.json` | Каталог Plugins репозитория для установки в Claude Code. |
| Plugins | `plugins/<name>/` | Независимые компоненты; каждый Plugin версионируется и устанавливается отдельно. |
| Самостоятельные Skills | `skills/<name>/` | Skills, используемые отдельно от Plugins или включаемые в несколько Plugins. |
| Инструменты репозитория | `scripts/` | Проверка компонентов на соответствие правилам разработки. |
| Документация | `docs/` | Проектная и техническая документация; см. [регламент](project-organization.md#организация-документации). |

Структуру каталогов, размещение, состав и требования к компонентам определяет
[CONTRIBUTING.md](../CONTRIBUTING.md#4-общие-требования-experimental-и-release).
Размещение технической документации — по разделу
[«Структура технической документации»](project-organization.md#структура-технической-документации)
регламента.

## Plugins

| Plugin | README | Техническая документация |
| --- | --- | --- |
| `repo-worker` | [README](../plugins/repo-worker/README.md) | [plugins/repo-worker/](plugins/repo-worker/architecture.md) |

## Skills

Самостоятельных Skills в `skills/` сейчас нет.

Skills в составе Plugins:

| Skill | Plugin | README | Техническая документация |
| --- | --- | --- | --- |
| `repo-worker` | `repo-worker` | [README](../plugins/repo-worker/skills/repo-worker/README.md) | [поведение](plugins/repo-worker/skills/repo-worker/behavior.md) |

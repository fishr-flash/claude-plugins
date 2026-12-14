# Техническая документация проекта

Что представляет собой проект, какую задачу он решает и каким образом, описано
в [README проекта](../README.md).

## Архитектура проекта

Проект состоит из следующих частей:

| Часть | Расположение | Роль |
| --- | --- | --- |
| Маркетплейс | `.claude-plugin/marketplace.json` | Каталог плагинов репозитория для установки в Claude Code. |
| Plugins | `plugins/<name>/` | Независимые единицы распространения; каждый плагин версионируется и устанавливается отдельно. |
| Самостоятельные Agent Skills | `skills/<name>/` | Skills, распространяемые отдельно от плагинов или включаемые в несколько плагинов. |
| Инструменты репозитория | `scripts/` | Проверка компонентов на соответствие правилам разработки. |
| Документация | `docs/` | Проектная и техническая документация; см. [регламент](project-organization.md#организация-документации). |

Структуру каталогов, размещение, состав и требования к компонентам определяет
[CONTRIBUTING.md](../CONTRIBUTING.md#4-общие-требования-experimental-и-release).
Техническая документация отдельного плагина — по
[CONTRIBUTING.md, «Документация плагина»](../CONTRIBUTING.md#документация-плагина).

## Plugins

| Plugin | README | Документация |
| --- | --- | --- |
| Repo Worker (`repo-worker`) | [README](../plugins/repo-worker/README.md) | [repo-worker.md](repo-worker.md) |

## Skills

Самостоятельных Agent Skills в `skills/` сейчас нет.

Skills в составе плагинов:

| Skill | Plugin | README | Документация |
| --- | --- | --- | --- |
| `repo-worker` | `repo-worker` | [README](../plugins/repo-worker/skills/repo-worker/README.md) | [repo-worker.md](repo-worker.md#skill-repo-worker) |

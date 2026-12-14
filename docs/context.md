# Индекс документации

Точка входа в проектную документацию репозитория.

## Организация проекта

- [Организация проектной деятельности](project-organization.md)
  - [Распределение ответственности](project-organization.md#распределение-ответственности)
  - [Распространение компонентов](project-organization.md#распространение-компонентов)
  - [Организация документации](project-organization.md#организация-документации)
    - [Техническая документация](project-organization.md#техническая-документация)
    - [Структура технической документации](project-organization.md#структура-технической-документации)
    - [Обязательные документы](project-organization.md#обязательные-документы)
  - [Формирование поставленной задачи](project-organization.md#формирование-поставленной-задачи)
  - [Исполнение задачи](project-organization.md#исполнение-задачи)
- [Регламент SSOT](ssot.md)
  - [Область применения](ssot.md#7-область-применения)
- [Словарь терминов](glossary.md)

## README

- [claude-plugins](../README.md) — проект
- [repo-worker](../plugins/repo-worker/README.md) — Plugin
  - [repo-worker](../plugins/repo-worker/skills/repo-worker/README.md) — Skill
- [tdd-workflow](../.claude/skills/tdd-workflow/README.md) — Skill внутреннего
  инструмента разработки

## Техническая документация

- [Техническая документация проекта](documentation.md)
  - [Архитектура проекта](documentation.md#архитектура-проекта)
  - [Plugins](documentation.md#plugins)
  - [Skills](documentation.md#skills)
- Plugin `repo-worker`
  - [Архитектура](plugins/repo-worker/architecture.md)
  - [Функциональность](plugins/repo-worker/functionality.md)
  - [Ограничения](plugins/repo-worker/limitations.md)
  - [Зависимости](plugins/repo-worker/dependencies.md)
  - [Тесты](plugins/repo-worker/testing.md)
  - [Проверка поведения](plugins/repo-worker/behavior-checks.md)
  - Skill `repo-worker`
    - [Поведение](plugins/repo-worker/skills/repo-worker/behavior.md)
  - Subagent `repo-own-agent`
    - [Поведение](plugins/repo-worker/agents/repo-own-agent/behavior.md)
  - Subagent `repo-external-agent`
    - [Поведение](plugins/repo-worker/agents/repo-external-agent/behavior.md)

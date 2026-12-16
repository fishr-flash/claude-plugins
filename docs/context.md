# Индекс документации

Точка входа в проектную документацию репозитория.

## Организация проекта

- [Регламент SSOT](ssot.md)
  - [Назначение и область применения](ssot.md#1-назначение-и-область-применения)
  - [Единый источник](ssot.md#3-единый-источник)
  - [Документация и программная реализация](ssot.md#7-документация-и-программная-реализация)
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
  - [Распространение компонентов](documentation.md#распространение-компонентов)
  - [Организация документации](documentation.md#организация-документации)
    - [Адресаты документации](documentation.md#адресаты-документации)
    - [Техническая документация](documentation.md#техническая-документация)
    - [Структура технической документации](documentation.md#структура-технической-документации)
    - [Обязательные документы](documentation.md#обязательные-документы)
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

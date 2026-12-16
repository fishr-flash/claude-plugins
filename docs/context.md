# Индекс документации

Точка входа в проектную документацию репозитория.

## Организация проекта

- [Архитектура проекта](architecture.md)
- [Распространение компонентов](distribution.md)
- [Организация документации](documentation.md)
  - [Адресаты документации](documentation.md#адресаты-документации)
  - [Техническая документация](documentation.md#техническая-документация)
  - [Структура технической документации](documentation.md#структура-технической-документации)
  - [Обязательные документы](documentation.md#обязательные-документы)
- [Регламент SSOT](ssot.md)
  - [Назначение и область применения](ssot.md#1-назначение-и-область-применения)
  - [Единый источник](ssot.md#3-единый-источник)
  - [Документация и программная реализация](ssot.md#7-документация-и-программная-реализация)
- [Словарь терминов](glossary.md)

## Компоненты

- Plugin [repo-worker](../plugins/repo-worker/README.md)
  - [Архитектура](plugins/repo-worker/architecture.md)
  - [Функциональность](plugins/repo-worker/functionality.md)
  - [Ограничения](plugins/repo-worker/limitations.md)
  - [Зависимости](plugins/repo-worker/dependencies.md)
  - [Тесты](plugins/repo-worker/testing.md)
  - [Проверка поведения](plugins/repo-worker/behavior-checks.md)
  - Skill [repo-worker](../plugins/repo-worker/skills/repo-worker/README.md)
    - [Поведение](plugins/repo-worker/skills/repo-worker/behavior.md)
  - Subagent `repo-own-agent`
    - [Поведение](plugins/repo-worker/agents/repo-own-agent/behavior.md)
  - Subagent `repo-external-agent`
    - [Поведение](plugins/repo-worker/agents/repo-external-agent/behavior.md)
- Plugin [tdd-workflow](../plugins/tdd-workflow/README.md)
  - Skill [tdd-workflow](../plugins/tdd-workflow/skills/tdd-workflow/README.md)

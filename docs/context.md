# Индекс документации

Ссылки на документы проекта и их разделы.

## Организация проекта

- [Архитектура проекта](architecture.md)
- [Распространение компонентов](distribution.md)
- [Окружение разработки](development-environment.md)
- [Внешние ресурсы](external-resources.md)
- [Документация проекта](documentation.md)
  - [Принципы](documentation.md#принципы)
  - [Документация компонентов](documentation.md#документация-компонентов)
  - [Структура технической документации](documentation.md#структура-технической-документации)
  - [Обязательные документы](documentation.md#обязательные-документы)
- [Регламент SSOT](ssot.md)
  - [Назначение и область применения](ssot.md#1-назначение-и-область-применения)
  - [Единый источник](ssot.md#3-единый-источник)
  - [Документация и программная реализация](ssot.md#7-документация-и-программная-реализация)
- [Словарь терминов](glossary.md)

## Компоненты

- Plugin [repo-worker](../plugins/repo-worker/README.md)
  - [Проверка поведения](plugins/repo-worker/behavior-checks.md)
  - Skill [repo-worker](../plugins/repo-worker/skills/repo-worker/README.md)
  - Subagent [repo-own-agent](plugins/repo-worker/agents/repo-own-agent/README.md)
    - [Проверки](plugins/repo-worker/agents/repo-own-agent/checks.md)
    - [Инструмент создания репозитория](plugins/repo-worker/agents/repo-own-agent/repository-creation-tool.md)
      - [Скрипт проверки имени](plugins/repo-worker/agents/repo-own-agent/repository-creation-tool.md#41-скрипт-проверки-имени)
    - [Набор файлов нового репозитория](plugins/repo-worker/agents/repo-own-agent/repository-files.md)
    - [Проект и лейблы нового репозитория](plugins/repo-worker/agents/repo-own-agent/repository-project.md)
  - Subagent [repo-external-agent](plugins/repo-worker/agents/repo-external-agent/README.md)
- Plugin [tdd-workflow](../plugins/tdd-workflow/README.md)
  - Skill [tdd-workflow](../plugins/tdd-workflow/skills/tdd-workflow/README.md)

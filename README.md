# claude-plugins

`claude-plugins` — monorepo пользовательских расширений Claude: **Plugins**,
**Skills**, **Subagents**, **Hooks** и вспомогательных скриптов. Репозиторий
одновременно является **маркетплейсом Plugins Claude Code** `fishr-flash-plugins`.

## Назначение

Разработка, хранение и тестирование пользовательских расширений Claude.

## Принцип решения

Расширения разрабатываются и проверяются по единым правилам проекта в одном
репозитории. Каждый Plugin устанавливается в Claude Code через маркетплейс
репозитория независимо от других. Устройство проекта описано в
[архитектуре проекта](docs/architecture.md), условия распространения компонентов —
в [«Распространении компонентов»](docs/distribution.md).

## Использование

Подключить маркетплейс и установить Plugin:

```bash
/plugin marketplace add fishr-flash/claude-plugins
/plugin install <plugin-name>@fishr-flash-plugins
```

Plugins и Skills проекта перечислены в
[индексе документации](docs/context.md#компоненты).

## Документация

- [docs/documentation.md](docs/documentation.md) — точка входа в документацию проекта.
- [CONTRIBUTING.md](CONTRIBUTING.md) — правила разработки.
- [AGENTS.md](AGENTS.md) — правила работы агентов в этом репозитории
  ([CLAUDE.md](CLAUDE.md) подключает его для Claude Code).

## Лицензия

Copyright (C) 2026 fishr-flash

Проект распространяется на условиях GNU Affero General Public License v3.0
без права применять более поздние версии (`AGPL-3.0-only`); текст лицензии —
в [LICENSE](LICENSE).

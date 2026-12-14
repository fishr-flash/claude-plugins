# claude-plugins

`claude-plugins` — monorepo пользовательских расширений Claude: **Plugins**,
**Agent Skills**, **Subagents**, **Hooks** и вспомогательных скриптов. Репозиторий
одновременно является **маркетплейсом плагинов Claude Code** `fishr-flash-plugins`.

## Назначение

Разработка, хранение, тестирование и распространение пользовательских расширений
Claude.

## Принцип решения

Расширения разрабатываются и проверяются по единым правилам в одном репозитории,
а распространяются независимо друг от друга: каждый плагин устанавливается через
маркетплейс отдельно, самостоятельные Agent Skills — отдельно или в составе плагинов.

## Использование

Подключить маркетплейс и установить плагин:

```bash
/plugin marketplace add fishr-flash/claude-plugins
/plugin install <plugin-name>@fishr-flash-plugins
```

Плагины и skills проекта перечислены в
[технической документации](docs/documentation.md#plugins).

## Документация

- [docs/context.md](docs/context.md) — точка входа в проектную и техническую
  документацию; устройство проекта — в [docs/documentation.md](docs/documentation.md).
- [CONTRIBUTING.md](CONTRIBUTING.md) — правила разработки.
- [AGENTS.md](AGENTS.md) — правила работы агентов в этом репозитории
  ([CLAUDE.md](CLAUDE.md) подключает его для Claude Code).

## Документация Anthropic

- [Plugins](https://docs.claude.com/en/docs/claude-code/plugins)
- [Plugin marketplaces](https://docs.claude.com/en/docs/claude-code/plugin-marketplaces)
- [Agent Skills](https://docs.claude.com/en/docs/agents-and-tools/agent-skills/overview)
- [Subagents](https://docs.claude.com/en/docs/claude-code/sub-agents)
- [Hooks](https://docs.claude.com/en/docs/claude-code/hooks)

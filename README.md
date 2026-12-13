# claude-plugins

Monorepo для разработки, хранения, тестирования и распространения
пользовательских расширений Claude: **Plugins**, **Agent Skills**,
**Subagents**, **Hooks** и вспомогательных скриптов.

Репозиторий одновременно является **маркетплейсом плагинов Claude Code**
(`.claude-plugin/marketplace.json`): каждый плагин развивается, версионируется
и устанавливается независимо.

## Структура

```
claude-plugins/
├── .claude-plugin/
│   └── marketplace.json      # каталог плагинов этого репозитория
├── plugins/                  # плагины Claude Code — единица распространения
│   └── <plugin-name>/
│       ├── .claude-plugin/
│       │   └── plugin.json   # манифест (name, version, description)
│       ├── skills/<skill>/SKILL.md
│       ├── agents/<agent>.md # subagents
│       ├── commands/<cmd>.md # slash-команды
│       ├── hooks/hooks.json  # hooks
│       ├── scripts/          # скрипты, вызываемые хуками
│       ├── tests/            # тесты плагина
│       └── README.md
├── skills/                   # самостоятельные Agent Skills
│   └── <skill-name>/
│       └── SKILL.md          # + scripts/, references/, assets/ при необходимости
├── scripts/                  # служебные скрипты репозитория
├── docs/                     # проектная и техническая документация
├── AGENTS.md                 # правила для агентов в этом репозитории
├── CLAUDE.md                 # подключает AGENTS.md для Claude Code
├── CONTRIBUTING.md           # правила разработки
└── README.md
```

| Компонент | Где лежит | Как распространяется |
|-----------|-----------|----------------------|
| Plugin    | `plugins/<name>/` | маркетплейс Claude Code |
| Agent Skill | `plugins/<name>/skills/` или `skills/<name>/` | в составе плагина или ZIP-архивом (claude.ai, API) |
| Subagent  | `plugins/<name>/agents/` | в составе плагина |
| Hook      | `plugins/<name>/hooks/hooks.json` + `scripts/` | в составе плагина |

## Использование

Подключить маркетплейс и установить плагин:

```bash
/plugin marketplace add fishr-flash/claude-plugins
/plugin install <plugin-name>@fishr-flash-plugins
```

## Документация

Проектная и техническая документация ведётся в `docs/`; точка входа —
[docs/context.md](docs/context.md).

## Участие в разработке

- [CONTRIBUTING.md](CONTRIBUTING.md) — правила разработки, требования к experimental
  и release-компонентам, требования Claude Directory, команды и чек-лист релиза.
- [AGENTS.md](AGENTS.md) — правила работы агентов в этом репозитории
  ([CLAUDE.md](CLAUDE.md) подключает его для Claude Code).

## Документация Anthropic

- [Plugins](https://docs.claude.com/en/docs/claude-code/plugins)
- [Plugin marketplaces](https://docs.claude.com/en/docs/claude-code/plugin-marketplaces)
- [Agent Skills](https://docs.claude.com/en/docs/agents-and-tools/agent-skills/overview)
- [Subagents](https://docs.claude.com/en/docs/claude-code/sub-agents)
- [Hooks](https://docs.claude.com/en/docs/claude-code/hooks)

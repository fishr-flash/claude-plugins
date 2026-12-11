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
├── CLAUDE.md                 # инструкции для Claude Code в этом репозитории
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

Локальная разработка без установки:

```bash
claude --plugin-dir ./plugins/<plugin-name>
```

## Разработка

```bash
claude plugin init <name>            # создать заготовку плагина (затем перенести в plugins/)
claude plugin validate ./plugins/<name>
claude plugin validate .             # проверить marketplace.json
claude plugin tag ./plugins/<name>   # тег <name>--v<version> для релиза
```

После добавления плагина зарегистрируйте его в `.claude-plugin/marketplace.json`:

```json
{ "name": "<plugin-name>", "source": "./plugins/<plugin-name>", "description": "..." }
```

Самостоятельный skill упаковывается в ZIP из папки `skills/<name>/`
(архивы в репозиторий не коммитятся).

## Документация Anthropic

- [Plugins](https://docs.claude.com/en/docs/claude-code/plugins)
- [Plugin marketplaces](https://docs.claude.com/en/docs/claude-code/plugin-marketplaces)
- [Agent Skills](https://docs.claude.com/en/docs/agents-and-tools/agent-skills/overview)
- [Subagents](https://docs.claude.com/en/docs/claude-code/sub-agents)
- [Hooks](https://docs.claude.com/en/docs/claude-code/hooks)

# Repo Worker: архитектура

Назначение Plugin, его статус и порядок работы с ним — в
[README Plugin](../../../plugins/repo-worker/README.md).

Главный агент Claude Code вызывает Skill `repo-worker`, Skill делегирует задачу одному
из Subagents через штатный Agent tool.

| Компонент | Вид | Файл | Техническая документация |
| --- | --- | --- | --- |
| `repo-worker` | Skill | `skills/repo-worker/SKILL.md` | [поведение](skills/repo-worker/behavior.md) |
| `repo-own-agent` | Subagent (заглушка) | `agents/repo-own-agent.md` | [поведение](agents/repo-own-agent/behavior.md) |
| `repo-external-agent` | Subagent (заглушка) | `agents/repo-external-agent.md` | [поведение](agents/repo-external-agent/behavior.md) |

Хуков, скриптов, команд и tools в Plugin нет.

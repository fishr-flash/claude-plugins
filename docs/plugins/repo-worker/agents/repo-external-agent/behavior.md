# Subagent repo-external-agent: поведение

Subagent маршрута импорта стороннего репозитория в изолированную среду
([поведение Skill](../../skills/repo-worker/behavior.md)). Вызывается только Skill
`repo-worker`.

## Обязанности

- `[Не реализовано]` Развёртывает сторонний репозиторий в локальной изолированной среде.
  - `[Временно]` Subagent не выполняет действий и возвращает маркер `REPO_EXTERNAL_AGENT_READY`,
    подтверждающий его вызов. Инструменты: `Glob`.

Документ определяет ожидаемое поведение Subagent; инструкции исполнения содержит его
исполняемый промпт [`repo-external-agent.md`](../../../../../plugins/repo-worker/agents/repo-external-agent.md).

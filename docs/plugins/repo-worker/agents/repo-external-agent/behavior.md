# Subagent repo-external-agent: поведение

Subagent маршрута импорта стороннего репозитория в изолированную среду
([поведение Skill](../../skills/repo-worker/behavior.md)). Вызывается только Skill
`repo-worker`.

Заглушка: не выполняет действий и возвращает маркер `REPO_EXTERNAL_AGENT_READY`.
Инструменты: `Glob`.

Инструкции Subagent определяет его исполняемый промпт
[`repo-external-agent.md`](../../../../../plugins/repo-worker/agents/repo-external-agent.md); этот документ
описывает поведение, но не задаёт его.

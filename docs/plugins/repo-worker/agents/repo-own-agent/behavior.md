# Subagent repo-own-agent: поведение

Subagent маршрута создания нового собственного репозитория пользователя
([поведение Skill](../../skills/repo-worker/behavior.md)). Вызывается только Skill
`repo-worker`.

Заглушка: не выполняет действий и возвращает маркер `REPO_OWN_AGENT_READY`.
Инструменты: `Glob`.

Инструкции Subagent определяет его исполняемый промпт
[`repo-own-agent.md`](../../../../../plugins/repo-worker/agents/repo-own-agent.md); этот документ
описывает поведение, но не задаёт его.

# repo-worker (Skill)

Skill-маршрутизатор Plugin [repo-worker](../../README.md).

## Назначение

Направить задачу из [назначения Plugin](../../README.md#назначение) отвечающему
за неё Subagent.

## Принцип решения

Skill по существу задачи выбирает Subagent и делегирует ему задачу:

- создание нового собственного репозитория пользователя —
  [`repo-own-agent`](../../../../docs/plugins/repo-worker/agents/repo-own-agent/behavior.md);
- развёртывание стороннего репозитория в локальной изолированной среде —
  [`repo-external-agent`](../../../../docs/plugins/repo-worker/agents/repo-external-agent/behavior.md).

## Использование

Skill активируется сам на задачи из назначения Plugin. Отдельно вызывать его не нужно.

Подробности — в документе [«Поведение»](../../../../docs/plugins/repo-worker/skills/repo-worker/behavior.md)
технической документации.

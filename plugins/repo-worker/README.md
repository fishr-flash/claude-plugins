# repo-worker

## Назначение

Плагин выполнения задач по работе с репозиториями: 
 - развертывание нового пользовательского репозитория на github
 - развертывание стороннего репозитория в локальной изолированной среде

## Принцип решения

Skill [`repo-worker`](skills/repo-worker/README.md) по существу задачи выбирает
между Subagents [`repo-own-agent`](../../docs/plugins/repo-worker/agents/repo-own-agent/behavior.md)
и [`repo-external-agent`](../../docs/plugins/repo-worker/agents/repo-external-agent/behavior.md),
передаёт выбранному запрос и возвращает пользователю результат.

## Использование

Установить Plugin из маркетплейса проекта
([подключение маркетплейса](../../README.md#использование)):

```bash
/plugin install repo-worker@fishr-flash-plugins
```

Затем поставить агенту исполнения задачу, например: «Создай мне новый репозиторий для проекта
notes-app» или «Импортируй репозиторий github.com/owner/project в изолированную среду».

Подробности — в [технической документации](../../docs/plugins/repo-worker/architecture.md).

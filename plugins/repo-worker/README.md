# repo-worker

## Назначение

Плагин выполнения задач по работе с репозиториями: 
 - развертывание нового пользовательского репозитория на github; репозиторий сразу
   получает
   [набор файлов](../../docs/plugins/repo-worker/agents/repo-own-agent/repository-files.md):
   окружение разработки, инструкции для агентов и основу документации,
   а также [связанный проект с доской и лейблы](../../docs/plugins/repo-worker/agents/repo-own-agent/repository-project.md)
 - развертывание стороннего репозитория в локальной изолированной среде

## Принцип решения

Skill [`repo-worker`](skills/repo-worker/README.md) по существу задачи выбирает
между Subagents [`repo-own-agent`](../../docs/plugins/repo-worker/agents/repo-own-agent/README.md)
и [`repo-external-agent`](../../docs/plugins/repo-worker/agents/repo-external-agent/README.md),
передаёт выбранному запрос и возвращает пользователю результат.

## Использование

Установить Plugin из маркетплейса проекта
([подключение маркетплейса](../../README.md#использование)):

```bash
/plugin install repo-worker@fishr-flash-plugins
```

Затем поставить агенту исполнения задачу, например: «Создай мне новый репозиторий для проекта
notes-app» или «Импортируй репозиторий github.com/owner/project в изолированную среду».

## Ограничения

- Главный агент видит описания Subagents и может вызвать их напрямую, минуя Skill:
  описания указывают, что их вызывает только Skill `repo-worker`, но штатного
  запрета прямого вызова нет.
- Отказ Skill от самостоятельного выполнения задачи при ошибке делегирования
  обеспечивается только его промптом: инструменты главного агента не ограничиваются.

## Проверка

Ручная проверка поведения Plugin — [сценарии проверки](../../docs/plugins/repo-worker/behavior-checks.md).

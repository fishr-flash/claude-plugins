# Skill repo-worker: поведение

Назначение Skill — в его [README](../../../../../plugins/repo-worker/skills/repo-worker/README.md).
Инструкции, по которым действует Skill, определяет его исполняемый промпт
[`SKILL.md`](../../../../../plugins/repo-worker/skills/repo-worker/SKILL.md); этот
документ описывает поведение Skill, но не задаёт его.

Skill относит задачу к одному из маршрутов Plugin и делегирует её Subagent через
Agent tool:

| Маршрут | Subagent |
| --- | --- |
| создание нового собственного репозитория пользователя | [`repo-own-agent`](../../agents/repo-own-agent/behavior.md) |
| импорт стороннего репозитория в изолированную среду | [`repo-external-agent`](../../agents/repo-external-agent/behavior.md) |

Задачи вне [назначения Plugin](../../../../../plugins/repo-worker/README.md#назначение)
Skill не делегирует. Если вид задачи определить нельзя, Skill уточняет его
у пользователя. Ответ Subagent возвращается пользователю. При ошибке делегирования
Skill сообщает о ней и задачу сам не выполняет.

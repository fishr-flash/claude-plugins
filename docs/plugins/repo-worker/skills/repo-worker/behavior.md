# Skill repo-worker: поведение

Назначение Skill — в его [README](../../../../../plugins/repo-worker/skills/repo-worker/README.md).
Документ определяет ожидаемое поведение Skill; инструкции исполнения содержит его
исполняемый промпт [`SKILL.md`](../../../../../plugins/repo-worker/skills/repo-worker/SKILL.md).

Skill относит задачу к одному из маршрутов Plugin и делегирует её Subagent через
Agent tool:

| Маршрут | Subagent |
| --- | --- |
| создание нового собственного репозитория пользователя | [`repo-own-agent`](../../agents/repo-own-agent/behavior.md) |
| импорт стороннего репозитория в изолированную среду | [`repo-external-agent`](../../agents/repo-external-agent/behavior.md) |

Задачи вне [назначения Plugin](../../../../../plugins/repo-worker/README.md#назначение)
Skill не делегирует. Если вид задачи определить нельзя или задача требует обоих
маршрутов, Skill до делегирования обращается к пользователю за уточнением.

Задача и требования пользователя передаются Subagent без изменений. Ответ Subagent
возвращается пользователю дословно.

При ошибке делегирования Skill сообщает о ней, задачу сам не выполняет и выбранный
Subagent другим не подменяет.

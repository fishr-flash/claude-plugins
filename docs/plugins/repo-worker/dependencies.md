# Repo Worker: зависимости

- Claude Code с Agent tool. Внешних программ, пакетов и файлов вне папки Plugin нет.
- Skill объявляет `requires: agent:repo-own-agent, agent:repo-external-agent`; оба
  Subagent входят в этот Plugin.

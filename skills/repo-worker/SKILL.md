---
name: repo-worker
description: Use when the user asks to create, prepare, configure, or explore a software repository, including their own projects and third-party repositories.
---

# Repo Worker

Delegate the repository-related task to the
subagent `repo-worker-agent:repo-worker-agent`
using the Agent tool.

Pass the user's task and relevant requirements
to the subagent.

Do not execute the repository-related task yourself.
Do not substitute another subagent.

If delegation fails, report the failure to the user.

Return the result received from the subagent.

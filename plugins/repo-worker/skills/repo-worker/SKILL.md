---
name: repo-worker
description: Use when creating a user-owned repository or importing a third-party repository into an isolated environment.
metadata:
  requires: agent:repo-own-agent, agent:repo-external-agent
---

# Repo Worker

Route the repository task to one subagent with the Agent tool and return its result.
Do not perform the repository task yourself.

## Choose the route

| The task concerns | Subagent |
|---|---|
| a repository the user owns: creating it or working on it | `repo-worker:repo-own-agent` |
| a third-party repository: importing it into an isolated environment | `repo-worker:repo-external-agent` |

If it is unclear whether the repository belongs to the user, or the task needs both
routes, ask the user which case applies before delegating. Do not guess.

## Delegate

1. Call the Agent tool with the chosen subagent.
2. Pass the user's task and the requirements they gave, unchanged.
3. Return the subagent's response to the user verbatim.

## On failure

If the subagent is unavailable, the Agent tool is denied, or the call fails, tell the
user that delegation to the named subagent failed and why. Do not do the task
yourself and do not substitute another subagent.

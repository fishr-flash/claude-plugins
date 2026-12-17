---
name: repo-worker
description: Use when creating a new user-owned repository (only on GitHub) or importing a third-party repository into an isolated environment.
metadata:
  requires: agent:repo-own-agent, agent:repo-external-agent
---

# Repo Worker

Route the repository task to one subagent with the Agent tool and return its result.
Do not perform the repository task yourself.

## Choose the route

| The task concerns | Subagent |
|---|---|
| creating a new repository that the user will own | `repo-worker:repo-own-agent` |
| a third-party repository: importing it into an isolated environment | `repo-worker:repo-external-agent` |

Work on an existing repository the user owns is out of scope: do not delegate it.
Tell the user that this skill only creates new repositories for the user and imports
third-party repositories into an isolated environment.

If it is unclear whether the repository belongs to the user, whether a new repository
is to be created, or the task needs both routes, ask the user which case applies
before delegating. Do not guess.

## Delegate

1. Call the Agent tool with the chosen subagent.
2. Pass the user's task and the requirements they gave, unchanged.
3. Return the subagent's response to the user verbatim.

## On failure

If the subagent is unavailable, the Agent tool is denied, or the call fails, tell the
user that delegation to the named subagent failed and why. Do not do the task
yourself and do not substitute another subagent.

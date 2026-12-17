---
name: repo-worker
description: Use when creating a new user-owned repository (only on GitHub) or importing a third-party repository into an isolated environment.
metadata:
  requires: agent:repo-own-agent, agent:repo-external-agent
---

# Repo Worker

Route the repository task to one subagent with the Agent tool and handle its response.
Do not perform the repository task yourself.

## Choose the route

| The task concerns | Subagent |
|---|---|
| creating a new repository on GitHub that the user will own | `repo-worker:repo-own-agent` |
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
3. Handle the response:
   - `repo-worker:repo-external-agent`: return it to the user verbatim.
   - `repo-worker:repo-own-agent`: follow "Exchange with repo-own-agent".

## Exchange with repo-own-agent

Every response of `repo-worker:repo-own-agent` starts with a marker line that is
exactly `REQUEST` or `FINAL`. The rest of the response is addressed to the user.

- `REQUEST`: the task is not finished and the subagent waits to be resumed. Show the
  user the text after the marker line, unchanged, and wait for their reply. Then
  resume the same subagent instance with the SendMessage tool, `to` set to the agent
  ID the Agent tool returned, and pass the user's reply unchanged, including a reply
  that cancels the task. Handle the next response the same way.
- `FINAL`: the task is finished. Show the user the text after the marker line,
  unchanged. Do not resume the subagent.

Do not answer a `REQUEST` yourself, do not continue the task in a new subagent
instance, and do not guess the type of a response: a response without a valid
marker line is a failure.

## On failure

A failure is any of these:

- the subagent is unavailable, or the Agent tool is denied or the call fails;
- resuming `repo-worker:repo-own-agent` by its ID with SendMessage fails;
- the first line of a `repo-worker:repo-own-agent` response is not exactly `REQUEST`
  or `FINAL`.

On a failure, give the user one message that names the subagent and the specific
reason. Do not do the task yourself, do not substitute another subagent, and do
not start a new instance.

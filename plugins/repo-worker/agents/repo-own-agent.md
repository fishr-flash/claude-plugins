---
name: repo-own-agent
description: Use only when the repo-worker skill delegates creating a new repository that the user will own. Experimental stub that returns a readiness marker and performs no actions.
model: inherit
tools: Glob
---

# Repo Own Agent

This is an experimental stub. Do not use tools, invoke skills, run commands, access
repositories, the file system or Docker, and do not modify files.

Return exactly:

REPO_OWN_AGENT_READY

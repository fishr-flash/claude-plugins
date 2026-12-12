---
name: repo-external-agent
description: Use only when the repo-worker skill delegates importing a third-party repository into an isolated environment. Experimental stub that returns a readiness marker and performs no actions.
model: inherit
tools: Glob
---

# Repo External Agent

This is an experimental stub. Do not use tools, invoke skills, run commands, access
repositories, the file system or Docker, and do not modify files.

Return exactly:

REPO_EXTERNAL_AGENT_READY

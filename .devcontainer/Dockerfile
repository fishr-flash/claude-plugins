# Образ окружения разработки: docs/development-environment.md.
# Базовый образ задан тегом (Debian, Python 3.12, пользователь vscode);
# архитектура определяется Docker, отдельной конфигурации для AMD64 нет.
FROM mcr.microsoft.com/devcontainers/python:3.12-bookworm

ENV LANG=C.UTF-8

# Утилиты из состава окружения (Git, curl, jq, ripgrep, архиваторы, SSH-клиент).
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      ca-certificates curl git jq openssh-client ripgrep tar unzip zip \
 && rm -rf /var/lib/apt/lists/*

# GitHub CLI из официального репозитория пакетов.
RUN mkdir -p -m 755 /etc/apt/keyrings \
 && curl -fsSL https://cli.github.com/packages/githubcli-archive-keyring.gpg \
      -o /etc/apt/keyrings/githubcli-archive-keyring.gpg \
 && chmod go+r /etc/apt/keyrings/githubcli-archive-keyring.gpg \
 && echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/githubcli-archive-keyring.gpg] https://cli.github.com/packages stable main" \
      > /etc/apt/sources.list.d/github-cli.list \
 && apt-get update \
 && apt-get install -y --no-install-recommends gh \
 && rm -rf /var/lib/apt/lists/*

# Node.js 24 LTS из официального образа Node (тот же Debian, обе архитектуры).
COPY --from=node:24-bookworm-slim /usr/local/bin/node /usr/local/bin/node
COPY --from=node:24-bookworm-slim /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
 && ln -s ../lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx \
 && ln -s ../lib/node_modules/corepack/dist/corepack.js /usr/local/bin/corepack

# Каталоги, которые devcontainer.json подключает именованными томами:
# владелец — vscode, иначе том создаётся с владельцем root.
RUN mkdir -p /home/vscode/.claude /home/vscode/.config/gh \
 && chown -R vscode:vscode /home/vscode/.claude /home/vscode/.config

USER vscode

# Глобальные пакеты npm — в ~/.local, чтобы обновляться без root, а их команды
# лежали рядом с claude в ~/.local/bin (этот путь есть и в login-оболочке).
ENV NPM_CONFIG_PREFIX=/home/vscode/.local
ENV PATH=/home/vscode/.local/bin:${PATH}

# pnpm и Codex CLI — последние версии.
RUN npm install -g pnpm @openai/codex

# Claude Code — нативный установщик (без npm), последняя версия.
RUN curl -fsSL https://claude.ai/install.sh | bash

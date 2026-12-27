# shellcheck shell=bash
# Набор файлов нового репозитория. Подключается через source после preflight.sh.

# Каталог Plugin вычисляется без «..» и внешних команд.
PLUGIN_DIR=$(CDPATH='' cd -- "$SCRIPT_DIR" && pwd) || exit 1
PLUGIN_DIR=${PLUGIN_DIR%/*}
TEMPLATES_DIR="$PLUGIN_DIR/templates/repository"

REPOSITORY_FILES=(
  .devcontainer/devcontainer.json
  .gitattributes
  .gitignore
  AGENTS.md
  CLAUDE.md
  CONTRIBUTING.md
  docs/architecture.md
  docs/context.md
  docs/documentation.md
  docs/glossary.md
  docs/ssot.md
)

# check_templates: читает все заготовки в TREE_FIELDS — аргументы gh api для создания
# дерева. Отсутствующая, нечитаемая или пустая заготовка — ошибка.
# Содержимое передаётся только через -f: gh обрабатывает все -f раньше всех -F, поэтому
# -F content=@файл присоединил бы содержимое к другому элементу дерева.
check_templates() {
  local file template content
  TREE_FIELDS=()
  STEP_REASON=""
  STEP_MESSAGE=""
  for file in "${REPOSITORY_FILES[@]}"; do
    template="$TEMPLATES_DIR/$file.template"
    content=""
    if [ -f "$template" ] && [ -r "$template" ]; then
      # Возвращает 1 в конце файла; завершающий перевод строки сохраняется.
      IFS= read -r -d '' content <"$template"
    fi
    if [ -z "$content" ]; then
      STEP_REASON="templates_unavailable"
      STEP_MESSAGE="Plugin template is missing, unreadable or empty: $file"
      return 1
    fi
    TREE_FIELDS+=(-f "tree[][path]=$file" -f "tree[][mode]=100644"
      -f "tree[][type]=blob" -f "tree[][content]=$content")
  done
  return 0
}

# files_request <шаблон ответа> <аргументы gh api>: 0 — ответ получен, его части
# в BASH_REMATCH; 1 — GitHub отклонил запрос; 2 — определённого ответа нет.
files_request() {
  local pattern=$1 output code
  shift
  output=$(gh api --hostname github.com "$@" 2>&1 </dev/null)
  code=$?
  if [ "$code" -eq 0 ]; then
    [[ $output =~ $pattern ]] && return 0
    return 2
  fi
  [ "$code" -ne 4 ] || return 1
  http_status "$output"
  case "$HTTP_STATUS" in
    408) return 2 ;;
    4[0-9][0-9]) return 1 ;;
  esac
  return 2
}

files_not_written() {
  STEP_REASON="files_not_written"
  STEP_MESSAGE=$1
  return 1
}

# write_files: записывает прочитанный check_templates набор одним коммитом поверх начального.
# 0 — записан, 1 — достоверно не записан, 2 — неизвестно.
# Ветку меняет только последний запрос.
write_files() {
  local line_break=$'\n'
  local sha='([0-9a-f]{40,64})'
  local start="(^|$line_break)" end="($line_break|\$)"
  local branch_pattern='^[A-Za-z0-9._/-]+$'
  local repo="repos/${REPO_URL#https://github.com/}"
  local head tree commit
  STEP_REASON=""
  STEP_MESSAGE=""

  if ! [[ $REPO_BRANCH =~ $branch_pattern ]] || [[ $REPO_BRANCH == *..* ]]; then
    files_not_written "GitHub did not report a usable default branch"
    return 1
  fi

  files_request "${start}head_sha=$sha tree_sha=$sha$end" \
    "$repo/branches/$REPO_BRANCH" \
    --jq '"head_sha=\(.commit.sha) tree_sha=\(.commit.commit.tree.sha)"' \
    || { files_not_written "Could not read the initial commit"; return 1; }
  head=${BASH_REMATCH[2]}
  tree=${BASH_REMATCH[3]}

  files_request "${start}new_tree=$sha$end" \
    --method POST "$repo/git/trees" -f base_tree="$tree" "${TREE_FIELDS[@]}" \
    --jq '"new_tree=\(.sha)"' \
    || { files_not_written "Could not upload the project files"; return 1; }
  tree=${BASH_REMATCH[2]}

  files_request "${start}new_commit=$sha$end" \
    --method POST "$repo/git/commits" \
    -f message="chore(repo): add predefined project files" \
    -f tree="$tree" -f "parents[]=$head" \
    --jq '"new_commit=\(.sha)"' \
    || { files_not_written "Could not create the commit with the project files"; return 1; }
  commit=${BASH_REMATCH[2]}

  files_request "${start}ref_sha=$commit$end" \
    --method PATCH "$repo/git/refs/heads/$REPO_BRANCH" \
    -f sha="$commit" -F force=false \
    --jq '"ref_sha=\(.object.sha)"'
  case "$?" in
    0) return 0 ;;
    1)
      files_not_written "GitHub rejected adding the commit to the default branch"
      return 1
      ;;
  esac
  STEP_REASON="files_unconfirmed"
  STEP_MESSAGE="GitHub did not confirm adding the commit to the default branch"
  return 2
}

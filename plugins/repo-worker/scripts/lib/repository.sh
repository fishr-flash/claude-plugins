# shellcheck shell=bash
# Операции с репозиторием. Подключается через source после preflight.sh.

# create_repository <имя>: 0 — создан, 1 — достоверно не создан, 2 — неизвестно.
# При успехе заполняет REPO_NAME, REPO_URL, REPO_PRIVATE, REPO_BRANCH, REPO_ID
# и OWNER_ID данными из ответа GitHub.
create_repository() {
  local output code
  local line_break=$'\n'
  # Ответ занимает строку целиком: рядом с ним могут быть предупреждения gh.
  local pattern="(^|$line_break)repo_name=([A-Za-z0-9._-]+) repo_private=(true|false) repo_url=(https://github[.]com/[A-Za-z0-9._-]+/([A-Za-z0-9._-]+)) repo_branch=([^[:space:]]*) repo_id=([^[:space:]]*) owner_id=([^[:space:]]*)($line_break|\$)"
  STEP_REASON=""
  STEP_MESSAGE=""

  output=$(gh api --hostname github.com --method POST user/repos \
    -f name="$1" -F private=true -F auto_init=true \
    --jq '"repo_name=\(.name) repo_private=\(.private) repo_url=\(.html_url) repo_branch=\(.default_branch) repo_id=\(.node_id) owner_id=\(.owner.node_id)"' \
    2>&1 </dev/null)
  code=$?

  if [ "$code" -eq 0 ]; then
    if [[ $output =~ $pattern ]] && [ "${BASH_REMATCH[2]}" = "${BASH_REMATCH[5]}" ]; then
      REPO_NAME=${BASH_REMATCH[2]}
      REPO_PRIVATE=${BASH_REMATCH[3]}
      REPO_URL=${BASH_REMATCH[4]}
      REPO_BRANCH=${BASH_REMATCH[6]}
      REPO_ID=${BASH_REMATCH[7]}
      OWNER_ID=${BASH_REMATCH[8]}
      return 0
    fi
    STEP_REASON="unexpected_response"
    STEP_MESSAGE="GitHub reported success, but its response is not usable"
    return 2
  fi

  http_status "$output"
  if [ "$code" -eq 4 ]; then
    HTTP_STATUS="401"
  fi
  case "$HTTP_STATUS" in
    401)
      STEP_REASON="not_authenticated"
      STEP_MESSAGE="GitHub CLI is not authenticated, run: gh auth login -s project"
      return 1
      ;;
    403)
      STEP_REASON="access_forbidden"
      STEP_MESSAGE="GitHub denied creating the repository (HTTP 403)"
      return 1
      ;;
    408) ;;
    4[0-9][0-9])
      case "$HTTP_STATUS$output" in
        422*"name already exists"*)
          STEP_REASON="name_taken"
          STEP_MESSAGE="The account already has a repository with this name"
          ;;
        *)
          STEP_REASON="creation_rejected"
          STEP_MESSAGE="GitHub rejected creating the repository (HTTP $HTTP_STATUS)"
          ;;
      esac
      return 1
      ;;
  esac

  STEP_REASON="no_confirmation"
  STEP_MESSAGE="GitHub did not confirm whether the repository was created"
  return 2
}

# verify_repository <имя>: GitHub создал репозиторий с заданными именем и приватностью.
verify_repository() {
  STEP_REASON=""
  STEP_MESSAGE=""
  if [ "$REPO_NAME" != "$1" ]; then
    STEP_REASON="unexpected_name"
    STEP_MESSAGE="GitHub created the repository under a different name"
    return 1
  fi
  if [ "$REPO_PRIVATE" != "true" ]; then
    STEP_REASON="unexpected_visibility"
    STEP_MESSAGE="The created repository is not private"
    return 1
  fi
  return 0
}

# shellcheck shell=bash
# Проверки до первого изменения состояния GitHub. Подключается через source.

# http_status <вывод gh>: записывает код ошибки HTTP в HTTP_STATUS или очищает его.
http_status() {
  local pattern='\(HTTP ([0-9][0-9][0-9])\)'
  HTTP_STATUS=""
  if [[ $1 =~ $pattern ]]; then
    HTTP_STATUS=${BASH_REMATCH[1]}
  fi
}

# check_environment: gh установлен, авторизован, GitHub доступен, полномочий достаточно.
check_environment() {
  local output code scopes
  STEP_REASON=""
  STEP_MESSAGE=""

  if ! command -v gh >/dev/null 2>&1; then
    STEP_REASON="gh_not_found"
    STEP_MESSAGE="GitHub CLI (gh) is not found"
    return 1
  fi

  output=$(gh api --hostname github.com --include user --jq .login 2>&1 </dev/null)
  code=$?
  if [ "$code" -ne 0 ]; then
    http_status "$output"
    if [ "$code" -eq 4 ] || [ "$HTTP_STATUS" = "401" ]; then
      STEP_REASON="not_authenticated"
      STEP_MESSAGE="GitHub CLI is not authenticated, run: gh auth login"
    elif [ "$HTTP_STATUS" = "403" ]; then
      STEP_REASON="access_forbidden"
      STEP_MESSAGE="GitHub denied access (HTTP 403)"
    else
      STEP_REASON="github_unavailable"
      STEP_MESSAGE="Request to GitHub failed before the repository was created"
    fi
    return 1
  fi

  # Токены без списка scopes (например, fine-grained) здесь проверить нельзя.
  case "$output" in
    *"X-Oauth-Scopes: "*)
      scopes=${output#*X-Oauth-Scopes: }
      scopes=${scopes%%$'\n'*}
      scopes=${scopes%$'\r'}
      case ", $scopes," in
        ", ," | *", repo,"*) ;;
        *)
          STEP_REASON="insufficient_permissions"
          STEP_MESSAGE="Token has no repo scope, run: gh auth refresh -s repo"
          return 1
          ;;
      esac
      ;;
  esac
  return 0
}

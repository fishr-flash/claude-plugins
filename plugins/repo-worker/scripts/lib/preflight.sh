# shellcheck shell=bash
# Проверки до первого изменения состояния GitHub и общий запрос к GitHub.
# Подключается через source.

# http_status <вывод gh>: записывает код ошибки HTTP в HTTP_STATUS или очищает его.
http_status() {
  local pattern='\(HTTP ([0-9][0-9][0-9])\)'
  HTTP_STATUS=""
  if [[ $1 =~ $pattern ]]; then
    HTTP_STATUS=${BASH_REMATCH[1]}
  fi
}

# github_request <шаблон ответа> <аргументы gh api>: 0 — ответ получен, его части
# в BASH_REMATCH, а полный текст в REQUEST_OUTPUT; 1 — GitHub отклонил запрос;
# 2 — определённого ответа нет.
github_request() {
  local pattern=$1 code
  shift
  REQUEST_OUTPUT=$(gh api --hostname github.com "$@" 2>&1 </dev/null)
  code=$?
  if [ "$code" -eq 0 ]; then
    [[ $REQUEST_OUTPUT =~ $pattern ]] && return 0
    return 2
  fi
  [ "$code" -ne 4 ] || return 1
  http_status "$REQUEST_OUTPUT"
  case "$HTTP_STATUS" in
    408) return 2 ;;
    4[0-9][0-9]) return 1 ;;
    "")
      # Отказ GraphQL приходит с HTTP 200 и типом ошибки; у таймаута типа нет.
      case "$REQUEST_OUTPUT" in
        *'"errors"'*'"type"'*) return 1 ;;
      esac
      ;;
  esac
  return 2
}

# check_environment: gh установлен, авторизован, GitHub доступен, полномочий достаточно.
check_environment() {
  local output code scopes missing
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
      STEP_MESSAGE="GitHub CLI is not authenticated, run: gh auth login -s project"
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
      [ -n "$scopes" ] || return 0
      missing=""
      case ", $scopes," in
        *", repo,"*) ;;
        *) missing="repo" ;;
      esac
      case ", $scopes," in
        *", project,"*) ;;
        *) missing="${missing:+$missing,}project" ;;
      esac
      if [ -n "$missing" ]; then
        STEP_REASON="insufficient_permissions"
        STEP_MESSAGE="Token lacks required scopes, run: gh auth refresh -s $missing"
        return 1
      fi
      ;;
  esac
  return 0
}

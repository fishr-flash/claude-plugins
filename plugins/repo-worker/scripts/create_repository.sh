#!/usr/bin/env bash
# Создаёт приватный репозиторий GitHub с README и набором файлов из templates/repository
# в аккаунте пользователя gh, настраивает лейблы и связанный проект.
# Вызов: bash create_repository.sh --name <имя>
# Результат: XML в stdout; код 0 — created, 10 — refused, 11 — invalid_arguments,
# 12 — partial, 13 — unknown. Любой другой код — сбой инструмента.
# Совместим с bash 3.2. Из внешних команд использует только gh.

SCRIPT_DIR="${BASH_SOURCE[0]%/*}"
[ "$SCRIPT_DIR" = "${BASH_SOURCE[0]}" ] && SCRIPT_DIR=.

# shellcheck source=is_valid_name.sh
. "$SCRIPT_DIR/is_valid_name.sh" || exit 1
# shellcheck source=lib/result.sh
. "$SCRIPT_DIR/lib/result.sh" || exit 1
# shellcheck source=lib/preflight.sh
. "$SCRIPT_DIR/lib/preflight.sh" || exit 1
# shellcheck source=lib/repository.sh
. "$SCRIPT_DIR/lib/repository.sh" || exit 1
# shellcheck source=lib/files.sh
. "$SCRIPT_DIR/lib/files.sh" || exit 1
# shellcheck source=lib/project.sh
. "$SCRIPT_DIR/lib/project.sh" || exit 1

# Отладочный вывод и цвета gh исказили бы разбираемый ответ.
unset GH_DEBUG GH_FORCE_TTY

REPO_NAME=""
REPO_URL=""
REPO_PRIVATE=""
REPO_BRANCH=""
REPO_ID=""
OWNER_ID=""
PROJECT_ID=""
PROJECT_URL=""
FAILED_STEP=""
STEP_REASON=""
STEP_MESSAGE=""
DONE=""
UNCONFIRMED=""
NOT_DONE=""

OPERATIONS="create_repository verify_repository write_files configure_labels create_project configure_project"

# stop_at <операция> <not_done|unconfirmed> <код> <статус>: завершает инструмент
# при сбое операции; предыдущие операции выполнены, следующие — нет.
stop_at() {
  local operation
  FAILED_STEP=$1
  DONE=""
  for operation in $OPERATIONS; do
    if [ "$operation" = "$1" ]; then
      DONE=$NOT_DONE
      NOT_DONE=""
      if [ "$2" = "unconfirmed" ]; then
        UNCONFIRMED=$operation
        continue
      fi
    fi
    NOT_DONE="${NOT_DONE:+$NOT_DONE }$operation"
  done
  finish "$3" "$4"
}

invalid_arguments() {
  STEP_REASON=$1
  STEP_MESSAGE=$2
  finish 11 invalid_arguments
}

[ "$#" -gt 0 ] || invalid_arguments missing_name "Parameter --name is required"
[ "$1" = "--name" ] || invalid_arguments unexpected_argument "Only --name is accepted"
[ "$#" -gt 1 ] || invalid_arguments missing_value "Parameter --name requires a value"
[ "$#" -eq 2 ] || invalid_arguments unexpected_argument "Only one --name is accepted"
[ -n "$2" ] || invalid_arguments empty_name "Parameter --name must not be empty"

requested_name=$2

if ! is_valid_name "$requested_name"; then
  STEP_REASON="invalid_name"
  finish 10 refused
fi

check_templates || finish 10 refused
check_environment || finish 10 refused

REPO_NAME=$requested_name
create_repository "$requested_name"
case "$?" in
  0) ;;
  1) finish 10 refused ;;
  *) stop_at create_repository unconfirmed 13 unknown ;;
esac

verify_repository "$requested_name" || stop_at verify_repository not_done 12 partial

write_files
case "$?" in
  0) ;;
  1) stop_at write_files not_done 12 partial ;;
  *) stop_at write_files unconfirmed 12 partial ;;
esac

configure_labels || stop_at configure_labels unconfirmed 12 partial

create_project
case "$?" in
  0) ;;
  1) stop_at create_project not_done 12 partial ;;
  *) stop_at create_project unconfirmed 12 partial ;;
esac

configure_project || stop_at configure_project unconfirmed 12 partial

DONE=$OPERATIONS
finish 0 created

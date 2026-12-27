# shellcheck shell=bash
# Формирование результата create_repository.sh. Подключается через source.

# add_steps <элемент> <идентификаторы через пробел>: пустой список пропускается.
add_steps() {
  local step
  [ -n "$2" ] || return 0
  RESULT_XML="$RESULT_XML  <$1>"$'\n'
  for step in $2; do
    RESULT_XML="$RESULT_XML    <step>$step</step>"$'\n'
  done
  RESULT_XML="$RESULT_XML  </$1>"$'\n'
}

# finish <код> <статус>: выводит XML и завершает инструмент.
# Данные берёт из REPO_NAME, REPO_URL, PROJECT_URL, FAILED_STEP, STEP_REASON, STEP_MESSAGE, DONE,
# UNCONFIRMED и NOT_DONE. Значения не экранируются: сообщения заданы в инструменте,
# а имя и URL к этому моменту проверены по составу символов.
finish() {
  RESULT_XML="<result>"$'\n'"  <status>$2</status>"$'\n'
  case "$2" in
    created | partial | unknown)
      RESULT_XML="$RESULT_XML  <repository>"$'\n'"    <name>$REPO_NAME</name>"$'\n'
      [ -z "$REPO_URL" ] || RESULT_XML="$RESULT_XML    <url>$REPO_URL</url>"$'\n'
      RESULT_XML="$RESULT_XML  </repository>"$'\n'
      ;;
  esac
  if [ -n "$PROJECT_URL" ]; then
    RESULT_XML="$RESULT_XML  <project>"$'\n'"    <url>$PROJECT_URL</url>"$'\n'
    RESULT_XML="$RESULT_XML    <workflows_url>$PROJECT_URL/workflows</workflows_url>"$'\n'
    RESULT_XML="$RESULT_XML  </project>"$'\n'
  fi
  [ -z "$FAILED_STEP" ] || RESULT_XML="$RESULT_XML  <failed_step>$FAILED_STEP</failed_step>"$'\n'
  if [ -n "$STEP_REASON" ]; then
    RESULT_XML="$RESULT_XML  <reason>$STEP_REASON</reason>"$'\n'
    RESULT_XML="$RESULT_XML  <message>$STEP_MESSAGE</message>"$'\n'
  fi
  add_steps done "$DONE"
  add_steps unconfirmed "$UNCONFIRMED"
  add_steps not_done "$NOT_DONE"
  printf '%s</result>\n' "$RESULT_XML" || exit 1
  exit "$1"
}

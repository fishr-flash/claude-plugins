#!/usr/bin/env bash
# Проверка имени репозитория GitHub.
# Вызов: имя передаётся через стандартный ввод, без параметров.
# Результат: XML в stdout; код 0 — valid, 10 — invalid, 11 — invalid_arguments.
# При подключении через source только определяет функцию is_valid_name.
# Совместим с bash 3.2. Внешних команд не использует.

# is_valid_name <имя>: 0 — имя допустимо, 1 — недопустимо.
# Причину возвращает в STEP_REASON и STEP_MESSAGE.
is_valid_name() {
  STEP_REASON=""
  STEP_MESSAGE=""

  if [ -z "$1" ]; then
    STEP_REASON="empty_name"
    STEP_MESSAGE="Name is empty"
    return 1
  fi

  # Диапазоны A-Z и a-z зависят от локали. Подоболочка задаёт LC_ALL=C,
  # не меняя локаль вызывающего кода.
  if ! (
    LC_ALL=C
    case "$1" in
      *[!A-Za-z0-9._-]*) exit 1 ;;
      *) exit 0 ;;
    esac
  ); then
    STEP_REASON="invalid_characters"
    STEP_MESSAGE='Name contains characters other than A-Z, a-z, 0-9, ".", "_" and "-"'
    return 1
  fi

  if [ "${#1}" -gt 100 ]; then
    STEP_REASON="too_long"
    STEP_MESSAGE="Name is longer than 100 characters"
    return 1
  fi

  if [ "$1" = "." ] || [ "$1" = ".." ]; then
    STEP_REASON="reserved_name"
    STEP_MESSAGE='Names "." and ".." are reserved'
    return 1
  fi

  # GitHub молча отрезает .git в любом регистре, а из .wiki отклоняет только строчный.
  case "$1" in
    *.[gG][iI][tT] | *.wiki)
      STEP_REASON="reserved_suffix"
      STEP_MESSAGE='Name must not end with ".git" or ".wiki"'
      return 1
      ;;
  esac

  return 0
}

if [ "${BASH_SOURCE[0]}" = "$0" ]; then
  # Выводит отказ и завершает скрипт: <код> <статус> <причина> <сообщение>.
  # Сообщения заданы в этом файле и не содержат символов, требующих экранирования.
  reject() {
    printf '<result>\n  <status>%s</status>\n  <reason>%s</reason>\n  <message>%s</message>\n</result>\n' \
      "$2" "$3" "$4" || exit 1
    exit "$1"
  }

  if [ "$#" -gt 0 ]; then
    reject 11 invalid_arguments unexpected_argument \
      "Arguments are not accepted, pass the name through stdin"
  fi

  # read с пустым разделителем успешен, только если во вводе есть нулевой байт:
  # переменная Bash не может его хранить, и остаток имени был бы потерян.
  name=""
  if IFS= read -r -d '' name; then
    reject 10 invalid invalid_characters "Name contains a NUL character"
  fi

  # Завершающий перевод строки добавляет here-document.
  name=${name%$'\n'}

  if is_valid_name "$name"; then
    printf '<result>\n  <status>valid</status>\n</result>\n' || exit 1
    exit 0
  fi

  if [ "$STEP_REASON" = "empty_name" ]; then
    reject 11 invalid_arguments "$STEP_REASON" "$STEP_MESSAGE"
  fi
  reject 10 invalid "$STEP_REASON" "$STEP_MESSAGE"
fi

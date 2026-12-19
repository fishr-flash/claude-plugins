#!/usr/bin/env bash
# Инструмент-заглушка создания репозитория: операций не выполняет.
# Вызов: bash create_repository.sh --name <имя>
# Результат: XML в stdout, код 0. Ошибка параметров: сообщение в stderr, код 2.
# Совместим с bash 3.2. Внешних команд не использует.

# В bash 5.2+ опция patsub_replacement по умолчанию включена и придаёт `&` в замене
# смысл найденного фрагмента; в bash 3.2 опции нет.
shopt -u patsub_replacement 2>/dev/null || true

fail() {
  echo "create_repository: $1" >&2
  exit 2
}

xml_escape() {
  local s=$1
  s=${s//&/&amp;}
  s=${s//</&lt;}
  s=${s//>/&gt;}
  printf '%s' "$s"
}

name=""
have_name=0

while [ "$#" -gt 0 ]; do
  case "$1" in
    --name)
      [ "$#" -ge 2 ] || fail "parameter --name requires a value"
      name="$2"
      have_name=1
      shift 2
      ;;
    *)
      fail "unknown parameter: $1"
      ;;
  esac
done

[ "$have_name" -eq 1 ] || fail "parameter --name is required"
[ -n "$name" ] || fail "parameter --name must not be empty"

escaped_name=$(xml_escape "$name") || fail "cannot escape name"
[ -n "$escaped_name" ] || fail "escaped name is empty"

printf '<result>\n  <status>stub</status>\n  <name>%s</name>\n</result>\n' "$escaped_name"

#!/usr/bin/env bash
# Сборка приложения с автоматической подготовкой окружения

set -euo pipefail
source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/packaging/shell/common.sh"

requested_arch=auto
installer=1
notary_profile=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --arch) [[ $# -ge 2 ]] || fail 'После --arch нужна архитектура'; requested_arch="$2"; shift 2 ;;
    --no-installer) installer=0; shift ;;
    --notary-profile) [[ $# -ge 2 ]] || fail 'После --notary-profile нужно имя'; notary_profile="$2"; shift 2 ;;
    -h|--help)
      printf '%s\n' 'Использование: ./build.sh [--arch arm64|x86_64|all] [--no-installer] [--notary-profile ИМЯ]' 'По умолчанию: текущая система и архитектура, на Windows установщик и ZIP' 'Результаты: dist/'
      exit 0
      ;;
    *) fail "Неизвестный параметр: $1" ;;
  esac
done

detect_platform
resolve_arches "$requested_arch"
if [[ "$PLATFORM" == macos && "$installer" == 0 ]]; then
  fail '--no-installer предназначен для Windows'
fi
if [[ "$PLATFORM" == windows && -n "$notary_profile" ]]; then
  fail '--notary-profile предназначен для macOS'
fi
for target_arch in "${ARCHES[@]}"; do
  prepare_environment "$target_arch" 0
  args=(--target "$PLATFORM")
  if [[ "$PLATFORM" == macos ]]; then
    args+=(--arch "$target_arch")
    [[ -z "$notary_profile" ]] || args+=(--notary-profile "$notary_profile")
  elif [[ "$installer" == 0 ]]; then
    args+=(--no-installer)
  fi
  "${ENV_PYTHON[@]}" packaging/build.py "${args[@]}"
done
printf 'Сборка готова: %s/dist/\n' "$ROOT_DIR"

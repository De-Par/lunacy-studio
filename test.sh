#!/usr/bin/env bash
# Оформление, документация и все тесты без подключения к реальной клавиатуре

set -euo pipefail
source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/packaging/shell/common.sh"

requested_arch=auto
while [[ $# -gt 0 ]]; do
  case "$1" in
    --arch) [[ $# -ge 2 ]] || fail 'После --arch нужна архитектура'; requested_arch="$2"; shift 2 ;;
    -h|--help)
      printf '%s\n' 'Использование: ./test.sh [--arch arm64|x86_64|all]' 'Запускает проверку документации, Ruff, Python и JavaScript-тесты на заглушках'
      exit 0
      ;;
    *) fail "Неизвестный параметр: $1" ;;
  esac
done

detect_platform
resolve_arches "$requested_arch"
bash -n build.sh test.sh packaging/shell/common.sh
command -v node >/dev/null || fail 'Установите Node.js 22 или новее для тестов интерфейса'
node -e 'process.exit(Number(process.versions.node.split(".")[0]) < 22 ? 1 : 0)' || fail 'Нужен Node.js 22 или новее'
for target_arch in "${ARCHES[@]}"; do
  prepare_environment "$target_arch" 1
  "${ENV_PYTHON[@]}" tools/check_repository.py
  "${ENV_PYTHON[@]}" -m ruff check studio lunacy packaging tests tools
  "${ENV_PYTHON[@]}" -m ruff format --check studio lunacy packaging tests tools
  "${ENV_PYTHON[@]}" packaging/run_tests.py
done

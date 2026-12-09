#!/usr/bin/env bash
# Общая подготовка Python для сборки и проверок

set -euo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT_DIR"

fail() {
  printf 'Ошибка: %s\n' "$*" >&2
  exit 1
}

detect_platform() {
  case "$(uname -s)" in
    Darwin) PLATFORM=macos; DEFAULT_ARCH="$(uname -m)" ;;
    MINGW*|MSYS*|CYGWIN*) PLATFORM=windows; DEFAULT_ARCH=x64 ;;
    *) fail 'Поддерживаются macOS и Windows через Git Bash' ;;
  esac
}

resolve_arches() {
  local requested="$1"
  case "$requested" in
    auto) ARCHES=("$DEFAULT_ARCH") ;;
    all)
      [[ "$PLATFORM" == macos ]] || fail '--arch all доступен только на macOS'
      ARCHES=(arm64 x86_64)
      ;;
    arm64|x86_64)
      [[ "$PLATFORM" == macos ]] || fail '--arch предназначен для macOS'
      ARCHES=("$requested")
      ;;
    *) fail "Неизвестная архитектура: $requested" ;;
  esac
}

python_compatible() {
  local expected_arch="$1"
  shift
  "$@" - "$PLATFORM" "$expected_arch" <<'PY'
import platform
import struct
import sys

system, arch = sys.argv[1:]
compatible = (
    sys.version_info[:2] == (3, 12)
    and struct.calcsize("P") == 8
    and sys.platform == {"macos": "darwin", "windows": "win32"}[system]
    and (system != "macos" or platform.machine() == arch)
)
sys.exit(0 if compatible else 1)
PY
}

prepare_environment() {
  local arch="$1" development="$2" candidate executable found=0
  local environment="$ROOT_DIR/build/env/$PLATFORM-$arch"
  local -a candidates python_command
  if [[ -n "${LUNACY_PYTHON:-}" ]]; then
    candidates=("$LUNACY_PYTHON")
  else
    candidates=(python3.12 python3 python)
  fi
  for candidate in "${candidates[@]}"; do
    executable="$(command -v "$candidate" || true)"
    [[ -n "$executable" ]] || continue
    python_command=("$executable")
    [[ "$PLATFORM" != macos ]] || python_command=(/usr/bin/arch "-$arch" "$executable")
    if python_compatible "$arch" "${python_command[@]}" 2>/dev/null; then
      found=1
      break
    fi
  done
  [[ "$found" == 1 ]] || fail "Нужен Python 3.12 для $arch в PATH или LUNACY_PYTHON; Intel на Apple Silicon требует Rosetta"
  local python="$environment/bin/python"
  [[ "$PLATFORM" != windows ]] || python="$environment/Scripts/python.exe"
  if [[ ! -x "$python" ]]; then
    "${python_command[@]}" -m venv "$environment"
  fi
  ENV_PYTHON=("$python")
  [[ "$PLATFORM" != macos ]] || ENV_PYTHON=(/usr/bin/arch "-$arch" "$python")
  python_compatible "$arch" "${ENV_PYTHON[@]}" || fail "Удалите устаревшее окружение: $environment"
  export PYTHONUTF8=1 PIP_DISABLE_PIP_VERSION_CHECK=1
  export PIP_CACHE_DIR="$ROOT_DIR/build/cache/pip"
  printf 'Окружение: %s (%s)\n' "$PLATFORM" "$arch"
  if [[ "$PLATFORM" == macos ]]; then
    "${ENV_PYTHON[@]}" -m pip install -r packaging/requirements_macos.txt
  fi
  if [[ "$development" == 1 ]]; then
    "${ENV_PYTHON[@]}" -m pip install -r requirements_dev.txt
  fi
}

#!/usr/bin/env bash
set -euo pipefail

resolve_script_dir() {
  local target="${BASH_SOURCE[0]}"
  local dir
  while [ -L "${target}" ]; do
    dir="$(cd -P "$(dirname "${target}")" && pwd)"
    target="$(readlink "${target}")"
    case "${target}" in
      /*) ;;
      *) target="${dir}/${target}" ;;
    esac
  done
  cd -P "$(dirname "${target}")" && pwd
}

show_usage() {
  cat <<'EOF'
Usage: check_prerequisites.sh [--profile <csv|all>] [--runtime] [--json] [--print-install] [--os <auto|macos|ubuntu>] [--manifest <path>] [--bundle-dir <path>] [--strict-warnings]
EOF
}

is_json_requested() {
  local arg
  for arg in "$@"; do
    if [ "${arg}" = "--json" ]; then
      return 0
    fi
  done
  return 1
}

detect_os_hint() {
  if [ "$(uname -s)" = "Darwin" ]; then
    echo "xcode-select --install"
  else
    echo "apt-get install -y --no-install-recommends coreutils diffutils git python3"
  fi
}

emit_bootstrap_failure() {
  local missing="$1"
  local hint="$2"
  local json_mode="$3"
  if [ "${json_mode}" -eq 1 ]; then
    printf '{"ok":false,"stage":"bootstrap","missing":"%s","installHint":"%s"}\n' "${missing}" "${hint}"
  else
    printf 'MISSING (bootstrap): %s\nInstall hint: %s\n' "${missing}" "${hint}" >&2
  fi
  exit 1
}

bootstrap_check() {
  local json_mode="$1"
  local missing=""
  local tool
  local hint
  for tool in readlink diff ln cp mv mkdir date git python3; do
    if ! command -v "${tool}" >/dev/null 2>&1; then
      if [ -z "${missing}" ]; then
        missing="${tool}"
      else
        missing="${missing}, ${tool}"
      fi
    fi
  done
  hint="$(detect_os_hint)"
  if [ -n "${missing}" ]; then
    emit_bootstrap_failure "${missing}" "${hint}" "${json_mode}"
  fi
  if ! python3 -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 9) else 1)' >/dev/null 2>&1; then
    emit_bootstrap_failure "python3>=3.9" "${hint}" "${json_mode}"
  fi
}

main() {
  local arg
  local json_mode=0
  for arg in "$@"; do
    case "${arg}" in
      -h|--help)
        show_usage
        exit 0
        ;;
    esac
  done
  if is_json_requested "$@"; then
    json_mode=1
  fi
  bootstrap_check "${json_mode}"
  local script_dir bundle_dir
  script_dir="$(resolve_script_dir)"
  bundle_dir="$(cd -P "${script_dir}/.." && pwd)"
  exec python3 "${script_dir}/check_prerequisites.py" --bundle-dir "${bundle_dir}" "$@"
}

main "$@"

#!/usr/bin/env bash
set -euo pipefail

resolve_bundle_dir() {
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

show_global_usage() {
  cat <<'EOF'
Usage: harness.sh <command> [options]

Commands:
  install        Deploy bundle rules/skills/scripts from manifest.json (offline by default)
  sync           Audit or export local config back into harness-bundle/ (--local --diff by default)
  check          Read-only offline audit of bundle, guard, and third-party skills
  prereqs        Detailed prerequisite preflight with pure-Bash bootstrap
  install-tools  Plan, emit Dockerfile script, or install manifest.json tool dependencies

Run 'harness.sh <command> --help' for command-specific options.
EOF
}

show_prereqs_usage() {
  cat <<'EOF'
Usage: harness.sh prereqs [--profile <csv|all>] [--runtime] [--json] [--print-install] [--os <auto|macos|ubuntu>] [--manifest <path>] [--bundle-dir <path>] [--strict-warnings]
EOF
}

show_install_tools_usage() {
  cat <<'EOF'
Usage: harness.sh install-tools [--profile <csv|all>] [--os <auto|macos|ubuntu>] [--dry-run|--emit-script|--apply] [--force] [--manifest <path>] [--bundle-dir <path>] [--json]
EOF
}

has_flag() {
  local needle="$1"
  shift
  local arg
  for arg in "$@"; do
    if [ "${arg}" = "${needle}" ]; then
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

check_python_version() {
  local hint="$1"
  local json_mode="$2"
  if ! command -v python3 >/dev/null 2>&1; then
    emit_bootstrap_failure "python3>=3.9" "${hint}" "${json_mode}"
  fi
  if ! python3 -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 9) else 1)' >/dev/null 2>&1; then
    emit_bootstrap_failure "python3>=3.9" "${hint}" "${json_mode}"
  fi
}

bootstrap_check() {
  local json_mode="$1"
  local missing=""
  local tool
  local hint
  for tool in readlink diff ln cp mv mkdir date git; do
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
  check_python_version "${hint}" "${json_mode}"
}

needs_full_bootstrap() {
  local subcmd="$1"
  shift
  if has_flag "-h" "$@" || has_flag "--help" "$@"; then
    return 1
  fi
  case "${subcmd}" in
    prereqs) return 0 ;;
    install)
      if has_flag "--check-deps" "$@" || has_flag "--all" "$@"; then
        return 0
      fi
      ;;
    check)
      if has_flag "--deps" "$@"; then
        return 0
      fi
      ;;
  esac
  return 1
}

main() {
  if [ $# -eq 0 ]; then
    show_global_usage >&2
    exit 2
  fi
  local subcmd="$1"
  shift
  case "${subcmd}" in
    -h|--help|help)
      show_global_usage
      exit 0
      ;;
    prereqs)
      if has_flag "-h" "$@" || has_flag "--help" "$@"; then
        show_prereqs_usage
        exit 0
      fi
      local json_mode=0
      if has_flag "--json" "$@"; then
        json_mode=1
      fi
      bootstrap_check "${json_mode}"
      local bundle_dir
      bundle_dir="$(resolve_bundle_dir)"
      exec python3 "${bundle_dir}/scripts/check_prerequisites.py" --bundle-dir "${bundle_dir}" "$@"
      ;;
    install-tools)
      if has_flag "-h" "$@" || has_flag "--help" "$@"; then
        show_install_tools_usage
        exit 0
      fi
      local json_mode=0
      if has_flag "--json" "$@"; then
        json_mode=1
      fi
      bootstrap_check "${json_mode}"
      local bundle_dir
      bundle_dir="$(resolve_bundle_dir)"
      exec python3 "${bundle_dir}/scripts/install_tools.py" --bundle-dir "${bundle_dir}" "$@"
      ;;
    install|sync|check)
      local json_mode=0
      if has_flag "--json" "$@"; then
        json_mode=1
      fi
      if needs_full_bootstrap "${subcmd}" "$@"; then
        bootstrap_check "${json_mode}"
      elif ! has_flag "-h" "$@" && ! has_flag "--help" "$@"; then
        check_python_version "$(detect_os_hint)" "${json_mode}"
      fi
      local bundle_dir
      bundle_dir="$(resolve_bundle_dir)"
      exec python3 "${bundle_dir}/scripts/harness_cli.py" --bundle-dir "${bundle_dir}" "${subcmd}" "$@"
      ;;
    *)
      echo "ERROR: unknown subcommand: ${subcmd}" >&2
      show_global_usage >&2
      exit 2
      ;;
  esac
}

main "$@"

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

main() {
  if ! command -v python3 >/dev/null 2>&1; then
    echo "ERROR: python3 is required to run sync_third_party_skills.sh" >&2
    exit 1
  fi
  local script_dir bundle_dir
  script_dir="$(resolve_script_dir)"
  bundle_dir="$(cd -P "${script_dir}/.." && pwd)"
  exec python3 "${script_dir}/sync_third_party_skills.py" --bundle-dir "${bundle_dir}" "$@"
}

main "$@"

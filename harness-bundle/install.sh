#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -P "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET_DIR="${GEMINI_CONFIG_DIR:-${HOME}/.gemini/config}"

INSTALL_MODE="symlink"
ACTION="install"
REPLACE=0
CHECK_DEPS=0
DEPS_PROFILE="core,bundle"
DEPS_MANIFEST=""
WITH_THIRD_PARTY_SKILLS=0
SKILLS_TARGET="${HOME}/.agents/skills"
TIMESTAMP="$(date +%Y%m%d%H%M%S)"
BACKUP_DIR=""
FAILED=0

MAPPINGS=()

load_manifest_mappings() {
  local manifest_path="${SCRIPT_DIR}/manifest.json"
  if ! command -v python3 >/dev/null 2>&1; then
    echo "ERROR: python3 is required to read ${manifest_path}" >&2
    exit 1
  fi
  if [[ ! -f "${manifest_path}" ]]; then
    echo "ERROR: manifest not found: ${manifest_path}" >&2
    exit 1
  fi
  local line
  while IFS= read -r line; do
    if [[ -n "${line}" ]]; then
      MAPPINGS+=("${line}")
    fi
  done < <(python3 -c '
import json, sys
data = json.load(open(sys.argv[1], encoding="utf-8"))
for section in ("rules", "skills", "scripts"):
    for item in data.get(section, []):
        print(item["source"] + ":" + section + "/" + item["name"])
' "${manifest_path}")
  if [[ "${#MAPPINGS[@]}" -eq 0 ]]; then
    echo "ERROR: no entries found in ${manifest_path}" >&2
    exit 1
  fi
}

usage() {
  echo "Usage: $(basename "$0") [--mode symlink|copy] [--target <dir>] [--check|--dry-run] [--replace] [--check-deps] [--deps-profile <csv|all>] [--deps-manifest <path>] [--with-third-party-skills] [--skills-target <dir>]"
}

parse_args() {
  while [[ $# -gt 0 ]]; do
    case "$1" in
      --mode) INSTALL_MODE="${2:-}"; shift 2 ;;
      --target) TARGET_DIR="${2:-}"; shift 2 ;;
      --check) ACTION="check"; shift ;;
      --dry-run) ACTION="dry-run"; shift ;;
      --replace) REPLACE=1; shift ;;
      --check-deps) CHECK_DEPS=1; shift ;;
      --deps-profile) DEPS_PROFILE="${2:-}"; shift 2 ;;
      --deps-manifest) DEPS_MANIFEST="${2:-}"; shift 2 ;;
      --with-third-party-skills) WITH_THIRD_PARTY_SKILLS=1; shift ;;
      --skills-target) SKILLS_TARGET="${2:-}"; shift 2 ;;
      -h|--help) usage; exit 0 ;;
      *) echo "ERROR: unknown option: $1" >&2; usage >&2; exit 2 ;;
    esac
  done
  if [[ "${INSTALL_MODE}" != "symlink" && "${INSTALL_MODE}" != "copy" ]]; then
    echo "ERROR: invalid --mode '${INSTALL_MODE}' (expected symlink or copy)" >&2
    exit 2
  fi
}

resolve_src() {
  local rel="$1"
  local full="${SCRIPT_DIR}/${rel}"
  if [[ ! -e "${full}" ]]; then
    echo ""
    return 0
  fi
  local dir base
  dir="$(cd -P "$(dirname "${full}")" && pwd)"
  base="$(basename "${full}")"
  echo "${dir}/${base}"
}

backup_entry() {
  local dest="$1"
  local rel="$2"
  if [[ -z "${BACKUP_DIR}" ]]; then
    BACKUP_DIR="${TARGET_DIR}/.backup-${TIMESTAMP}"
  fi
  mkdir -p "${BACKUP_DIR}/$(dirname "${rel}")"
  mv "${dest}" "${BACKUP_DIR}/${rel}"
  echo "BACKUP: ${dest} -> ${BACKUP_DIR}/${rel}"
}

check_entry() {
  local src="$1"
  local dest="$2"
  local rel="$3"
  if [[ "${INSTALL_MODE}" == "symlink" ]]; then
    if [[ -L "${dest}" && "$(readlink "${dest}")" == "${src}" ]]; then
      echo "OK: ${rel} -> ${src}"
      return 0
    fi
    echo "DRIFT: ${rel} (expected symlink -> ${src})" >&2
    FAILED=1
    return 0
  fi
  if [[ -d "${src}" && -d "${dest}" ]] && diff -rq "${src}" "${dest}" >/dev/null; then
    echo "OK: ${rel} (copy matches)"
  elif [[ -f "${src}" && -f "${dest}" ]] && diff -q "${src}" "${dest}" >/dev/null; then
    echo "OK: ${rel} (copy matches)"
  else
    echo "DRIFT: ${rel} (missing or differs from ${src})" >&2
    FAILED=1
  fi
}

prepare_dest() {
  local dest="$1"
  local rel="$2"
  if [[ -e "${dest}" && ! -L "${dest}" ]]; then
    if [[ "${REPLACE}" -ne 1 ]]; then
      echo "REFUSED: ${dest} exists and is not a symlink (use --replace to back up)" >&2
      FAILED=1
      return 1
    fi
    backup_entry "${dest}" "${rel}"
  fi
  mkdir -p "$(dirname "${dest}")"
  return 0
}

apply_symlink() {
  local src="$1"
  local dest="$2"
  local rel="$3"
  if [[ -L "${dest}" && "$(readlink "${dest}")" == "${src}" ]]; then
    echo "OK: ${rel} (already linked)"
    return 0
  fi
  prepare_dest "${dest}" "${rel}" || return 0
  ln -sfn "${src}" "${dest}"
  echo "LINKED: ${rel} -> ${src}"
}

apply_copy() {
  local src="$1"
  local dest="$2"
  local rel="$3"
  if [[ -e "${dest}" && "${REPLACE}" -ne 1 ]]; then
    echo "REFUSED: ${dest} already exists (use --replace to back up)" >&2
    FAILED=1
    return 0
  fi
  if [[ -e "${dest}" || -L "${dest}" ]]; then
    backup_entry "${dest}" "${rel}"
  fi
  mkdir -p "$(dirname "${dest}")"
  cp -R "${src}" "${dest}"
  echo "COPIED: ${rel} -> ${dest}"
}

process_mapping() {
  local mapping="$1"
  local src_rel="${mapping%%:*}"
  local dst_rel="${mapping#*:}"
  local src dest
  src="$(resolve_src "${src_rel}")"
  dest="${TARGET_DIR}/${dst_rel}"
  if [[ -z "${src}" ]]; then
    echo "MISSING_SRC: ${SCRIPT_DIR}/${src_rel}" >&2
    FAILED=1
    return 0
  fi
  case "${ACTION}" in
    check) check_entry "${src}" "${dest}" "${dst_rel}" ;;
    dry-run) echo "DRY-RUN (${INSTALL_MODE}): ${src} -> ${dest}" ;;
    install)
      if [[ "${INSTALL_MODE}" == "symlink" ]]; then
        apply_symlink "${src}" "${dest}" "${dst_rel}"
      else
        apply_copy "${src}" "${dest}" "${dst_rel}"
      fi
      ;;
  esac
}

run_check_deps() {
  local args=("--profile" "${DEPS_PROFILE}")
  if [[ -n "${DEPS_MANIFEST}" ]]; then
    args+=("--manifest" "${DEPS_MANIFEST}")
  fi
  "${SCRIPT_DIR}/scripts/check_prerequisites.sh" "${args[@]}"
}

run_third_party_skills() {
  local args=("--target" "${SKILLS_TARGET}")
  case "${ACTION}" in
    check) args=("--check" "${args[@]}") ;;
    dry-run) args=("--install" "--dry-run" "${args[@]}") ;;
    install) args=("--install" "${args[@]}") ;;
  esac
  if ! "${SCRIPT_DIR}/scripts/sync_third_party_skills.sh" "${args[@]}"; then
    FAILED=1
  fi
}

main() {
  parse_args "$@"
  if [[ "${CHECK_DEPS}" -eq 1 ]]; then
    run_check_deps
  fi
  load_manifest_mappings
  for entry in "${MAPPINGS[@]}"; do
    process_mapping "${entry}"
  done
  if [[ "${WITH_THIRD_PARTY_SKILLS}" -eq 1 ]]; then
    run_third_party_skills
  fi
  exit "${FAILED}"
}

main "$@"

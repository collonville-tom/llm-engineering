#!/usr/bin/env python3
"""Verify synchronization between ~/.gemini/config and harness-bundle/.

Supports:
- --check : CLI check, exits 0 when synchronized or 1 on drift.
- --hook  : Antigravity PreToolUse/Stop hook (strict camelCase JSON).
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

BUNDLE_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BUNDLE_DIR.parent
MANIFEST_PATH = BUNDLE_DIR / "manifest.json"
CONFIG_DIR = Path(os.environ.get("GEMINI_CONFIG_DIR", str(Path.home() / ".gemini" / "config")))
AGENTS_SKILLS_DIR = Path(os.environ.get("AGENTS_SKILLS_DIR", str(Path.home() / ".agents" / "skills")))
LOCAL_EXCLUSIONS_PATH = CONFIG_DIR / ".harness-bundle-local.json"

MANAGED_SUBDIRS = ("rules", "skills", "scripts")
OPENSPEC_BASE_SKILLS = {
    "openspec",
    "openspec-apply-change",
    "openspec-archive-change",
    "openspec-explore",
    "openspec-propose",
    "openspec-sync-specs",
    "openspec-update-change",
}


def load_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def load_exclusions() -> dict[str, set[str]]:
    data = load_json(LOCAL_EXCLUSIONS_PATH)
    return {
        "hooks": set(data.get("localHooks", [])),
        "mcps": set(data.get("localMcpServers", [])),
        "rules": set(data.get("localRules", [])),
        "skills": set(data.get("localSkills", [])),
        "scripts": set(data.get("localScripts", [])),
    }


def resolve_expected_source(source_rel: str) -> Path:
    return (BUNDLE_DIR / source_rel).resolve()


def check_manifest_entries(manifest: dict[str, Any]) -> tuple[list[str], dict[str, set[str]]]:
    drift: list[str] = []
    expected: dict[str, set[str]] = {sub: set() for sub in MANAGED_SUBDIRS}
    for sub in MANAGED_SUBDIRS:
        for entry in manifest.get(sub, []):
            name = entry["name"]
            expected[sub].add(name)
            src = resolve_expected_source(entry["source"])
            dest = CONFIG_DIR / sub / name
            if not dest.is_symlink() or dest.resolve() != src:
                drift.append(f"{sub}/{name} doit être un symlink vers {src}")
    return drift, expected


def get_openspec_base_skills(manifest: dict[str, Any] | None = None) -> set[str]:
    section = (manifest or {}).get("openspecBaseSkills")
    if isinstance(section, dict) and isinstance(section.get("skills"), list):
        return {str(name) for name in section["skills"] if name}
    return OPENSPEC_BASE_SKILLS


def check_unmanaged_entries(
    expected: dict[str, set[str]],
    exclusions: dict[str, set[str]],
    base_skills: set[str] | None = None,
) -> list[str]:
    labels = {"rules": "règle non gérée", "skills": "skill non géré", "scripts": "script non géré"}
    skills_allow = base_skills if base_skills is not None else OPENSPEC_BASE_SKILLS
    drift: list[str] = []
    for sub in MANAGED_SUBDIRS:
        sub_dir = CONFIG_DIR / sub
        if not sub_dir.is_dir():
            continue
        for entry in sorted(sub_dir.iterdir()):
            if entry.name.startswith(".") or entry.name in exclusions[sub]:
                continue
            if sub == "skills" and entry.name in skills_allow:
                continue
            if entry.name not in expected[sub]:
                drift.append(f"{labels[sub]} : {sub}/{entry.name}")
    return drift


def check_template_keys(local_hooks: set[str], local_mcps: set[str]) -> list[str]:
    drift: list[str] = []
    live_hooks = set(load_json(CONFIG_DIR / "hooks.json").keys()) - local_hooks
    tpl_hooks = set(load_json(BUNDLE_DIR / "templates" / "hooks.template.json").keys())
    for name in sorted(live_hooks - tpl_hooks):
        drift.append(f"hook absent de templates/hooks.template.json : {name}")
    live_mcps = set(load_json(CONFIG_DIR / "mcp_config.json").get("mcpServers", {}).keys()) - local_mcps
    tpl_mcps = set(load_json(BUNDLE_DIR / "templates" / "mcp_config.template.json").get("mcpServers", {}).keys())
    for name in sorted(live_mcps - tpl_mcps):
        drift.append(f"serveur MCP absent de templates/mcp_config.template.json : {name}")
    return drift


def collect_drift() -> list[str]:
    if not MANIFEST_PATH.is_file():
        return []
    manifest = load_json(MANIFEST_PATH)
    exclusions = load_exclusions()
    drift, expected = check_manifest_entries(manifest)
    drift.extend(check_unmanaged_entries(expected, exclusions, get_openspec_base_skills(manifest)))
    drift.extend(check_template_keys(exclusions["hooks"], exclusions["mcps"]))
    return drift


def is_managed_symlink(target: Path, subdir_root: Path) -> bool:
    current = target
    while current != subdir_root and current.parent != current:
        if current.is_symlink():
            try:
                current.resolve().relative_to(REPO_DIR.resolve())
                return True
            except ValueError:
                return False
        current = current.parent
    return False


def deny_response(reason: str) -> dict[str, str]:
    return {"decision": "deny", "reason": reason}


def check_immutable_skill_target(target: Path) -> dict[str, Any] | None:
    try:
        target.relative_to(AGENTS_SKILLS_DIR)
        return deny_response(
            "Les skills tiers et OpenSpec sous ~/.agents/skills/ sont en lecture seule : "
            "ne jamais modifier un skill externe directement (utiliser une règle/surcouche "
            "dans harness-bundle/ ou openspec/config.yaml)."
        )
    except ValueError:
        return None


def check_managed_subdir_target(
    target: Path,
    sub: str,
    base_skills: set[str] | None = None,
) -> dict[str, Any] | None:
    skills_allow = base_skills if base_skills is not None else OPENSPEC_BASE_SKILLS
    sub_root = CONFIG_DIR / sub
    try:
        rel = target.relative_to(sub_root)
    except ValueError:
        return None
    if sub == "skills" and rel.parts and rel.parts[0] in skills_allow:
        return deny_response(
            "Les skills de base générés par la CLI openspec sont en lecture seule : "
            "ne jamais les éditer (utiliser une règle/surcouche dans harness-bundle/ "
            "ou openspec/config.yaml)."
        )
    if is_managed_symlink(target, sub_root):
        return {}
    return deny_response(
        "Modifiez ou créez d'abord dans harness-bundle/ puis liez via "
        "~/.gemini/config/scripts/harness.sh install (ou exportez via "
        "harness.sh sync --diff / --apply, cf. règle harness-bundle-sync)."
    )


def handle_pre_tool_use(payload: dict[str, Any]) -> dict[str, Any]:
    args = payload.get("toolCall", {}).get("args", {})
    raw_path = args.get("Path") or args.get("path") or ""
    if not raw_path:
        return {}
    target = Path(raw_path).expanduser()
    immutable = check_immutable_skill_target(target)
    if immutable is not None:
        return immutable
    base_skills = get_openspec_base_skills(load_json(MANIFEST_PATH))
    for sub in MANAGED_SUBDIRS:
        verdict = check_managed_subdir_target(target, sub, base_skills)
        if verdict is not None:
            return verdict
    return {}


def handle_stop(payload: dict[str, Any]) -> dict[str, Any]:
    if payload.get("terminationReason") != "NO_TOOL_CALL":
        return {}
    if payload.get("continuationActive"):
        return {}
    drift = collect_drift()
    if not drift:
        return {}
    lines = "\n".join(f"- {item}" for item in drift)
    return {
        "decision": "continue",
        "reason": (
            f"Dérive détectée avec harness-bundle :\n{lines}\n"
            "Exécute ~/.gemini/config/scripts/harness.sh sync --diff puis --apply "
            "(contrôle anti-secrets et anti-chemins personnels intégré), puis vérifie "
            "avec ~/.gemini/config/scripts/harness.sh check."
        ),
    }


def run_hook() -> int:
    if not MANIFEST_PATH.is_file():
        print("{}")
        return 0
    try:
        payload = json.load(sys.stdin)
    except Exception:
        print("{}")
        return 0
    event = payload.get("hookEventName", "")
    if event == "PreToolUse":
        out = handle_pre_tool_use(payload)
    elif event == "Stop":
        out = handle_stop(payload)
    else:
        out = {}
    print(json.dumps(out, ensure_ascii=False))
    return 0


def run_check() -> int:
    drift = collect_drift()
    if not drift:
        print("OK: harness-bundle synchronisé.")
        return 0
    for item in drift:
        print(f"DRIFT: {item}", file=sys.stderr)
    print(
        "HINT: exécute ~/.gemini/config/scripts/harness.sh sync --diff puis --apply.",
        file=sys.stderr,
    )
    return 1


def main() -> int:
    if "--hook" in sys.argv[1:]:
        return run_hook()
    return run_check()


if __name__ == "__main__":
    raise SystemExit(main())

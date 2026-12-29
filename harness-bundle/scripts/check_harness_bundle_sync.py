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
LOCAL_EXCLUSIONS_PATH = CONFIG_DIR / ".harness-bundle-local.json"

MANAGED_SUBDIRS = ("rules", "skills", "scripts")
OPENSPEC_BASE_SKILLS = {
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


def load_exclusions() -> tuple[set[str], set[str]]:
    data = load_json(LOCAL_EXCLUSIONS_PATH)
    hooks = set(data.get("localHooks", []))
    mcps = set(data.get("localMcpServers", []))
    return hooks, mcps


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


def check_unmanaged_entries(expected: dict[str, set[str]]) -> list[str]:
    drift: list[str] = []
    for name_path in sorted((CONFIG_DIR / "rules").glob("*.md")):
        if name_path.name not in expected["rules"]:
            drift.append(f"règle non gérée : rules/{name_path.name}")
    skills_dir = CONFIG_DIR / "skills"
    if skills_dir.is_dir():
        for entry in sorted(skills_dir.iterdir()):
            if entry.name.startswith(".") or entry.name in OPENSPEC_BASE_SKILLS:
                continue
            if entry.name not in expected["skills"]:
                drift.append(f"skill non géré : skills/{entry.name}")
    scripts_dir = CONFIG_DIR / "scripts"
    if scripts_dir.is_dir():
        for entry in sorted(scripts_dir.iterdir()):
            if not entry.name.startswith(".") and entry.name not in expected["scripts"]:
                drift.append(f"script non géré : scripts/{entry.name}")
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
    local_hooks, local_mcps = load_exclusions()
    drift, expected = check_manifest_entries(manifest)
    drift.extend(check_unmanaged_entries(expected))
    drift.extend(check_template_keys(local_hooks, local_mcps))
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


def handle_pre_tool_use(payload: dict[str, Any]) -> dict[str, Any]:
    args = payload.get("toolCall", {}).get("args", {})
    raw_path = args.get("Path") or args.get("path") or ""
    if not raw_path:
        return {}
    target = Path(raw_path).expanduser()
    for sub in MANAGED_SUBDIRS:
        sub_root = CONFIG_DIR / sub
        try:
            rel = target.relative_to(sub_root)
        except ValueError:
            continue
        if sub == "skills" and rel.parts and rel.parts[0] in OPENSPEC_BASE_SKILLS:
            return {}
        if is_managed_symlink(target, sub_root):
            return {}
        return {
            "decision": "deny",
            "reason": (
                "Modifiez ou créez d'abord dans harness-bundle/ puis liez via "
                "install.sh (cf. règle harness-bundle-sync)."
            ),
        }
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
            "Synchronise llm-engineering/harness-bundle/ (manifest.json, install.sh, "
            "templates/) puis vérifie avec install.sh --check."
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
    return 1


def main() -> int:
    if "--hook" in sys.argv[1:]:
        return run_hook()
    return run_check()


if __name__ == "__main__":
    raise SystemExit(main())

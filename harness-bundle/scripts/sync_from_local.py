#!/usr/bin/env python3
"""Audit and export local agent config overrides back into harness-bundle/.

Modes:
- --diff (default): read-only report of non-symlink entries, overrides, external
  or missing symlinks, and unmanaged hook/MCP keys. Exits 0 if clean, 1 on drift.
- --apply: safely exports clean items into harness-bundle/, updates manifest.json
  and sanitized templates, backs up replaced local entries, and creates symlinks.
  Refuses any item containing secrets, forbidden files, personal paths, or
  external symlinks.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass, field
from datetime import datetime
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import sys
from typing import Any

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
IGNORE_NAMES = {"__pycache__", ".DS_Store"}
IGNORE_SUFFIXES = (".pyc",)
EXTRA_FORBIDDEN_NAMES = {
    "hosts.yml",
    "hooks.json",
    "mcp_config.json",
    "config.json",
    ".harness-bundle-local.json",
    "cookies",
    "cookies.sqlite",
    "login data",
    "auth.json",
    "tokens.json",
}
PERSONAL_PATH_RE = re.compile(r"(?:/Users/|/home/)[A-Za-z0-9._-]+/")
SENSITIVE_KEY_RE = re.compile(
    r"(?i)(authorization|token|secret|password|passwd|api[_-]?key|bearer|cookie|credential)"
)
AUTH_SCHEME_RE = re.compile(r"^(Basic|Bearer|Token)\s+.+$", re.IGNORECASE)
PLACEHOLDER_RE = re.compile(r"^\$\{[A-Z0-9_]+\}$")


@dataclass
class DriftItem:
    kind: str
    category: str
    name: str
    local_path: str
    bundle_rel: str
    detail: str
    blocked_reasons: list[str] = field(default_factory=list)
    applied_action: str = ""
    sanitized_payload: Any = field(default=None, repr=False)


@dataclass
class SyncReport:
    mode: str
    source_dir: str
    bundle_dir: str
    items: list[DriftItem] = field(default_factory=list)
    blocked: list[DriftItem] = field(default_factory=list)
    backup_dir: str = ""


def load_json_safe(path: Path) -> dict[str, Any]:
    try:
        if not path.is_file():
            return {}
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def save_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def load_manifest(bundle_dir: Path) -> dict[str, Any]:
    manifest_path = bundle_dir / "manifest.json"
    if not manifest_path.is_file():
        raise ValueError(f"Manifest not found: {manifest_path}")
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in {manifest_path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"Manifest {manifest_path} must be a JSON object.")
    return data


def load_local_exclusions(source_dir: Path) -> dict[str, set[str]]:
    data = load_json_safe(source_dir / ".harness-bundle-local.json")
    return {
        "hooks": set(data.get("localHooks", [])),
        "mcps": set(data.get("localMcpServers", [])),
        "rules": set(data.get("localRules", [])),
        "skills": set(data.get("localSkills", [])),
        "scripts": set(data.get("localScripts", [])),
    }


def load_secret_scanner(bundle_dir: Path) -> Any:
    scanner_path = (
        bundle_dir / "skills" / "commit-secret-check" / "scripts" / "check_staged_secrets.py"
    )
    if not scanner_path.is_file():
        raise ValueError(f"Secret scanner not found: {scanner_path}")
    spec = importlib.util.spec_from_file_location("check_staged_secrets", str(scanner_path))
    if spec is None or spec.loader is None:
        raise ValueError(f"Could not load secret scanner: {scanner_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def is_ignored_name(name: str) -> bool:
    return name in IGNORE_NAMES or name.endswith(IGNORE_SUFFIXES)


def is_extra_forbidden(rel_label: str) -> str | None:
    lower = Path(rel_label).name.lower()
    if lower in EXTRA_FORBIDDEN_NAMES:
        return f"Fichier local/sensible interdit à l'export : {rel_label}"
    return None


def scan_text_lines(text: str, rel_label: str, scanner: Any) -> list[str]:
    findings: list[str] = []
    for idx, line in enumerate(text.splitlines(), start=1):
        findings.extend(scanner.scan_added_line(rel_label, idx, line))
        if PERSONAL_PATH_RE.search(line):
            findings.append(
                f"{rel_label}:{idx} — Chemin personnel absolu détecté (remplacer par ${{HOME}} ou chemin relatif)"
            )
    return list(dict.fromkeys(findings))


def scan_file_for_export(file_path: Path, rel_label: str, scanner: Any) -> list[str]:
    blocked: list[str] = []
    extra = is_extra_forbidden(rel_label)
    if extra:
        blocked.append(extra)
    forbidden = scanner.is_forbidden_filename(rel_label)
    if forbidden:
        blocked.append(forbidden)
    if blocked:
        return blocked
    try:
        raw = file_path.read_bytes()
    except OSError as exc:
        return [f"{rel_label} — Lecture impossible : {exc}"]
    if b"\x00" in raw[:4096]:
        return []
    text = raw.decode("utf-8", errors="ignore")
    return scan_text_lines(text, rel_label, scanner)


def is_within_dir(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except (ValueError, OSError):
        return False


def scan_path_for_export(target: Path, rel_prefix: str, scanner: Any) -> list[str]:
    if target.is_file():
        return scan_file_for_export(target, rel_prefix, scanner)
    if not target.is_dir():
        return [f"{rel_prefix} — Type de fichier non pris en charge"]
    findings: list[str] = []
    for root, dirs, files in os.walk(target, followlinks=False):
        dirs[:] = sorted(d for d in dirs if not is_ignored_name(d))
        root_path = Path(root)
        for name in sorted(files):
            if is_ignored_name(name):
                continue
            entry = root_path / name
            rel = f"{rel_prefix}/{entry.relative_to(target).as_posix()}"
            if entry.is_symlink() and not is_within_dir(entry, target):
                findings.append(f"{rel} — Symlink interne pointant hors du dossier")
                continue
            findings.extend(scan_file_for_export(entry, rel, scanner))
    return list(dict.fromkeys(findings))


def iter_local_entries(subdir_path: Path, sub: str, exclusions: dict[str, set[str]]) -> list[Path]:
    if not subdir_path.is_dir():
        return []
    excluded = exclusions.get(sub, set())
    entries: list[Path] = []
    for entry in sorted(subdir_path.iterdir()):
        if entry.name.startswith(".") or is_ignored_name(entry.name):
            continue
        if sub == "skills" and entry.name in OPENSPEC_BASE_SKILLS:
            continue
        if entry.name in excluded:
            continue
        entries.append(entry)
    return entries


def collect_tree_snapshot(root: Path) -> dict[str, bytes]:
    snapshot: dict[str, bytes] = {}
    for dirpath, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = sorted(d for d in dirs if not is_ignored_name(d))
        base = Path(dirpath)
        for fname in sorted(files):
            if is_ignored_name(fname):
                continue
            fpath = base / fname
            rel = fpath.relative_to(root).as_posix()
            snapshot[rel] = fpath.read_bytes()
    return snapshot


def dirs_or_files_equal(left: Path, right: Path) -> bool:
    try:
        if left.is_file() and right.is_file():
            return left.read_bytes() == right.read_bytes()
        if left.is_dir() and right.is_dir():
            return collect_tree_snapshot(left) == collect_tree_snapshot(right)
    except OSError:
        return False
    return False


def build_manifest_map(manifest: dict[str, Any]) -> dict[str, dict[str, str]]:
    mapping: dict[str, dict[str, str]] = {}
    for sub in MANAGED_SUBDIRS:
        mapping[sub] = {item["name"]: item["source"] for item in manifest.get(sub, [])}
    return mapping


def inspect_symlink_entry(
    entry: Path, sub: str, bundle_rel: str, expected_src: Path, repo_dir: Path, managed: dict[str, str]
) -> DriftItem | None:
    if entry.name in managed and entry.exists() and entry.resolve() == expected_src:
        return None
    if not entry.exists() or not is_within_dir(entry, repo_dir):
        return DriftItem(
            "EXTERNAL_SYMLINK",
            sub,
            entry.name,
            str(entry),
            bundle_rel,
            "Symlink externe ou cassé (action manuelle requise)",
            ["Symlink externe ou cassé : refus de copie aveugle."],
        )
    return DriftItem(
        "MISSING_SYMLINK",
        sub,
        entry.name,
        str(entry),
        bundle_rel,
        f"Symlink décalé (attendu -> {expected_src})",
    )


def inspect_local_entry(
    entry: Path, sub: str, bundle_dir: Path, repo_dir: Path, managed: dict[str, str], scanner: Any
) -> DriftItem | None:
    bundle_rel = managed.get(entry.name, f"{sub}/{entry.name}")
    expected_src = (bundle_dir / bundle_rel).resolve()
    if entry.is_symlink():
        return inspect_symlink_entry(entry, sub, bundle_rel, expected_src, repo_dir, managed)
    reasons = scan_path_for_export(entry, bundle_rel, scanner)
    if entry.name in managed:
        equal = dirs_or_files_equal(entry, expected_src)
        detail = "Copie locale identique au dépôt" if equal else "Surcharge locale différente du dépôt"
        return DriftItem("ADOPT_OVERRIDE", sub, entry.name, str(entry), bundle_rel, detail, reasons)
    return DriftItem("NEW_EXPORT", sub, entry.name, str(entry), bundle_rel, "Nouvel élément non suivi", reasons)


def inspect_managed_subdir(
    sub: str,
    source_dir: Path,
    bundle_dir: Path,
    repo_dir: Path,
    managed: dict[str, str],
    exclusions: dict[str, set[str]],
    scanner: Any,
) -> list[DriftItem]:
    items: list[DriftItem] = []
    subdir_path = source_dir / sub
    seen: set[str] = set()
    for entry in iter_local_entries(subdir_path, sub, exclusions):
        seen.add(entry.name)
        item = inspect_local_entry(entry, sub, bundle_dir, repo_dir, managed, scanner)
        if item is not None:
            items.append(item)
    excluded = exclusions.get(sub, set())
    for name, bundle_rel in sorted(managed.items()):
        if name not in seen and name not in excluded:
            items.append(DriftItem("MISSING_SYMLINK", sub, name, str(subdir_path / name), bundle_rel, "Symlink absent en local"))
    return items


def to_env_token(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", text).strip("_").upper()


def sanitize_string(
    value: str,
    home_str: str,
    env_prefix: str,
    key_hint: str,
    mask_url: bool,
) -> str:
    if PLACEHOLDER_RE.match(value.strip()):
        return value
    cleaned = value.replace(home_str, "${HOME}") if home_str else value
    if key_hint and SENSITIVE_KEY_RE.search(key_hint):
        var_name = f"{env_prefix}_{to_env_token(key_hint)}"
        auth_match = AUTH_SCHEME_RE.match(cleaned.strip())
        if auth_match:
            return f"{auth_match.group(1)} ${{{var_name}}}"
        return f"${{{var_name}}}"
    if mask_url and key_hint.lower() == "url":
        return f"${{{env_prefix}_URL}}"
    return cleaned


def sanitize_structure(
    obj: Any,
    home_str: str,
    env_prefix: str,
    key_hint: str = "",
    mask_urls: bool = False,
) -> Any:
    if isinstance(obj, str):
        return sanitize_string(obj, home_str, env_prefix, key_hint, mask_urls)
    if isinstance(obj, list):
        return [sanitize_structure(item, home_str, env_prefix, key_hint, mask_urls) for item in obj]
    if isinstance(obj, dict):
        return {
            key: sanitize_structure(val, home_str, env_prefix, str(key), mask_urls)
            for key, val in obj.items()
        }
    return obj


def build_template_item(
    kind: str, category: str, template_rel: str, key: str, raw_val: Any, home_str: str, scanner: Any, mask_urls: bool
) -> DriftItem:
    prefix = to_env_token(key) or "ITEM"
    sanitized = sanitize_structure(raw_val, home_str, prefix, mask_urls=mask_urls)
    serialized = json.dumps({key: sanitized}, indent=2, ensure_ascii=False)
    reasons = scan_text_lines(serialized, template_rel, scanner)
    detail = f"Entrée absente de {template_rel} (export assaini)"
    return DriftItem(kind, category, key, template_rel, template_rel, detail, reasons, sanitized_payload=sanitized)


def inspect_template_section(
    kind: str, category: str, template_rel: str, live_map: dict[str, Any], tpl_map: dict[str, Any], excluded: set[str], scanner: Any, mask_urls: bool
) -> list[DriftItem]:
    home_str = str(Path.home())
    missing_keys = sorted(set(live_map.keys()) - set(tpl_map.keys()) - excluded)
    return [
        build_template_item(kind, category, template_rel, key, live_map[key], home_str, scanner, mask_urls)
        for key in missing_keys
    ]


def inspect_templates(source_dir: Path, bundle_dir: Path, exclusions: dict[str, set[str]], scanner: Any) -> list[DriftItem]:
    live_mcps = load_json_safe(source_dir / "mcp_config.json").get("mcpServers", {})
    tpl_mcps = load_json_safe(bundle_dir / "templates" / "mcp_config.template.json").get("mcpServers", {})
    sections = (
        ("UNMANAGED_HOOK", "hooks", "templates/hooks.template.json", load_json_safe(source_dir / "hooks.json"), load_json_safe(bundle_dir / "templates" / "hooks.template.json"), exclusions["hooks"], False),
        ("UNMANAGED_MCP", "mcp", "templates/mcp_config.template.json", live_mcps if isinstance(live_mcps, dict) else {}, tpl_mcps if isinstance(tpl_mcps, dict) else {}, exclusions["mcps"], True),
    )
    items: list[DriftItem] = []
    for kind, category, rel, live_map, tpl_map, excluded, mask_urls in sections:
        items.extend(inspect_template_section(kind, category, rel, live_map, tpl_map, excluded, scanner, mask_urls))
    return items


def copy_clean_tree(src: Path, dest: Path) -> None:
    if src.is_file():
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
        return
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(
        src,
        dest,
        ignore=shutil.ignore_patterns(*sorted(IGNORE_NAMES), "*.pyc"),
    )


def backup_and_symlink(local_path: Path, expected_src: Path, backup_root: Path, rel: str) -> None:
    backup_dest = backup_root / rel
    backup_dest.parent.mkdir(parents=True, exist_ok=True)
    if local_path.exists() or local_path.is_symlink():
        shutil.move(str(local_path), str(backup_dest))
    local_path.parent.mkdir(parents=True, exist_ok=True)
    local_path.symlink_to(expected_src)


def ensure_manifest_entry(manifest: dict[str, Any], sub: str, name: str, bundle_rel: str) -> None:
    entries = manifest.setdefault(sub, [])
    if any(item["name"] == name for item in entries):
        return
    entries.append({"name": name, "source": bundle_rel})
    entries.sort(key=lambda item: item["name"])


def apply_template_item(item: DriftItem, bundle_dir: Path) -> str:
    tpl_path = bundle_dir / item.bundle_rel
    data = load_json_safe(tpl_path)
    if item.kind == "UNMANAGED_HOOK":
        data[item.name] = item.sanitized_payload
    else:
        servers = data.setdefault("mcpServers", {})
        servers[item.name] = item.sanitized_payload
    save_json(tpl_path, data)
    return f"merged sanitized entry into {item.bundle_rel}"


def apply_single_item(
    item: DriftItem,
    bundle_dir: Path,
    manifest: dict[str, Any],
    backup_root: Path,
) -> str:
    local_path = Path(item.local_path)
    target_src = (bundle_dir / item.bundle_rel).resolve()
    if item.kind in ("UNMANAGED_HOOK", "UNMANAGED_MCP"):
        return apply_template_item(item, bundle_dir)
    if item.kind == "MISSING_SYMLINK":
        if local_path.is_symlink():
            local_path.unlink()
        local_path.parent.mkdir(parents=True, exist_ok=True)
        local_path.symlink_to(target_src)
        return f"linked -> {target_src}"
    copy_clean_tree(local_path, target_src)
    ensure_manifest_entry(manifest, item.category, item.name, item.bundle_rel)
    backup_and_symlink(local_path, target_src, backup_root, f"{item.category}/{item.name}")
    return f"exported to {item.bundle_rel} and linked"


def parse_include_filter(raw: str | None) -> set[str] | None:
    if not raw:
        return None
    names = {part.strip() for part in raw.split(",") if part.strip()}
    return names or None


def collect_report(args: argparse.Namespace) -> tuple[SyncReport, dict[str, Any]]:
    bundle_dir = Path(args.bundle_dir).resolve()
    repo_dir = bundle_dir.parent
    source_dir = Path(args.source).expanduser().resolve()
    manifest = load_manifest(bundle_dir)
    exclusions = load_local_exclusions(source_dir)
    scanner = load_secret_scanner(bundle_dir)
    managed_map = build_manifest_map(manifest)
    items: list[DriftItem] = []
    for sub in MANAGED_SUBDIRS:
        items.extend(
            inspect_managed_subdir(sub, source_dir, bundle_dir, repo_dir, managed_map[sub], exclusions, scanner)
        )
    if not args.no_templates:
        items.extend(inspect_templates(source_dir, bundle_dir, exclusions, scanner))
    include = parse_include_filter(args.include)
    if include is not None:
        items = [item for item in items if item.name in include]
    mode = "apply" if args.apply else "diff"
    report = SyncReport(mode=mode, source_dir=str(source_dir), bundle_dir=str(bundle_dir), items=items)
    return report, manifest


def apply_report(report: SyncReport, manifest: dict[str, Any]) -> None:
    bundle_dir = Path(report.bundle_dir)
    timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
    backup_root = Path(report.source_dir) / f".backup-sync-{timestamp}"
    manifest_dirty = False
    backup_used = False
    for item in report.items:
        if item.blocked_reasons:
            report.blocked.append(item)
            continue
        item.applied_action = apply_single_item(item, bundle_dir, manifest, backup_root)
        if item.kind in ("NEW_EXPORT", "ADOPT_OVERRIDE"):
            manifest_dirty = True
            backup_used = True
    if manifest_dirty:
        save_json(bundle_dir / "manifest.json", manifest)
    if backup_used:
        report.backup_dir = str(backup_root)


def item_to_dict(item: DriftItem) -> dict[str, Any]:
    data = asdict(item)
    data.pop("sanitized_payload", None)
    return data


def format_json(report: SyncReport, ok: bool) -> str:
    payload = {
        "mode": report.mode,
        "ok": ok,
        "sourceDir": report.source_dir,
        "bundleDir": report.bundle_dir,
        "backupDir": report.backup_dir,
        "count": len(report.items),
        "blockedCount": len(report.blocked),
        "items": [item_to_dict(item) for item in report.items],
    }
    return json.dumps(payload, indent=2, ensure_ascii=False)


def format_text(report: SyncReport) -> str:
    if not report.items:
        return "OK: aucune dérive détectée (100 % symlinks valides et templates à jour)."
    lines = [f"MODE: {report.mode} | SOURCE: {report.source_dir}", ""]
    for item in report.items:
        status = "BLOCKED" if item.blocked_reasons else (item.applied_action or "DRIFT")
        lines.append(f"[{item.kind}] {item.category}/{item.name} — {item.detail} ({status})")
        for reason in item.blocked_reasons:
            lines.append(f"  ! {reason}")
    if report.backup_dir:
        lines.append(f"\nBACKUPS: {report.backup_dir}")
    if report.mode == "diff":
        lines.append("\nAstuce : relancez avec --apply pour exporter les éléments valides.")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    default_source = os.environ.get("GEMINI_CONFIG_DIR", str(Path.home() / ".gemini" / "config"))
    default_bundle = str(Path(__file__).resolve().parent.parent)
    parser = argparse.ArgumentParser(description="Audit and export local agent config into harness-bundle/.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--diff", action="store_true", help="Read-only drift report (default).")
    mode.add_argument("--apply", action="store_true", help="Export clean items, update manifest/templates, and symlink.")
    parser.add_argument("--json", action="store_true", help="Output JSON report.")
    parser.add_argument("--source", default=default_source, help="Local config directory (default: ~/.gemini/config).")
    parser.add_argument("--bundle-dir", default=default_bundle, help="Path to harness-bundle root.")
    parser.add_argument("--no-templates", action="store_true", help="Skip hooks.json and mcp_config.json checks.")
    parser.add_argument("--include", help="Comma-separated item names to inspect/apply.")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        report, manifest = collect_report(args)
        if args.apply:
            apply_report(report, manifest)
    except ValueError as exc:
        if args.json:
            print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        else:
            print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    ok = (len(report.blocked) == 0) if args.apply else (len(report.items) == 0)
    print(format_json(report, ok) if args.json else format_text(report))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

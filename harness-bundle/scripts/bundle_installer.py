#!/usr/bin/env python3
"""Manifest-driven deployment and verification engine for harness-bundle.

Supports symlink and copy modes, shared symlinkOnly filtering across install
and check, dry-run simulation, and timestamped backups on --replace.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
import json
import os
from pathlib import Path
import shutil
from typing import Any

MANAGED_SECTIONS = ("rules", "skills", "scripts")
VALID_MODES = ("symlink", "copy")
IGNORE_NAMES = {"__pycache__", ".DS_Store"}
IGNORE_SUFFIXES = (".pyc",)


@dataclass(frozen=True)
class ManifestEntry:
    section: str
    name: str
    source: str
    symlink_only: bool = False

    @property
    def dest_rel(self) -> str:
        return f"{self.section}/{self.name}"


@dataclass(frozen=True)
class ActionItem:
    rel: str
    status: str
    detail: str


@dataclass
class BundleReport:
    mode: str
    action: str
    target_dir: str
    items: list[ActionItem] = field(default_factory=list)
    backup_dir: str = ""
    failed: bool = False


def is_ignored_name(name: str) -> bool:
    return name in IGNORE_NAMES or name.endswith(IGNORE_SUFFIXES)


def _parse_section_entries(section: str, raw_items: Any) -> list[ManifestEntry]:
    if not isinstance(raw_items, list):
        raise ValueError(f"Manifest section '{section}' must be a list.")
    entries: list[ManifestEntry] = []
    for item in raw_items:
        if not isinstance(item, dict) or not item.get("name") or not item.get("source"):
            raise ValueError(f"Invalid entry in manifest section '{section}'.")
        entries.append(
            ManifestEntry(
                section=section,
                name=str(item["name"]),
                source=str(item["source"]),
                symlink_only=bool(item.get("symlinkOnly", False)),
            )
        )
    return entries


def load_manifest_entries(manifest_path: Path) -> list[ManifestEntry]:
    if not manifest_path.is_file():
        raise ValueError(f"Manifest not found: {manifest_path}")
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in {manifest_path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"Manifest {manifest_path} must be a JSON object.")
    entries: list[ManifestEntry] = []
    for section in MANAGED_SECTIONS:
        entries.extend(_parse_section_entries(section, data.get(section, [])))
    if not entries:
        raise ValueError(f"No deployable entries found in {manifest_path}")
    return entries


def filter_entries(
    entries: list[ManifestEntry],
    mode: str,
) -> tuple[list[ManifestEntry], list[ManifestEntry]]:
    if mode not in VALID_MODES:
        raise ValueError(f"Invalid mode '{mode}' (expected symlink or copy).")
    if mode == "symlink":
        return list(entries), []
    eligible = [entry for entry in entries if not entry.symlink_only]
    skipped = [entry for entry in entries if entry.symlink_only]
    return eligible, skipped


def resolve_source(bundle_dir: Path, rel_source: str) -> Path | None:
    candidate = bundle_dir / rel_source
    if not candidate.exists():
        return None
    return candidate.resolve()


def collect_tree_snapshot(root: Path) -> dict[str, bytes]:
    snapshot: dict[str, bytes] = {}
    for dirpath, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = sorted(d for d in dirs if not is_ignored_name(d))
        base = Path(dirpath)
        for fname in sorted(files):
            if is_ignored_name(fname):
                continue
            fpath = base / fname
            snapshot[fpath.relative_to(root).as_posix()] = fpath.read_bytes()
    return snapshot


def paths_match(src: Path, dest: Path) -> bool:
    if dest.is_symlink():
        return False
    try:
        if src.is_file() and dest.is_file():
            return src.read_bytes() == dest.read_bytes()
        if src.is_dir() and dest.is_dir():
            return collect_tree_snapshot(src) == collect_tree_snapshot(dest)
    except OSError:
        return False
    return False


def backup_existing(target_dir: Path, dest: Path, rel: str, state: dict[str, str]) -> str:
    if not state.get("backup_dir"):
        stamp = datetime.now().strftime("%Y%m%d%H%M%S")
        state["backup_dir"] = str(target_dir / f".backup-{stamp}")
    backup_dest = Path(state["backup_dir"]) / rel
    backup_dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(dest), str(backup_dest))
    return str(backup_dest)


def check_entry(entry: ManifestEntry, src: Path, dest: Path, mode: str) -> tuple[ActionItem, bool]:
    if mode == "symlink":
        if dest.is_symlink() and dest.exists() and dest.resolve() == src.resolve():
            return ActionItem(entry.dest_rel, "OK", f"-> {src}"), False
        return ActionItem(entry.dest_rel, "DRIFT", f"expected symlink -> {src}"), True
    if paths_match(src, dest):
        return ActionItem(entry.dest_rel, "OK", "copy matches"), False
    return ActionItem(entry.dest_rel, "DRIFT", f"missing or differs from {src}"), True


def _link_already_valid(dest: Path, src: Path) -> bool:
    return dest.is_symlink() and dest.exists() and dest.resolve() == src.resolve()


def apply_symlink(
    entry: ManifestEntry,
    src: Path,
    dest: Path,
    target_dir: Path,
    replace: bool,
    state: dict[str, str],
) -> tuple[ActionItem, bool]:
    if _link_already_valid(dest, src):
        return ActionItem(entry.dest_rel, "OK", "already linked"), False
    if dest.exists() and not dest.is_symlink():
        if not replace:
            return ActionItem(entry.dest_rel, "REFUSED", "exists and is not a symlink (use --replace)"), True
        backup_existing(target_dir, dest, entry.dest_rel, state)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.is_symlink():
        dest.unlink()
    dest.symlink_to(src)
    return ActionItem(entry.dest_rel, "LINKED", f"-> {src}"), False


def _copy_tree_or_file(src: Path, dest: Path) -> None:
    if src.is_dir():
        shutil.copytree(src, dest, symlinks=False, ignore=shutil.ignore_patterns(*IGNORE_NAMES, "*.pyc"))
    else:
        shutil.copy2(src, dest)


def apply_copy(
    entry: ManifestEntry,
    src: Path,
    dest: Path,
    target_dir: Path,
    replace: bool,
    state: dict[str, str],
) -> tuple[ActionItem, bool]:
    exists = dest.exists() or dest.is_symlink()
    if exists and not replace:
        return ActionItem(entry.dest_rel, "REFUSED", "already exists (use --replace)"), True
    if exists:
        backup_existing(target_dir, dest, entry.dest_rel, state)
    dest.parent.mkdir(parents=True, exist_ok=True)
    _copy_tree_or_file(src, dest)
    return ActionItem(entry.dest_rel, "COPIED", f"-> {dest}"), False


def _process_entry(
    entry: ManifestEntry,
    bundle_dir: Path,
    target_dir: Path,
    mode: str,
    action: str,
    replace: bool,
    state: dict[str, str],
) -> tuple[ActionItem, bool]:
    src = resolve_source(bundle_dir, entry.source)
    if src is None:
        return ActionItem(entry.dest_rel, "MISSING_SRC", str(bundle_dir / entry.source)), True
    dest = target_dir / entry.dest_rel
    if action == "check":
        return check_entry(entry, src, dest, mode)
    if action == "dry-run":
        return ActionItem(entry.dest_rel, f"DRY-RUN ({mode})", f"{src} -> {dest}"), False
    if mode == "symlink":
        return apply_symlink(entry, src, dest, target_dir, replace, state)
    return apply_copy(entry, src, dest, target_dir, replace, state)


def run_bundle_action(
    bundle_dir: Path,
    target_dir: Path,
    mode: str = "symlink",
    action: str = "install",
    replace: bool = False,
    manifest_path: Path | None = None,
) -> BundleReport:
    mpath = manifest_path or (bundle_dir / "manifest.json")
    entries = load_manifest_entries(mpath)
    eligible, skipped = filter_entries(entries, mode)
    report = BundleReport(mode=mode, action=action, target_dir=str(target_dir))
    for entry in skipped:
        report.items.append(ActionItem(entry.dest_rel, "SKIPPED", "symlinkOnly entry ignored in copy mode"))
    state: dict[str, str] = {}
    for entry in eligible:
        item, failed = _process_entry(entry, bundle_dir, target_dir, mode, action, replace, state)
        report.items.append(item)
        report.failed = report.failed or failed
    report.backup_dir = state.get("backup_dir", "")
    return report


def report_to_dict(report: BundleReport) -> dict[str, Any]:
    return {
        "ok": not report.failed,
        "mode": report.mode,
        "action": report.action,
        "targetDir": report.target_dir,
        "backupDir": report.backup_dir,
        "items": [asdict(item) for item in report.items],
    }

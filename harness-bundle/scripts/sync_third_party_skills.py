#!/usr/bin/env python3
"""Lock, verify, and restore third-party agent skills pinned by commit SHA and SHA-256.

Modes:
- --check (default): read-only verification against skills-lock.json.
- --capture: capture pinned entries from ~/.agents/.skill-lock.json (plus optional merge).
- --install: restore skills at exact commit SHA via git + python3 with SHA-256 verification.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from typing import Any

LOCK_VERSION = 2
OPENSPEC_BASE_SKILLS = {
    "openspec",
    "openspec-apply-change",
    "openspec-archive-change",
    "openspec-explore",
    "openspec-propose",
    "openspec-sync-specs",
    "openspec-update-change",
}
IGNORE_NAMES = {"__pycache__", ".DS_Store", ".git"}
IGNORE_SUFFIXES = (".pyc",)


@dataclass
class LockedSkill:
    name: str
    source: str
    source_type: str
    skill_path: str
    commit: str
    computed_hash: str
    source_url: str = ""


@dataclass
class SkillResult:
    name: str
    status: str
    detail: str
    source: str = ""
    commit: str = ""


def is_ignored_name(name: str) -> bool:
    return name in IGNORE_NAMES or name.endswith(IGNORE_SUFFIXES)


def collect_sorted_files(root: Path) -> list[tuple[str, Path]]:
    entries: list[tuple[str, Path]] = []
    for dirpath, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = sorted(d for d in dirs if not is_ignored_name(d))
        base = Path(dirpath)
        for fname in sorted(files):
            if is_ignored_name(fname):
                continue
            fpath = base / fname
            rel = fpath.relative_to(root).as_posix()
            entries.append((rel, fpath))
    entries.sort(key=lambda pair: pair[0])
    return entries


def compute_dir_sha256(root: Path) -> str:
    digest = hashlib.sha256()
    for rel, fpath in collect_sorted_files(root):
        digest.update(rel.encode("utf-8"))
        digest.update(b"\0")
        digest.update(fpath.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def parse_locked_entry(name: str, raw: dict[str, Any]) -> LockedSkill:
    commit = str(raw.get("commit", "")).strip()
    skill_path = str(raw.get("skillPath", "")).strip()
    source = str(raw.get("source", "")).strip()
    if not commit or not skill_path or not source:
        raise ValueError(f"Skill '{name}' is missing required source/commit/skillPath fields.")
    return LockedSkill(
        name=name,
        source=source,
        source_type=str(raw.get("sourceType", "github")).strip() or "github",
        skill_path=skill_path,
        commit=commit,
        computed_hash=str(raw.get("computedHash", "")).strip(),
        source_url=str(raw.get("sourceUrl", "")).strip(),
    )


def load_lockfile(lock_path: Path) -> dict[str, LockedSkill]:
    if not lock_path.is_file():
        raise ValueError(f"Lockfile not found: {lock_path}")
    try:
        data = json.loads(lock_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in {lock_path}: {exc}") from exc
    if data.get("version") != LOCK_VERSION or not isinstance(data.get("skills"), dict):
        raise ValueError(f"Lockfile {lock_path} must have version={LOCK_VERSION} and a 'skills' object.")
    return {
        name: parse_locked_entry(name, raw)
        for name, raw in sorted(data["skills"].items())
    }


def serialize_skill(skill: LockedSkill) -> dict[str, str]:
    payload: dict[str, str] = {
        "commit": skill.commit,
        "computedHash": skill.computed_hash,
        "skillPath": skill.skill_path,
        "source": skill.source,
        "sourceType": skill.source_type,
    }
    if skill.source_type != "github" and skill.source_url:
        payload["sourceUrl"] = skill.source_url
    return payload


def write_lockfile(lock_path: Path, skills: dict[str, LockedSkill]) -> None:
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "skills": {name: serialize_skill(skills[name]) for name in sorted(skills)},
        "version": LOCK_VERSION,
    }
    lock_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def resolve_repo_url(skill: LockedSkill) -> str:
    if skill.source_url:
        return skill.source_url
    return f"https://github.com/{skill.source}.git"


def capture_from_source(lock_path: Path, skills_dir: Path) -> dict[str, LockedSkill]:
    if not lock_path.is_file():
        raise ValueError(f"Source lockfile not found: {lock_path}")
    data = json.loads(lock_path.read_text(encoding="utf-8"))
    raw_skills = data.get("skills")
    if not isinstance(raw_skills, dict):
        raise ValueError(f"Invalid source lockfile: {lock_path}")
    captured: dict[str, LockedSkill] = {}
    for name, raw in sorted(raw_skills.items()):
        if name in OPENSPEC_BASE_SKILLS:
            continue
        skill = parse_locked_entry(name, raw)
        installed = skills_dir / name
        if not installed.is_dir():
            raise ValueError(f"Skill directory missing for '{name}': {installed}")
        skill.computed_hash = compute_dir_sha256(installed)
        captured[name] = skill
    return captured


def run_capture(args: argparse.Namespace) -> tuple[list[SkillResult], bool]:
    target = Path(args.target).expanduser().resolve()
    captured = capture_from_source(Path(args.global_lock).expanduser().resolve(), target)
    if args.merge_lock and args.merge_skills_dir:
        merged = capture_from_source(
            Path(args.merge_lock).expanduser().resolve(),
            Path(args.merge_skills_dir).expanduser().resolve(),
        )
        captured.update(merged)
    lock_path = Path(args.lockfile).resolve()
    if not args.dry_run:
        write_lockfile(lock_path, captured)
    verb = "WOULD_CAPTURE" if args.dry_run else "CAPTURED"
    results = [
        SkillResult(name, verb, f"{skill.computed_hash[:12]}", skill.source, skill.commit[:8])
        for name, skill in sorted(captured.items())
    ]
    return results, True


def list_unlocked_dirs(target: Path, locked_names: set[str]) -> list[str]:
    if not target.is_dir():
        return []
    unlocked: list[str] = []
    for entry in sorted(target.iterdir()):
        if entry.name.startswith(".") or not entry.is_dir():
            continue
        if entry.name in OPENSPEC_BASE_SKILLS or entry.name in locked_names:
            continue
        unlocked.append(entry.name)
    return unlocked


def check_one_skill(skill: LockedSkill, target: Path) -> SkillResult:
    installed = target / skill.name
    if not installed.is_dir():
        return SkillResult(skill.name, "MISSING", f"absent from {target}", skill.source, skill.commit[:8])
    actual = compute_dir_sha256(installed)
    if actual != skill.computed_hash:
        detail = f"expected {skill.computed_hash[:12]}, got {actual[:12]}"
        return SkillResult(skill.name, "HASH_MISMATCH", detail, skill.source, skill.commit[:8])
    return SkillResult(skill.name, "OK", f"{actual[:12]}", skill.source, skill.commit[:8])


def run_check(args: argparse.Namespace) -> tuple[list[SkillResult], bool]:
    skills = load_lockfile(Path(args.lockfile).resolve())
    target = Path(args.target).expanduser().resolve()
    results = [check_one_skill(skill, target) for skill in skills.values()]
    for name in list_unlocked_dirs(target, set(skills)):
        results.append(SkillResult(name, "UNLOCKED", "present locally but absent from lockfile"))
    ok = all(item.status == "OK" for item in results)
    return results, ok


def run_git(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, check=False)


def fetch_commit(repo_url: str, commit: str, work_dir: Path) -> None:
    init = run_git(["git", "init", "-q"], work_dir)
    if init.returncode != 0:
        raise RuntimeError(f"git init failed: {init.stderr.strip()}")
    remote = run_git(["git", "remote", "add", "origin", repo_url], work_dir)
    if remote.returncode != 0:
        raise RuntimeError(f"git remote add failed: {remote.stderr.strip()}")
    fetch = run_git(["git", "fetch", "-q", "--depth", "1", "origin", commit], work_dir)
    if fetch.returncode != 0:
        fetch = run_git(["git", "fetch", "-q", "origin"], work_dir)
    if fetch.returncode != 0:
        raise RuntimeError(f"git fetch failed for {repo_url}@{commit[:8]}: {fetch.stderr.strip()}")
    checkout = run_git(["git", "checkout", "-q", commit], work_dir)
    if checkout.returncode != 0:
        raise RuntimeError(f"git checkout failed for {commit[:8]}: {checkout.stderr.strip()}")


def stage_and_verify_skill(skill: LockedSkill, repo_dir: Path, stage_root: Path) -> tuple[Path | None, SkillResult | None]:
    src_dir = repo_dir / Path(skill.skill_path).parent
    if not src_dir.is_dir():
        return None, SkillResult(skill.name, "MISSING_IN_REPO", skill.skill_path, skill.source, skill.commit[:8])
    staged = stage_root / skill.name
    shutil.copytree(
        src_dir,
        staged,
        symlinks=False,
        ignore=shutil.ignore_patterns(*sorted(IGNORE_NAMES), "*.pyc"),
    )
    actual = compute_dir_sha256(staged)
    if actual != skill.computed_hash:
        detail = f"expected {skill.computed_hash[:12]}, got {actual[:12]}"
        return None, SkillResult(skill.name, "HASH_MISMATCH", detail, skill.source, skill.commit[:8])
    return staged, None


def replace_dir_atomically(staged: Path, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp_dest = dest.parent / f".tmp-{dest.name}-{os.getpid()}"
    if tmp_dest.exists():
        shutil.rmtree(tmp_dest)
    shutil.copytree(staged, tmp_dest, symlinks=False)
    if dest.exists() or dest.is_symlink():
        if dest.is_dir() and not dest.is_symlink():
            shutil.rmtree(dest)
        else:
            dest.unlink()
    tmp_dest.rename(dest)


def install_one_from_repo(
    skill: LockedSkill, repo_dir: Path, stage_root: Path, target: Path, dry_run: bool
) -> SkillResult:
    staged, error = stage_and_verify_skill(skill, repo_dir, stage_root)
    if error is not None or staged is None:
        return error  # type: ignore[return-value]
    if dry_run:
        return SkillResult(skill.name, "WOULD_INSTALL", skill.computed_hash[:12], skill.source, skill.commit[:8])
    replace_dir_atomically(staged, target / skill.name)
    return SkillResult(skill.name, "INSTALLED", skill.computed_hash[:12], skill.source, skill.commit[:8])


def install_group(
    repo_url: str, commit: str, group: list[LockedSkill], target: Path, dry_run: bool
) -> list[SkillResult]:
    with tempfile.TemporaryDirectory(prefix="hb-skills-") as tmp:
        repo_dir = Path(tmp) / "repo"
        stage_root = Path(tmp) / "stage"
        repo_dir.mkdir()
        stage_root.mkdir()
        try:
            fetch_commit(repo_url, commit, repo_dir)
        except RuntimeError as exc:
            return [SkillResult(s.name, "FETCH_ERROR", str(exc), s.source, commit[:8]) for s in group]
        return [install_one_from_repo(s, repo_dir, stage_root, target, dry_run) for s in group]


def prune_unlocked(target: Path, locked_names: set[str], dry_run: bool) -> list[SkillResult]:
    results: list[SkillResult] = []
    for name in list_unlocked_dirs(target, locked_names):
        if dry_run:
            results.append(SkillResult(name, "WOULD_PRUNE", "absent from lockfile"))
        else:
            shutil.rmtree(target / name)
            results.append(SkillResult(name, "PRUNED", "removed unlocked skill"))
    return results


def partition_install_targets(
    skills: dict[str, LockedSkill],
    target: Path,
    force: bool,
) -> tuple[list[SkillResult], dict[tuple[str, str], list[LockedSkill]]]:
    results: list[SkillResult] = []
    groups: dict[tuple[str, str], list[LockedSkill]] = {}
    for skill in skills.values():
        installed = target / skill.name
        if not force and installed.is_dir() and compute_dir_sha256(installed) == skill.computed_hash:
            results.append(SkillResult(skill.name, "OK", f"{skill.computed_hash[:12]}", skill.source, skill.commit[:8]))
            continue
        key = (resolve_repo_url(skill), skill.commit)
        groups.setdefault(key, []).append(skill)
    return results, groups


def run_install(args: argparse.Namespace) -> tuple[list[SkillResult], bool]:
    skills = load_lockfile(Path(args.lockfile).resolve())
    target = Path(args.target).expanduser().resolve()
    results, groups = partition_install_targets(skills, target, bool(args.force))
    for (repo_url, commit), group in sorted(groups.items()):
        results.extend(install_group(repo_url, commit, group, target, bool(args.dry_run)))
    if args.prune:
        results.extend(prune_unlocked(target, set(skills), bool(args.dry_run)))
    results.sort(key=lambda item: item.name)
    valid = {"OK", "INSTALLED", "WOULD_INSTALL", "PRUNED", "WOULD_PRUNE"}
    return results, all(item.status in valid for item in results)


def format_output(mode: str, results: list[SkillResult], ok: bool, as_json: bool) -> str:
    if as_json:
        payload = {
            "mode": mode,
            "ok": ok,
            "count": len(results),
            "skills": [asdict(item) for item in results],
        }
        return json.dumps(payload, indent=2, ensure_ascii=False)
    lines = [f"{'SKILL':<32} {'STATUS':<14} {'COMMIT':<9} DETAIL", "-" * 78]
    for item in results:
        lines.append(f"{item.name:<32} {item.status:<14} {(item.commit or '-'):<9} {item.detail}")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    default_bundle = str(Path(__file__).resolve().parent.parent)
    parser = argparse.ArgumentParser(description="Lock, verify, and restore third-party agent skills.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="Verify installed skills match skills-lock.json (default).")
    mode.add_argument("--install", action="store_true", help="Restore pinned skills from Git with SHA-256 verification.")
    mode.add_argument("--capture", action="store_true", help="Generate skills-lock.json from local skill lockfiles.")
    parser.add_argument("--bundle-dir", default=default_bundle, help="Path to harness-bundle root.")
    parser.add_argument("--lockfile", help="Path to skills-lock.json (default: <bundle-dir>/skills-lock.json).")
    parser.add_argument("--target", default=str(Path.home() / ".agents" / "skills"), help="Target skills directory.")
    parser.add_argument("--global-lock", default=str(Path.home() / ".agents" / ".skill-lock.json"), help="Source global lockfile for --capture.")
    parser.add_argument("--merge-lock", help="Optional secondary project lockfile to merge during --capture.")
    parser.add_argument("--merge-skills-dir", help="Directory holding skills referenced by --merge-lock.")
    parser.add_argument("--dry-run", action="store_true", help="Simulate without writing changes.")
    parser.add_argument("--force", action="store_true", help="Reinstall even if SHA-256 already matches.")
    parser.add_argument("--prune", action="store_true", help="Remove unlocked third-party skills (keeps openspec-*).")
    parser.add_argument("--json", action="store_true", help="Output JSON report.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if not args.lockfile:
        args.lockfile = str(Path(args.bundle_dir) / "skills-lock.json")
    mode = "capture" if args.capture else ("install" if args.install else "check")
    try:
        runner = {"capture": run_capture, "install": run_install, "check": run_check}[mode]
        results, ok = runner(args)
    except ValueError as exc:
        if args.json:
            print(json.dumps({"mode": mode, "ok": False, "error": str(exc)}, ensure_ascii=False))
        else:
            print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    print(format_output(mode, results, ok, bool(args.json)))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

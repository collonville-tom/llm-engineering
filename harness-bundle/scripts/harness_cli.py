#!/usr/bin/env python3
"""Unified CLI orchestrator for harness-bundle (install, sync, check).

Delegates to bundle_installer.py and existing single-responsibility engines
under scripts/, keeping defaults strictly offline and producing a single valid
JSON object whenever --json is requested.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import bundle_installer as bi  # noqa: E402


def _default_target() -> str:
    return os.environ.get("GEMINI_CONFIG_DIR", str(Path.home() / ".gemini" / "config"))


def _default_skills_target() -> str:
    return os.environ.get("AGENTS_SKILLS_DIR", str(Path.home() / ".agents" / "skills"))


def _run_json_engine(
    script_path: Path,
    args: list[str],
    env_overrides: dict[str, str] | None = None,
) -> tuple[int, dict[str, Any]]:
    env = dict(os.environ)
    if env_overrides:
        env.update(env_overrides)
    proc = subprocess.run(
        [sys.executable, str(script_path), *args],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    raw = proc.stdout.strip()
    try:
        parsed = json.loads(raw) if raw else {}
    except json.JSONDecodeError:
        parsed = {"ok": False, "error": proc.stderr.strip() or raw or "invalid engine JSON"}
    if not isinstance(parsed, dict):
        parsed = {"ok": False, "data": parsed}
    if proc.returncode != 0 and "ok" not in parsed:
        parsed["ok"] = False
    return proc.returncode, parsed


def _run_guard_check(bundle_dir: Path, target_dir: Path, skills_target: Path) -> tuple[int, dict[str, Any]]:
    guard_script = bundle_dir / "scripts" / "check_harness_bundle_sync.py"
    if not guard_script.is_file():
        return 0, {"ok": True, "skipped": True, "drift": []}
    env = dict(os.environ)
    env["GEMINI_CONFIG_DIR"] = str(target_dir)
    env["AGENTS_SKILLS_DIR"] = str(skills_target)
    proc = subprocess.run(
        [sys.executable, str(guard_script), "--check"],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    drift = [line.strip() for line in proc.stderr.splitlines() if line.strip().startswith("DRIFT:")]
    return proc.returncode, {"ok": proc.returncode == 0, "exitCode": proc.returncode, "drift": drift}


def _combined_rc(codes: list[int]) -> int:
    if any(code == 2 for code in codes):
        return 2
    return 0 if all(code == 0 for code in codes) else 1


def _build_deps_args(bundle_dir: Path, profile: str, manifest: str | None, runtime: bool, strict: bool) -> list[str]:
    args = ["--bundle-dir", str(bundle_dir), "--profile", profile, "--json"]
    if manifest:
        args.extend(["--manifest", manifest])
    if runtime:
        args.append("--runtime")
    if strict:
        args.append("--strict-warnings")
    return args


def _build_skills_args(bundle_dir: Path, mode_flag: str, target: str, lockfile: str | None) -> list[str]:
    args = [mode_flag, "--bundle-dir", str(bundle_dir), "--target", target, "--json"]
    if lockfile:
        args.extend(["--lockfile", lockfile])
    return args


def _print_header(label: str, data: dict[str, Any]) -> None:
    print(f"[{label}] ok={data.get('ok', False)}")
    if data.get("error"):
        print(f"  ERROR: {data['error']}", file=sys.stderr)


def _print_local_items(data: dict[str, Any]) -> None:
    _print_header("LOCAL", data)
    for item in data.get("items", []):
        blocked = item.get("blocked_reasons") or []
        state = "BLOCKED" if blocked else (item.get("applied_action") or "DRIFT")
        print(f"  [{item.get('kind', '')}] {item.get('category', '')}/{item.get('name', '')} — {item.get('detail', '')} ({state})")
        for reason in blocked:
            print(f"    ! {reason}", file=sys.stderr)
    if data.get("backupDir"):
        print(f"  BACKUPS: {data['backupDir']}")


def _print_deps_section(data: dict[str, Any]) -> None:
    _print_header("DEPS", data)
    for dep in data.get("dependencies", []):
        status = dep.get("status", "")
        hint = f" -> {dep.get('install_cmd')}" if status != "OK" and dep.get("install_cmd") else ""
        print(f"  {dep.get('profile', '')}/{dep.get('id', '')}: {status} ({dep.get('version') or '-'}){hint}")
    for rt in data.get("runtime", []):
        rem = f" -> {rt.get('remediation')}" if rt.get("status") != "OK" and rt.get("remediation") else ""
        print(f"  runtime/{rt.get('id', '')}: {rt.get('status', '')} ({rt.get('detail', '')}){rem}")
    for warn in data.get("warnings", []):
        print(f"  WARNING: {warn}", file=sys.stderr)


def _print_section_text(label: str, data: dict[str, Any]) -> None:
    if label == "LOCAL":
        _print_local_items(data)
        return
    if label == "DEPS":
        _print_deps_section(data)
        return
    _print_header(label, data)
    for item in data.get("drift", []):
        print(f"  {item}", file=sys.stderr)
    for item in data.get("items", []):
        print(f"  {item.get('status', '')}: {item.get('rel', '')} ({item.get('detail', '')})")
    for skill in data.get("skills", []):
        print(f"  {skill.get('name', '')}: {skill.get('status', '')} ({skill.get('detail', '')})")


def _emit_install_text(payload: dict[str, Any]) -> None:
    if "deps" in payload:
        _print_section_text("DEPS", payload["deps"])
    _print_section_text("BUNDLE", payload["bundle"])
    if payload["bundle"].get("backupDir"):
        print(f"  BACKUP_DIR: {payload['bundle']['backupDir']}")
    if "skills" in payload:
        _print_section_text("SKILLS", payload["skills"])


def _handle_install(args: argparse.Namespace) -> int:
    bundle_dir = Path(args.bundle_dir).resolve()
    scripts = bundle_dir / "scripts"
    check_deps = bool(args.check_deps or args.all)
    with_skills = bool(args.with_skills or args.all)
    payload: dict[str, Any] = {"ok": False, "mode": args.mode, "dryRun": bool(args.dry_run)}
    codes: list[int] = []
    if check_deps:
        dep_args = _build_deps_args(bundle_dir, args.deps_profile, args.deps_manifest, False, False)
        dep_rc, deps_data = _run_json_engine(scripts / "check_prerequisites.py", dep_args)
        payload["deps"] = deps_data
        codes.append(dep_rc)
        if dep_rc != 0:
            payload["bundle"] = {"ok": False, "skipped": True, "items": []}
            return _finish_output(payload, args.json, _emit_install_text, dep_rc)
    return _run_install_steps(args, bundle_dir, with_skills, payload, codes)


def _run_install_steps(
    args: argparse.Namespace,
    bundle_dir: Path,
    with_skills: bool,
    payload: dict[str, Any],
    codes: list[int],
) -> int:
    action = "dry-run" if args.dry_run else "install"
    target = Path(args.target).expanduser()
    skills_target = str(Path(args.skills_target).expanduser())
    report = bi.run_bundle_action(bundle_dir, target, args.mode, action, bool(args.replace))
    payload["bundle"] = bi.report_to_dict(report)
    codes.append(1 if report.failed else 0)
    if with_skills:
        s_args = _build_skills_args(bundle_dir, "--install", skills_target, args.skills_lockfile)
        if args.dry_run:
            s_args.append("--dry-run")
        if args.prune_skills:
            s_args.append("--prune")
        s_rc, s_data = _run_json_engine(bundle_dir / "scripts" / "sync_third_party_skills.py", s_args)
        payload["skills"] = s_data
        codes.append(s_rc)
    final_rc = _combined_rc(codes)
    payload["ok"] = final_rc == 0
    return _finish_output(payload, args.json, _emit_install_text, final_rc)


def _build_local_sync_args(args: argparse.Namespace, bundle_dir: Path, mode: str) -> list[str]:
    s_args = [f"--{mode}", "--bundle-dir", str(bundle_dir), "--source", args.source, "--json"]
    if args.no_templates:
        s_args.append("--no-templates")
    if args.include:
        s_args.extend(["--include", args.include])
    return s_args


def _build_skills_sync_args(args: argparse.Namespace, bundle_dir: Path, mode: str) -> list[str]:
    s_args = _build_skills_args(bundle_dir, "--capture", args.skills_target, args.skills_lockfile)
    if mode == "diff":
        s_args.append("--dry-run")
    for flag, val in (
        ("--global-lock", args.global_lock),
        ("--merge-lock", args.merge_lock),
        ("--merge-skills-dir", args.merge_skills_dir),
    ):
        if val:
            s_args.extend([flag, val])
    return s_args


def _emit_sync_text(payload: dict[str, Any]) -> None:
    if "local" in payload:
        _print_section_text("LOCAL", payload["local"])
    if "skills" in payload:
        _print_section_text("SKILLS", payload["skills"])


def _handle_sync(args: argparse.Namespace) -> int:
    bundle_dir = Path(args.bundle_dir).resolve()
    scripts = bundle_dir / "scripts"
    mode = "apply" if args.apply else "diff"
    do_local = bool(args.local or not args.skills)
    do_skills = bool(args.skills)
    payload: dict[str, Any] = {"ok": False, "mode": mode}
    codes: list[int] = []
    if do_local:
        l_rc, l_data = _run_json_engine(scripts / "sync_from_local.py", _build_local_sync_args(args, bundle_dir, mode))
        payload["local"] = l_data
        codes.append(l_rc)
    if do_skills:
        k_rc, k_data = _run_json_engine(scripts / "sync_third_party_skills.py", _build_skills_sync_args(args, bundle_dir, mode))
        payload["skills"] = k_data
        codes.append(k_rc)
    final_rc = _combined_rc(codes)
    payload["ok"] = final_rc == 0
    return _finish_output(payload, args.json, _emit_sync_text, final_rc)


def _emit_check_text(payload: dict[str, Any]) -> None:
    _print_section_text("BUNDLE", payload["bundle"])
    for key, label in (("guard", "GUARD"), ("skills", "SKILLS"), ("deps", "DEPS")):
        if key in payload:
            _print_section_text(label, payload[key])


def _handle_check(args: argparse.Namespace) -> int:
    bundle_dir = Path(args.bundle_dir).resolve()
    scripts = bundle_dir / "scripts"
    target = Path(args.target).expanduser()
    skills_target = Path(args.skills_target).expanduser()
    report = bi.run_bundle_action(bundle_dir, target, args.mode, "check", False)
    payload: dict[str, Any] = {"ok": False, "mode": args.mode, "bundle": bi.report_to_dict(report)}
    codes = [1 if report.failed else 0]
    if args.mode == "symlink":
        g_rc, g_data = _run_guard_check(bundle_dir, target, skills_target)
        payload["guard"] = g_data
        codes.append(g_rc)
    if not args.no_skills:
        s_args = _build_skills_args(bundle_dir, "--check", str(skills_target), args.skills_lockfile)
        s_rc, s_data = _run_json_engine(scripts / "sync_third_party_skills.py", s_args)
        payload["skills"] = s_data
        codes.append(s_rc)
    if args.deps:
        d_args = _build_deps_args(bundle_dir, args.deps_profile, args.deps_manifest, args.runtime, args.strict_warnings)
        d_rc, d_data = _run_json_engine(scripts / "check_prerequisites.py", d_args)
        payload["deps"] = d_data
        codes.append(d_rc)
    final_rc = _combined_rc(codes)
    payload["ok"] = final_rc == 0
    return _finish_output(payload, args.json, _emit_check_text, final_rc)


def _finish_output(payload: dict[str, Any], as_json: bool, text_fn: Any, rc: int) -> int:
    if as_json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        text_fn(payload)
    return rc


def _add_install_parser(subparsers: Any) -> None:
    p = subparsers.add_parser("install", help="Deploy bundle rules/skills/scripts from manifest.json (offline by default).")
    p.add_argument("--mode", choices=bi.VALID_MODES, default="symlink", help="Deployment mode (default: symlink).")
    p.add_argument("--target", default=_default_target(), help="Destination config directory.")
    p.add_argument("--replace", action="store_true", help="Back up existing conflicting entries before replacing.")
    p.add_argument("--dry-run", action="store_true", help="Simulate actions without writing.")
    p.add_argument("--check-deps", action="store_true", help="Run prerequisite preflight before deploying (fail-fast).")
    p.add_argument("--deps-profile", default="core,bundle", help="Comma-separated profiles or 'all' (default: core,bundle).")
    p.add_argument("--deps-manifest", help="Alternate manifest.json for prerequisite checks.")
    p.add_argument("--with-skills", action="store_true", help="Restore pinned third-party skills via git.")
    p.add_argument("--all", action="store_true", help="Enable both --check-deps and --with-skills.")
    p.add_argument("--skills-target", default=_default_skills_target(), help="Target directory for third-party skills.")
    p.add_argument("--skills-lockfile", help="Path to skills-lock.json.")
    p.add_argument("--prune-skills", action="store_true", help="Remove unlocked third-party skills (keeps openspec-*).")
    p.add_argument("--json", action="store_true", help="Output a single aggregated JSON object.")


def _add_sync_parser(subparsers: Any) -> None:
    p = subparsers.add_parser("sync", help="Audit or export local config back into harness-bundle/ (--local --diff by default).")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--diff", action="store_true", help="Read-only drift report (default).")
    mode.add_argument("--apply", action="store_true", help="Export clean items or write skills-lock.json.")
    p.add_argument("--local", action="store_true", help="Include local config sync (default when no scope flag is passed).")
    p.add_argument("--skills", action="store_true", help="Opt-in recapture of skills-lock.json.")
    p.add_argument("--source", default=_default_target(), help="Local config directory.")
    p.add_argument("--no-templates", action="store_true", help="Skip hooks.json and mcp_config.json checks.")
    p.add_argument("--include", help="Comma-separated item names to inspect/apply.")
    p.add_argument("--skills-target", default=_default_skills_target(), help="Installed third-party skills directory.")
    p.add_argument("--skills-lockfile", help="Path to skills-lock.json.")
    p.add_argument("--global-lock", help="Source global .skill-lock.json for --skills.")
    p.add_argument("--merge-lock", help="Optional secondary lockfile to merge during --skills.")
    p.add_argument("--merge-skills-dir", help="Directory holding skills referenced by --merge-lock.")
    p.add_argument("--json", action="store_true", help="Output a single aggregated JSON object.")


def _add_check_parser(subparsers: Any) -> None:
    p = subparsers.add_parser("check", help="Read-only offline audit of bundle, guard, and third-party skills.")
    p.add_argument("--mode", choices=bi.VALID_MODES, default="symlink", help="Expected deployment mode (default: symlink).")
    p.add_argument("--target", default=_default_target(), help="Target config directory.")
    p.add_argument("--no-skills", action="store_true", help="Skip third-party skills SHA-256 verification.")
    p.add_argument("--skills-target", default=_default_skills_target(), help="Target directory for third-party skills.")
    p.add_argument("--skills-lockfile", help="Path to skills-lock.json.")
    p.add_argument("--deps", action="store_true", help="Also run prerequisite checks.")
    p.add_argument("--deps-profile", default="core,bundle", help="Comma-separated profiles or 'all' (default: core,bundle).")
    p.add_argument("--deps-manifest", help="Alternate manifest.json for prerequisite checks.")
    p.add_argument("--runtime", action="store_true", help="Enable runtime checks when --deps is set.")
    p.add_argument("--strict-warnings", action="store_true", help="Treat prerequisite warnings as failures.")
    p.add_argument("--json", action="store_true", help="Output a single aggregated JSON object.")


def build_parser() -> argparse.ArgumentParser:
    default_bundle = str(SCRIPT_DIR.parent)
    parser = argparse.ArgumentParser(prog="harness.sh", description="Unified CLI for harness-bundle.")
    parser.add_argument("--bundle-dir", default=default_bundle, help=argparse.SUPPRESS)
    subparsers = parser.add_subparsers(dest="command", required=True)
    _add_install_parser(subparsers)
    _add_sync_parser(subparsers)
    _add_check_parser(subparsers)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    handlers = {"install": _handle_install, "sync": _handle_sync, "check": _handle_check}
    try:
        return handlers[args.command](args)
    except ValueError as exc:
        if getattr(args, "json", False):
            print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        else:
            print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

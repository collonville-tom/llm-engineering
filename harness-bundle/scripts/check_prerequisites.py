#!/usr/bin/env python3
"""Declarative prerequisite checker for harness-bundle.

Reads dependency definitions from manifest.json (schema v1.1), probes installed
binaries/versions in read-only mode, optionally validates runtime prerequisites
(--runtime), and emits a human-readable table, copyable install commands, or JSON.
"""

from __future__ import annotations

import argparse
from contextlib import ExitStack
from dataclasses import asdict, dataclass, field
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from typing import Any

DEFAULT_VERSION_REGEX = r"(\d+\.\d+(?:\.\d+)?)"
DEFAULT_PROFILES = "core,bundle"
OPENSPEC_BASE_SKILLS = (
    "openspec",
    "openspec-apply-change",
    "openspec-archive-change",
    "openspec-explore",
    "openspec-propose",
    "openspec-sync-specs",
    "openspec-update-change",
)
HARDCODED_PYTHON_TARGETS = (
    "templates/hooks.template.json",
    "skills/commit-secret-check/SKILL.md",
)
PERMISSION_MARKERS = ("PermissionError", "Operation not permitted", "permission denied")


@dataclass
class CheckItem:
    id: str
    profile: str
    status: str
    version: str | None = None
    min_version: str | None = None
    pinned_version: str | None = None
    path: str | None = None
    install_cmd: str = ""
    optional: bool = False
    warnings: list[str] = field(default_factory=list)
    detail: str = ""


@dataclass
class RuntimeItem:
    id: str
    status: str
    detail: str
    remediation: str = ""
    optional: bool = False


@dataclass
class Report:
    schema_version: str
    os_key: str
    os_detail: str
    profiles: list[str]
    runtime_enabled: bool
    dependencies: list[CheckItem]
    runtime: list[RuntimeItem]
    warnings: list[str]


def parse_version(text: str, pattern: str | None = None) -> tuple[str | None, tuple[int, int, int] | None]:
    regex = pattern or DEFAULT_VERSION_REGEX
    match = re.search(regex, text)
    if not match:
        return None, None
    raw = match.group(1) if match.lastindex else match.group(0)
    parts = [int(p) for p in raw.split(".")[:3]]
    while len(parts) < 3:
        parts.append(0)
    return raw, (parts[0], parts[1], parts[2])


def compare_versions(found: str, minimum: str) -> int:
    _, found_tuple = parse_version(found)
    _, min_tuple = parse_version(minimum)
    if found_tuple is None or min_tuple is None:
        return -1
    if found_tuple < min_tuple:
        return -1
    if found_tuple > min_tuple:
        return 1
    return 0


def resolve_profiles(raw_profiles: str, available: list[str]) -> list[str]:
    cleaned = raw_profiles.strip()
    if not cleaned:
        raise ValueError("Empty --profile value.")
    if cleaned == "all":
        return list(available)
    selected: list[str] = []
    for name in (item.strip() for item in cleaned.split(",")):
        if not name:
            continue
        if name not in available:
            raise ValueError(f"Unknown profile '{name}' (available: {', '.join(available)}).")
        if name not in selected:
            selected.append(name)
    if not selected:
        raise ValueError("No valid profile selected.")
    return selected


def read_os_release_id() -> str:
    os_release = Path("/etc/os-release")
    if not os_release.is_file():
        return ""
    for line in os_release.read_text(encoding="utf-8", errors="ignore").splitlines():
        if line.startswith("PRETTY_NAME="):
            return line.split("=", 1)[1].strip().strip('"')
    return ""


def detect_os(override: str) -> tuple[str, str]:
    if override == "macos":
        return "macos", "override:macos"
    if override == "ubuntu":
        return "ubuntu", "override:ubuntu"
    system = platform.system()
    if system == "Darwin":
        return "macos", f"Darwin {platform.release()}"
    pretty = read_os_release_id()
    if system == "Linux":
        detail = pretty or f"Linux {platform.release()}"
        if pretty and "ubuntu" not in pretty.lower():
            detail = f"{detail} (mapped to ubuntu install hints)"
        return "ubuntu", detail
    return "ubuntu", f"{system} (mapped to ubuntu install hints)"


def load_manifest(manifest_path: Path) -> dict[str, Any]:
    if not manifest_path.is_file():
        raise ValueError(f"Manifest not found: {manifest_path}")
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in {manifest_path}: {exc}") from exc
    if not isinstance(data.get("dependencies"), list):
        raise ValueError(f"Manifest {manifest_path} is missing a 'dependencies' list.")
    return data


def available_profiles(manifest: dict[str, Any]) -> list[str]:
    profiles = list(manifest.get("dependencyProfiles", {}).keys())
    for dep in manifest.get("dependencies", []):
        name = dep.get("profile")
        if name and name not in profiles:
            profiles.append(name)
    return profiles


def run_probe_cmd(
    cmd: list[str],
    env_spec: dict[str, str] | None = None,
    timeout: int = 10,
) -> tuple[int, str, str]:
    env = dict(os.environ)
    with ExitStack() as stack:
        for key, value in (env_spec or {}).items():
            if value == "${TMPDIR}":
                env[key] = stack.enter_context(tempfile.TemporaryDirectory(prefix="hb-preflight-"))
            else:
                env[key] = os.path.expandvars(os.path.expanduser(value))
        proc = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=timeout, check=False)
    return proc.returncode, proc.stdout, proc.stderr


def resolve_primary_binary(spec: dict[str, Any]) -> tuple[str | None, str | None]:
    candidates = [spec["binary"], *spec.get("alternativeBinaries", [])]
    for candidate in candidates:
        found = shutil.which(candidate)
        if found:
            return candidate, found
    return None, None


def find_missing_companions(spec: dict[str, Any]) -> list[str]:
    return [name for name in spec.get("additionalBinaries", []) if not shutil.which(name)]


def is_path_writable(raw_path: str) -> bool:
    target = Path(os.path.expanduser(raw_path))
    probe = target
    try:
        while not probe.exists() and probe.parent != probe:
            probe = probe.parent
        return os.access(probe, os.W_OK)
    except OSError:
        return False


def has_permission_error(output: str) -> bool:
    return any(marker in output for marker in PERMISSION_MARKERS)


def build_base_item(spec: dict[str, Any], os_key: str) -> CheckItem:
    return CheckItem(
        id=spec["id"],
        profile=spec["profile"],
        status="MISSING",
        min_version=spec.get("minVersion"),
        pinned_version=spec.get("pinnedVersion"),
        install_cmd=spec.get("install", {}).get(os_key, ""),
        optional=bool(spec.get("optional", False)),
    )


def evaluate_version(item: CheckItem, version_text: str | None) -> CheckItem:
    if not version_text:
        item.status = "OUTDATED" if item.min_version else "OK"
        item.detail = item.detail or "version could not be parsed"
        return item
    item.version = version_text
    if item.min_version and compare_versions(version_text, item.min_version) < 0:
        item.status = "OUTDATED"
        item.detail = f"found {version_text} < min {item.min_version}"
        return item
    item.status = "OK"
    return item


def maybe_add_writable_warning(item: CheckItem, spec: dict[str, Any]) -> None:
    raw_path = spec.get("writablePathWarning")
    if not raw_path or is_path_writable(raw_path):
        return
    msg = f"{item.id}: {raw_path} is not writable (runtime cache/storage warning)."
    item.warnings.append(msg)


def probe_version_output(item: CheckItem, binary_path: str, spec: dict[str, Any]) -> CheckItem:
    version_args = spec.get("versionArgs")
    if version_args is None:
        item.status = "OK"
        return item
    cmd = [binary_path, *version_args]
    try:
        rc, out, err = run_probe_cmd(cmd, spec.get("versionEnv"))
    except (OSError, subprocess.TimeoutExpired) as exc:
        item.status = "OUTDATED"
        item.detail = f"version probe failed: {exc}"
        return item
    combined = f"{out}\n{err}".strip()
    version_text, _ = parse_version(combined, spec.get("versionRegex"))
    if rc != 0:
        if spec.get("toleratePermissionError") and has_permission_error(combined) and version_text:
            item.warnings.append(f"{item.id}: tolerated PermissionError during version check.")
            return evaluate_version(item, version_text)
        item.status = "OUTDATED"
        item.detail = f"version probe exited {rc}"
        return item
    return evaluate_version(item, version_text)


def probe_binary_dep(spec: dict[str, Any], os_key: str) -> CheckItem:
    item = build_base_item(spec, os_key)
    matched_name, binary_path = resolve_primary_binary(spec)
    if not binary_path:
        alternatives = spec.get("alternativeBinaries", [])
        detail = f"binary '{spec['binary']}' not found"
        if alternatives:
            detail = f"{detail} (alternatives: {', '.join(alternatives)})"
        item.detail = detail
        return item
    item.path = binary_path
    missing_companions = find_missing_companions(spec)
    if missing_companions:
        item.detail = f"missing companion binaries: {', '.join(missing_companions)}"
        return item
    if matched_name != spec["binary"]:
        item.detail = f"using alternative '{matched_name}'"
    probe_version_output(item, binary_path, spec)
    maybe_add_writable_warning(item, spec)
    return item


def probe_command_dep(spec: dict[str, Any], os_key: str) -> CheckItem:
    item = build_base_item(spec, os_key)
    cmd = spec["command"]
    try:
        rc, out, err = run_probe_cmd(cmd, spec.get("versionEnv"))
    except FileNotFoundError:
        item.detail = f"command '{cmd[0]}' not found"
        return item
    except (OSError, subprocess.TimeoutExpired) as exc:
        item.detail = f"command failed: {exc}"
        return item
    combined = f"{out}\n{err}".strip()
    version_text, _ = parse_version(combined, spec.get("versionRegex"))
    if rc != 0:
        item.detail = f"command exited {rc}"
        return item
    if not version_text:
        item.status = "MISSING"
        item.detail = f"expected version pattern not found in '{' '.join(cmd)}'"
        return item
    item.path = shutil.which(cmd[0])
    return evaluate_version(item, version_text)


def probe_dependency(spec: dict[str, Any], os_key: str) -> CheckItem:
    if spec.get("checkType") == "command":
        return probe_command_dep(spec, os_key)
    return probe_binary_dep(spec, os_key)


def check_hardcoded_python(bundle_dir: Path) -> list[str]:
    hits: list[str] = []
    for rel in HARDCODED_PYTHON_TARGETS:
        path = bundle_dir / rel
        if path.is_file() and "/usr/bin/python3" in path.read_text(encoding="utf-8", errors="ignore"):
            hits.append(rel)
    if not hits:
        return []
    joined = ", ".join(hits)
    if Path("/usr/bin/python3").exists():
        return [f"Hardcoded /usr/bin/python3 found in {joined} (non-portable with uv-managed Python on Linux)."]
    return [f"Hardcoded /usr/bin/python3 found in {joined} and /usr/bin/python3 is missing on this host!"]


def check_gh_auth() -> RuntimeItem:
    if os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN"):
        return RuntimeItem(id="gh-auth", status="OK", detail="GH_TOKEN/GITHUB_TOKEN is set (value hidden).")
    gh_bin = shutil.which("gh")
    if not gh_bin:
        return RuntimeItem(id="gh-auth", status="MISSING", detail="gh binary not found.", remediation="Install gh and run 'gh auth login' or set GH_TOKEN.")
    try:
        rc, _, _ = run_probe_cmd([gh_bin, "auth", "status"])
    except (OSError, subprocess.TimeoutExpired):
        rc = 1
    if rc == 0:
        return RuntimeItem(id="gh-auth", status="OK", detail="gh auth status succeeded.")
    return RuntimeItem(
        id="gh-auth",
        status="MISSING",
        detail="gh is not authenticated (or config dir is inaccessible).",
        remediation="Run 'gh auth login' or export GH_TOKEN (headless Linux).",
    )


def safe_is_file(path: Path) -> bool:
    try:
        return path.is_file()
    except OSError:
        return False


def safe_is_dir(path: Path) -> bool:
    try:
        return path.is_dir()
    except OSError:
        return False


def check_jenkins_mcp_env(config_dir: Path) -> RuntimeItem:
    required = ("JENKINS_MCP_URL", "JENKINS_BASIC_AUTH_BASE64")
    missing = [name for name in required if not os.environ.get(name)]
    if not missing:
        return RuntimeItem(id="jenkins-mcp-env", status="OK", detail="Jenkins MCP env vars are set (values hidden).")
    local_mcp = config_dir / "mcp_config.json"
    if safe_is_file(local_mcp):
        return RuntimeItem(
            id="jenkins-mcp-env",
            status="WARN",
            detail=f"Env vars unset ({', '.join(missing)}), but local mcp_config.json exists (not read).",
            remediation="Export env vars before instantiating templates/mcp_config.template.json.",
            optional=True,
        )
    return RuntimeItem(
        id="jenkins-mcp-env",
        status="MISSING",
        detail=f"Missing env vars: {', '.join(missing)}.",
        remediation="Export JENKINS_MCP_URL and JENKINS_BASIC_AUTH_BASE64.",
    )


def get_openspec_base_skills(manifest: dict[str, Any] | None = None) -> tuple[str, ...]:
    section = (manifest or {}).get("openspecBaseSkills")
    if isinstance(section, dict) and isinstance(section.get("skills"), list):
        return tuple(str(name) for name in section["skills"] if name)
    return OPENSPEC_BASE_SKILLS


def check_openspec_base_skills(config_dir: Path, base_skills: tuple[str, ...] | None = None) -> RuntimeItem:
    skills = base_skills if base_skills is not None else OPENSPEC_BASE_SKILLS
    skills_dir = config_dir / "skills"
    total = len(skills)
    missing = [name for name in skills if not safe_is_dir(skills_dir / name)]
    if not missing:
        return RuntimeItem(id="openspec-base-skills", status="OK", detail=f"{total}/{total} openspec base skills present.")
    return RuntimeItem(
        id="openspec-base-skills",
        status="MISSING",
        detail=f"Missing {len(missing)}/{total} base skills: {', '.join(missing)}.",
        remediation="Run 'harness.sh install --with-openspec-skills'.",
    )


def check_notebooklm_storage() -> RuntimeItem:
    if is_path_writable("~/.notebooklm-mcp-cli"):
        return RuntimeItem(id="notebooklm-storage", status="OK", detail="~/.notebooklm-mcp-cli is writable.")
    return RuntimeItem(
        id="notebooklm-storage",
        status="WARN",
        detail="~/.notebooklm-mcp-cli is not writable.",
        remediation="Mount a writable volume or allow write access to ~/.notebooklm-mcp-cli.",
        optional=True,
    )


def run_runtime_checks(config_dir: Path, base_skills: tuple[str, ...] | None = None) -> list[RuntimeItem]:
    return [
        check_gh_auth(),
        check_jenkins_mcp_env(config_dir),
        check_openspec_base_skills(config_dir, base_skills),
        check_notebooklm_storage(),
    ]


def collect_warnings(dependencies: list[CheckItem], bundle_dir: Path) -> list[str]:
    warnings: list[str] = []
    for item in dependencies:
        warnings.extend(item.warnings)
    warnings.extend(check_hardcoded_python(bundle_dir))
    return warnings


def build_report(args: argparse.Namespace) -> Report:
    bundle_dir = Path(args.bundle_dir).resolve()
    manifest_path = Path(args.manifest).resolve() if args.manifest else bundle_dir / "manifest.json"
    manifest = load_manifest(manifest_path)
    selected = resolve_profiles(args.profile, available_profiles(manifest))
    os_key, os_detail = detect_os(args.os)
    deps = [
        probe_dependency(spec, os_key)
        for spec in manifest["dependencies"]
        if spec.get("profile") in selected
    ]
    config_dir = Path(os.environ.get("GEMINI_CONFIG_DIR", str(Path.home() / ".gemini" / "config")))
    base_skills = get_openspec_base_skills(manifest)
    runtime = run_runtime_checks(config_dir, base_skills) if args.runtime else []
    warnings = collect_warnings(deps, bundle_dir)
    return Report(
        schema_version=str(manifest.get("schemaVersion", "1.0")),
        os_key=os_key,
        os_detail=os_detail,
        profiles=selected,
        runtime_enabled=bool(args.runtime),
        dependencies=deps,
        runtime=runtime,
        warnings=warnings,
    )


def compute_summary(report: Report) -> dict[str, Any]:
    dep_fail = sum(1 for item in report.dependencies if item.status != "OK" and not item.optional)
    rt_fail = sum(1 for item in report.runtime if item.status == "MISSING" and not item.optional)
    rt_warn = sum(1 for item in report.runtime if item.status == "WARN")
    return {
        "dependenciesTotal": len(report.dependencies),
        "dependenciesOk": sum(1 for item in report.dependencies if item.status == "OK"),
        "dependenciesFailed": dep_fail,
        "runtimeTotal": len(report.runtime),
        "runtimeFailed": rt_fail,
        "runtimeWarnings": rt_warn,
        "warningsCount": len(report.warnings) + rt_warn,
    }


def is_report_ok(report: Report, strict_warnings: bool) -> bool:
    summary = compute_summary(report)
    if summary["dependenciesFailed"] > 0 or summary["runtimeFailed"] > 0:
        return False
    if strict_warnings and summary["warningsCount"] > 0:
        return False
    return True


def format_json(report: Report, strict_warnings: bool) -> str:
    payload = {
        "schemaVersion": report.schema_version,
        "os": report.os_key,
        "osDetail": report.os_detail,
        "profiles": report.profiles,
        "runtimeEnabled": report.runtime_enabled,
        "ok": is_report_ok(report, strict_warnings),
        "summary": compute_summary(report),
        "dependencies": [asdict(item) for item in report.dependencies],
        "runtime": [asdict(item) for item in report.runtime],
        "warnings": report.warnings,
    }
    return json.dumps(payload, indent=2, ensure_ascii=False)


def format_install_block(report: Report) -> str:
    lines: list[str] = []
    for item in report.dependencies:
        if item.status == "OK":
            continue
        lines.append(f"# {item.id} ({item.status})")
        lines.append(item.install_cmd or f"# No install command defined for {report.os_key}")
    if not lines:
        return "# All selected dependencies are already satisfied."
    return "\n".join(lines)


def format_dep_rows(dependencies: list[CheckItem]) -> list[str]:
    lines = [
        f"{'PROFILE':<16} {'TOOL':<20} {'STATUS':<9} {'VERSION':<10} PATH / DETAIL",
        "-" * 84,
    ]
    for item in dependencies:
        info = item.path or ""
        if item.detail:
            info = f"{info} ({item.detail})" if info else item.detail
        lines.append(f"{item.profile:<16} {item.id:<20} {item.status:<9} {(item.version or '-'):<10} {info}")
    return lines


def format_runtime_rows(runtime: list[RuntimeItem]) -> list[str]:
    if not runtime:
        return []
    lines = ["", "RUNTIME", "-" * 78]
    for item in runtime:
        suffix = f" -> {item.remediation}" if item.status != "OK" and item.remediation else ""
        lines.append(f"{item.id:<22} {item.status:<9} {item.detail}{suffix}")
    return lines


def format_remediation(report: Report) -> list[str]:
    missing = [item for item in report.dependencies if item.status != "OK"]
    if not missing:
        return []
    lines = ["", f"INSTALL HINTS ({report.os_key})"]
    for item in missing:
        lines.append(f"- {item.id} ({item.status}): {item.install_cmd or 'n/a'}")
    return lines


def format_table(report: Report) -> str:
    header = [
        f"OS: {report.os_key} ({report.os_detail}) | Profiles: {', '.join(report.profiles)}",
        "",
    ]
    lines = header + format_dep_rows(report.dependencies) + format_runtime_rows(report.runtime)
    if report.warnings:
        lines.extend(["", "WARNINGS"])
        lines.extend(f"- {msg}" for msg in report.warnings)
    lines.extend(format_remediation(report))
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Check harness-bundle prerequisites in read-only mode.")
    parser.add_argument("--profile", default=DEFAULT_PROFILES, help="Comma-separated profiles or 'all' (default: core,bundle).")
    parser.add_argument("--runtime", action="store_true", help="Also run runtime checks (auth/env/skills/storage).")
    parser.add_argument("--json", action="store_true", help="Output structured JSON report.")
    parser.add_argument("--print-install", action="store_true", help="Print install commands for missing/outdated deps only.")
    parser.add_argument("--os", choices=("auto", "macos", "ubuntu"), default="auto", help="Override target OS for install hints.")
    parser.add_argument("--manifest", help="Path to manifest.json (defaults to <bundle-dir>/manifest.json).")
    parser.add_argument("--bundle-dir", default=str(Path(__file__).resolve().parent.parent), help="Path to harness-bundle root.")
    parser.add_argument("--strict-warnings", action="store_true", help="Exit 1 if any warning is emitted.")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        report = build_report(args)
    except ValueError as exc:
        if args.json:
            print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        else:
            print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(format_json(report, args.strict_warnings))
    elif args.print_install:
        print(format_install_block(report))
    else:
        print(format_table(report))
    return 0 if is_report_ok(report, args.strict_warnings) else 1


if __name__ == "__main__":
    raise SystemExit(main())

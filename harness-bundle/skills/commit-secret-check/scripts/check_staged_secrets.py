#!/usr/bin/env python3
"""Detect sensitive data (secrets, tokens, prod .env, keys) before Git commits.

Supports two modes:
- CLI mode (default): scans staged changes in a Git repo, prints a report,
  exits 0 when clean or 1 when sensitive data is detected.
- Antigravity PreToolUse hook mode (--hook): reads hook JSON payload on stdin,
  checks git add / git commit commands, and emits {} or {"decision": "deny", ...}.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

# Filenames explicitly allowed as templates or dedicated test env files
ALLOWED_ENV_EXACT = {
    ".env.example",
    ".env.sample",
    ".env.template",
    ".env.dist",
    ".env.test",
    ".env.testing",
    "test.env",
    "testing.env",
}

ALLOWED_ENV_SUFFIXES = (
    ".example",
    ".sample",
    ".template",
    ".dist",
    ".test.env",
    ".testing.env",
)

# Forbidden sensitive files (prod/local env, private keys, credential stores)
FORBIDDEN_EXACT_NAMES = {
    ".env",
    ".pypirc",
    ".netrc",
    ".htpasswd",
    "id_rsa",
    "id_dsa",
    "id_ecdsa",
    "id_ed25519",
    "credentials.json",
    "kubeconfig",
}

FORBIDDEN_EXTENSIONS = (
    ".pem",
    ".key",
    ".p12",
    ".pfx",
    ".jks",
    ".keystore",
    ".kubeconfig",
)

FORBIDDEN_NAME_PATTERNS = (
    re.compile(r"^\.env\..+$", re.IGNORECASE),
    re.compile(r"^client_secret.*\.json$", re.IGNORECASE),
    re.compile(r"^service[-_]account.*\.json$", re.IGNORECASE),
    re.compile(r"^secrets?\.ya?ml$", re.IGNORECASE),
    re.compile(r"^vault\.ya?ml$", re.IGNORECASE),
)

# High-confidence secret patterns (blocked everywhere unless unmistakably dummy)
HIGH_CONFIDENCE_PATTERNS: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    ("Clé privée PEM/SSH", re.compile(r"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----")),
    ("Clé API Google", re.compile(r"\bAIza[0-9A-Za-z\-_]{35}\b")),
    ("Client secret OAuth Google", re.compile(r"\bGOCSPX-[0-9A-Za-z\-_]{24,}\b")),
    ("Clé d'accès AWS", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("Token GitHub", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9_]{36,}|github_pat_[A-Za-z0-9_]{22,})\b")),
    ("Token GitLab", re.compile(r"\bglpat-[A-Za-z0-9\-_]{20,}\b")),
    ("Token Slack", re.compile(r"\bxox[baprs]-[0-9A-Za-z\-]{10,}\b")),
    ("Clé Stripe live", re.compile(r"\b[sr]k_live_[0-9A-Za-z]{24,}\b")),
    ("Clé API OpenAI/Anthropic", re.compile(r"\bsk-(?:proj|ant)-[A-Za-z0-9\-_]{20,}\b")),
    ("Clé SendGrid", re.compile(r"\bSG\.[A-Za-z0-9\-_]{22}\.[A-Za-z0-9\-_]{43}\b")),
    (
        "Token JWT",
        re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"),
    ),
    (
        "URL avec identifiants intégrés",
        re.compile(r"\b(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis|amqp|https?)://[^/\s:@]+:[^/\s@]+@[^/\s]+"),
    ),
)

# Generic secret assignments: KEY=value or key: "value"
SECRET_ASSIGNMENT_RE = re.compile(
    r"""(?ix)
    (?:^|[\s,{'"`])
    (?P<key>
        [A-Z0-9_.-]*
        (?:SECRET_KEY|CLIENT_SECRET|API_KEY|ACCESS_TOKEN|REFRESH_TOKEN|AUTH_TOKEN|
           BEARER_TOKEN|PRIVATE_KEY|SIGNING_KEY|ENCRYPTION_KEY|WEBHOOK_SECRET|
           JWT_SECRET|OAUTH_SECRET|TOKEN|PASSWORD|PASSWD|DB_PWD|SECRET)
    )
    ['"`]?\s*[:=]\s*
    (?P<val>"[^"\n]+"|'[^'\n]+'|[^\s#,;\]}]+)
    """
)

# Explicit test/placeholder value markers
PSEUDO_SECRET_MARKERS = (
    "test",
    "fake",
    "dummy",
    "mock",
    "example",
    "sample",
    "placeholder",
    "changeme",
    "change-me",
    "change_me",
    "replace-me",
    "replace_me",
    "your_",
    "your-",
    "todo",
    "fixme",
    "xxx",
    "not-a-secret",
    "not_a_secret",
    "dev-only",
    "dev_only",
    "local-dev",
    "local_dev",
    "insecure",
)

TEMPLATE_VALUE_PATTERNS = (
    re.compile(r"^\$\{?.+\}?$"),
    re.compile(r"^<[^<>]+>$"),
    re.compile(r"^\{\{.*\}\}$"),
    re.compile(r"^env(?:\.\w+)?\("),
    re.compile(r"^os\.(?:environ|getenv)"),
    re.compile(r"^settings\."),
    re.compile(r"^(?:None|null|true|false|True|False|\*+|_+)$"),
)

TEST_PATH_SEGMENTS = {
    "test",
    "tests",
    "__tests__",
    "spec",
    "specs",
    "fixture",
    "fixtures",
    "mock",
    "mocks",
}

GIT_COMMIT_RE = re.compile(r"(?:^|[;&|]\s*|\s)git(?:\s+-\w+(?:\s+\S+)?)*\s+commit\b")
GIT_ADD_RE = re.compile(r"(?:^|[;&|]\s*|\s)git(?:\s+-\w+(?:\s+\S+)?)*\s+add\b")


def mask_value(raw: str) -> str:
    """Return a partially redacted representation of a sensitive string."""
    cleaned = raw.strip().strip("'\"")
    if len(cleaned) <= 8:
        return "****"
    return f"{cleaned[:4]}****{cleaned[-3:]}"


def shannon_entropy(text: str) -> float:
    """Compute Shannon entropy in bits per character."""
    if not text:
        return 0.0
    counts: Dict[str, int] = {}
    for ch in text:
        counts[ch] = counts.get(ch, 0) + 1
    length = float(len(text))
    return -sum((c / length) * math.log2(c / length) for c in counts.values())


def is_test_or_template_path(rel_path: str) -> bool:
    """Return True if path is a dedicated test file or configuration template."""
    path = Path(rel_path)
    name = path.name.lower()
    if name in ALLOWED_ENV_EXACT or name.endswith(ALLOWED_ENV_SUFFIXES):
        return True
    if name.startswith("test_") or name.endswith(("_test.py", ".test.js", ".test.ts", ".spec.js", ".spec.ts")):
        return True
    parts = {p.lower() for p in path.parts[:-1]}
    return bool(parts & TEST_PATH_SEGMENTS)


def is_forbidden_filename(rel_path: str) -> Optional[str]:
    """Return a reason if the filename itself should never be committed."""
    name = Path(rel_path).name
    lower = name.lower()
    if lower in ALLOWED_ENV_EXACT or lower.endswith(ALLOWED_ENV_SUFFIXES):
        return None
    if lower in FORBIDDEN_EXACT_NAMES:
        return f"Fichier sensible interdit au commit : {rel_path}"
    if any(lower.endswith(ext) for ext in FORBIDDEN_EXTENSIONS):
        return f"Clé/certificat interdit au commit : {rel_path}"
    for pattern in FORBIDDEN_NAME_PATTERNS:
        if pattern.match(name):
            return f"Fichier d'environnement ou de secrets interdit au commit : {rel_path}"
    return None


def is_placeholder_or_pseudo_secret(value: str, is_test_file: bool) -> bool:
    """Determine if a literal value is a safe placeholder or test pseudo-secret."""
    stripped = value.strip().strip("'\"")
    if not stripped:
        return True
    if any(p.match(stripped) for p in TEMPLATE_VALUE_PATTERNS):
        return True
    lower = stripped.lower()
    if any(marker in lower for marker in PSEUDO_SECRET_MARKERS):
        return True
    # Allow conventional local docker-compose db password "postgres" in compose/template/test files
    if lower == "postgres":
        return True
    # Even in test files, reject long high-entropy opaque strings without explicit test markers
    if is_test_file:
        if len(stripped) >= 16 and shannon_entropy(stripped) >= 3.6:
            return False
        return len(stripped) <= 12 and stripped.isalpha()
    return False


def is_safe_url_credentials(url: str, is_test_file: bool) -> bool:
    """Allow URLs with dummy credentials only when clearly pointing to local/test targets."""
    lower = url.lower()
    if any(marker in lower for marker in PSEUDO_SECRET_MARKERS):
        return True
    if is_test_file and ("localhost" in lower or "127.0.0.1" in lower):
        return True
    return False


def scan_added_line(rel_path: str, line_no: int, line: str) -> List[str]:
    """Scan a single added line for high-confidence secrets or unsafe assignments."""
    findings: List[str] = []
    test_file = is_test_or_template_path(rel_path)

    for label, pattern in HIGH_CONFIDENCE_PATTERNS:
        match = pattern.search(line)
        if not match:
            continue
        matched = match.group(0)
        if label == "URL avec identifiants intégrés" and is_safe_url_credentials(matched, test_file):
            continue
        if test_file and any(m in matched.lower() for m in ("example", "dummy", "fake", "placeholder")):
            continue
        findings.append(f"{rel_path}:{line_no} — {label} détecté ({mask_value(matched)})")
        return findings

    # In Markdown documentation, keep high-confidence secret scans active
    # while skipping prose-prone generic KEY: value descriptions.
    if Path(rel_path).suffix.lower() == ".md":
        return findings

    for match in SECRET_ASSIGNMENT_RE.finditer(line):
        key = match.group("key")
        val = match.group("val")
        # Ignore markdown/doc explanations or code expressions without quotes that look like identifiers
        cleaned = val.strip().strip("'\"")
        if not cleaned or cleaned.startswith(("${", "$", "env(", "os.", "settings.")):
            continue
        if is_placeholder_or_pseudo_secret(val, test_file):
            continue
        if test_file:
            findings.append(
                f"{rel_path}:{line_no} — Valeur suspecte pour {key} ({mask_value(val)}) : "
                "utilisez un pseudo-secret explicite (ex. test-..., fake-..., dummy-...)"
            )
        else:
            findings.append(
                f"{rel_path}:{line_no} — Secret potentiel assigné à {key} ({mask_value(val)})"
            )
    return findings


def run_git(args: Sequence[str], cwd: str) -> Tuple[int, str]:
    """Run a git command in cwd and return (returncode, stdout)."""
    proc = subprocess.run(
        ["git", *args],
        cwd=cwd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )
    return proc.returncode, proc.stdout


def parse_unified_diff_and_scan(diff_text: str) -> List[str]:
    """Parse git unified=0 diff output and scan every added line."""
    findings: List[str] = []
    current_file: Optional[str] = None
    current_line = 0
    hunk_re = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")

    for raw_line in diff_text.splitlines():
        if raw_line.startswith("+++ b/"):
            current_file = raw_line[6:]
            continue
        if raw_line.startswith("+++ /dev/null"):
            current_file = None
            continue
        hunk_match = hunk_re.match(raw_line)
        if hunk_match:
            current_line = int(hunk_match.group(1))
            continue
        if current_file and raw_line.startswith("+") and not raw_line.startswith("+++"):
            findings.extend(scan_added_line(current_file, current_line, raw_line[1:]))
            current_line += 1
    return findings


def scan_staged(cwd: str) -> List[str]:
    """Scan all files and added lines currently staged in the Git index."""
    rc, _ = run_git(["rev-parse", "--is-inside-work-tree"], cwd)
    if rc != 0:
        return []

    findings: List[str] = []
    _, status_out = run_git(["diff", "--cached", "--name-status", "--diff-filter=ACMR"], cwd)
    for line in status_out.splitlines():
        parts = line.split("\t")
        if len(parts) >= 2:
            rel_path = parts[-1]
            reason = is_forbidden_filename(rel_path)
            if reason:
                findings.append(reason)

    _, diff_out = run_git(["diff", "--cached", "--unified=0", "--diff-filter=ACMR"], cwd)
    findings.extend(parse_unified_diff_and_scan(diff_out))
    return findings


def scan_working_tree_paths(cwd: str, paths: Sequence[str]) -> List[str]:
    """Scan specific files on disk (used when git add/commit -a stages them in-flight)."""
    findings: List[str] = []
    root = Path(cwd)
    for rel in paths:
        reason = is_forbidden_filename(rel)
        if reason:
            findings.append(reason)
            continue
        full = root / rel
        if not full.is_file():
            continue
        try:
            content = full.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for idx, line in enumerate(content.splitlines(), start=1):
            findings.extend(scan_added_line(rel, idx, line))
    return findings


def extract_git_add_targets(command: str, cwd: str) -> List[str]:
    """Extract candidate file paths targeted by a git add command."""
    targets: List[str] = []
    for segment in re.split(r"&&|\|\||;|\n", command):
        if not GIT_ADD_RE.search(segment):
            continue
        try:
            tokens = shlex.split(segment)
        except ValueError:
            continue
        if "add" not in tokens:
            continue
        add_idx = tokens.index("add")
        args = tokens[add_idx + 1 :]
        if any(flag in args for flag in ("-A", "--all", ".", "-u", "--update")):
            _, porcelain = run_git(["status", "--porcelain"], cwd)
            for line in porcelain.splitlines():
                if len(line) > 3:
                    targets.append(line[3:].strip().strip('"'))
        else:
            targets.extend(arg for arg in args if not arg.startswith("-"))
    return targets


def resolve_effective_cwd(command: str, default_cwd: str) -> str:
    """Resolve effective working directory if command starts with cd <dir> or git -C <dir>."""
    cd_match = re.match(r"^\s*cd\s+([^\s;&|]+)\s*(?:&&|;)", command)
    if cd_match:
        candidate = os.path.expanduser(cd_match.group(1).strip("'\""))
        resolved = candidate if os.path.isabs(candidate) else os.path.join(default_cwd, candidate)
        if os.path.isdir(resolved):
            return resolved
    git_c_match = re.search(r"\bgit\s+-C\s+([^\s;&|]+)", command)
    if git_c_match:
        candidate = os.path.expanduser(git_c_match.group(1).strip("'\""))
        resolved = candidate if os.path.isabs(candidate) else os.path.join(default_cwd, candidate)
        if os.path.isdir(resolved):
            return resolved
    return default_cwd


def handle_hook() -> int:
    """Handle Antigravity PreToolUse JSON payload from stdin."""
    try:
        payload = json.load(sys.stdin)
    except Exception:
        print("{}")
        return 0

    tool_call = payload.get("toolCall") or {}
    if tool_call.get("name") != "run_command":
        print("{}")
        return 0

    args = tool_call.get("args") or {}
    command = args.get("CommandLine") or ""
    if not command:
        print("{}")
        return 0

    has_commit = bool(GIT_COMMIT_RE.search(command))
    has_add = bool(GIT_ADD_RE.search(command))
    if not has_commit and not has_add:
        print("{}")
        return 0

    cwd = resolve_effective_cwd(command, payload.get("cwd") or os.getcwd())
    findings: List[str] = []

    if has_add:
        add_targets = extract_git_add_targets(command, cwd)
        findings.extend(scan_working_tree_paths(cwd, add_targets))

    if has_commit:
        findings.extend(scan_staged(cwd))
        if re.search(r"\bcommit\b[^\n;|&]*(?:\s-[a-zA-Z]*a|\s--all\b)", command):
            _, modified_out = run_git(["diff", "--name-only"], cwd)
            findings.extend(scan_working_tree_paths(cwd, modified_out.splitlines()))

    deduped = list(dict.fromkeys(findings))
    if deduped:
        summary = "\n".join(f"- {item}" for item in deduped[:15])
        reason = (
            "Blocage sécurité (commit-secret-guard) : données sensibles ou fichiers interdits détectés "
            "(seuls des pseudo-secrets dédiés aux tests sont autorisés) :\n"
            f"{summary}"
        )
        print(json.dumps({"decision": "deny", "reason": reason}, ensure_ascii=False))
        return 0

    print("{}")
    return 0


def handle_cli(cwd: str) -> int:
    """Run direct CLI audit of currently staged Git changes."""
    findings = list(dict.fromkeys(scan_staged(cwd)))
    if not findings:
        print("OK: aucune donnée sensible détectée dans les fichiers stagés.")
        return 0

    print("ALERTE: données sensibles ou fichiers interdits détectés dans l'index Git :")
    for item in findings:
        print(f"  - {item}")
    print("\nSeuls les pseudo-secrets explicitement dédiés aux tests sont autorisés.")
    return 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Check Git staged changes for sensitive secrets.")
    parser.add_argument("--hook", action="store_true", help="Run as Antigravity PreToolUse hook")
    parser.add_argument("--cwd", default=os.getcwd(), help="Target Git repository directory (CLI mode)")
    args = parser.parse_args()

    if args.hook:
        return handle_hook()
    return handle_cli(args.cwd)


if __name__ == "__main__":
    sys.exit(main())

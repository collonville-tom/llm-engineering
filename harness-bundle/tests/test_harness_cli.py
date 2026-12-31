#!/usr/bin/env python3
"""Unit and integration tests for bundle_installer, harness_cli, and harness.sh."""

from __future__ import annotations

import io
from contextlib import redirect_stdout
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

BUNDLE_DIR = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = BUNDLE_DIR / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import bundle_installer as bi  # noqa: E402
import harness_cli as hc  # noqa: E402


def make_full_fixture_bundle(root: Path, include_symlink_only: bool = True) -> Path:
    bundle = root / "bundle"
    for rel in ("rules", "skills/demo", "scripts", "templates"):
        (bundle / rel).mkdir(parents=True)
    (bundle / "rules" / "base.md").write_text("# Base\n", encoding="utf-8")
    (bundle / "skills" / "demo" / "SKILL.md").write_text("# Demo\n", encoding="utf-8")
    (bundle / "templates" / "hooks.template.json").write_text("{}\n", encoding="utf-8")
    (bundle / "templates" / "mcp_config.template.json").write_text('{"mcpServers": {}}\n', encoding="utf-8")
    scanner_dst = bundle / "skills" / "commit-secret-check" / "scripts" / "check_staged_secrets.py"
    scanner_dst.parent.mkdir(parents=True)
    shutil.copy2(
        BUNDLE_DIR / "skills" / "commit-secret-check" / "scripts" / "check_staged_secrets.py",
        scanner_dst,
    )
    for name in (
        "bundle_installer.py",
        "harness_cli.py",
        "install_tools.py",
        "check_prerequisites.py",
        "sync_from_local.py",
        "sync_third_party_skills.py",
        "check_harness_bundle_sync.py",
    ):
        shutil.copy2(SCRIPTS_DIR / name, bundle / "scripts" / name)
    shutil.copy2(BUNDLE_DIR / "harness.sh", bundle / "harness.sh")
    (bundle / "harness.sh").chmod(0o755)
    scripts_entries = [{"name": "check_harness_bundle_sync.py", "source": "scripts/check_harness_bundle_sync.py"}]
    if include_symlink_only:
        scripts_entries.append({"name": "harness.sh", "source": "harness.sh", "symlinkOnly": True})
    manifest = {
        "schemaVersion": "1.1",
        "rules": [{"name": "base.md", "source": "rules/base.md"}],
        "skills": [
            {"name": "demo", "source": "skills/demo"},
            {"name": "commit-secret-check", "source": "skills/commit-secret-check"},
        ],
        "scripts": scripts_entries,
        "templates": ["templates/hooks.template.json", "templates/mcp_config.template.json"],
        "dependencyProfiles": {"core": "Core tools"},
        "dependencies": [
            {"id": "git", "profile": "core", "binary": "git", "versionArgs": ["--version"], "minVersion": "2.0.0"}
        ],
    }
    (bundle / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    (bundle / "skills-lock.json").write_text(json.dumps({"version": 2, "skills": {}}, indent=2) + "\n", encoding="utf-8")
    return bundle


def make_isolated_bundle(root: Path) -> Path:
    bundle = root / "bundle"
    (bundle / "rules").mkdir(parents=True)
    (bundle / "skills" / "demo").mkdir(parents=True)
    (bundle / "scripts").mkdir(parents=True)
    (bundle / "rules" / "base.md").write_text("# Base\n", encoding="utf-8")
    (bundle / "skills" / "demo" / "SKILL.md").write_text("# Demo\n", encoding="utf-8")
    (bundle / "scripts" / "helper.py").write_text("print('ok')\n", encoding="utf-8")
    for name in ("bundle_installer.py", "harness_cli.py", "sync_third_party_skills.py", "check_prerequisites.py"):
        shutil.copy2(SCRIPTS_DIR / name, bundle / "scripts" / name)
    shutil.copy2(BUNDLE_DIR / "harness.sh", bundle / "harness.sh")
    (bundle / "harness.sh").chmod(0o755)
    manifest = {
        "schemaVersion": "1.1",
        "rules": [{"name": "base.md", "source": "rules/base.md"}],
        "skills": [{"name": "demo", "source": "skills/demo"}],
        "scripts": [{"name": "helper.py", "source": "scripts/helper.py"}],
    }
    (bundle / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    (bundle / "skills-lock.json").write_text(json.dumps({"version": 2, "skills": {}}, indent=2) + "\n", encoding="utf-8")
    return bundle


class HarnessInstallBehaviorTests(unittest.TestCase):
    def test_symlink_mode_and_check_and_idempotency(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bundle = make_isolated_bundle(root)
            target = root / "target"
            res = subprocess.run(
                [str(bundle / "harness.sh"), "install", "--mode", "symlink", "--target", str(target)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertTrue((target / "rules" / "base.md").is_symlink())
            self.assertTrue((target / "skills" / "demo").is_symlink())
            self.assertTrue((target / "scripts" / "helper.py").is_symlink())
            re_run = subprocess.run(
                [str(bundle / "harness.sh"), "install", "--mode", "symlink", "--target", str(target)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(re_run.returncode, 0, re_run.stderr)
            chk = subprocess.run(
                [str(bundle / "harness.sh"), "check", "--mode", "symlink", "--no-skills", "--target", str(target)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(chk.returncode, 0, chk.stderr)

    def test_copy_mode_check_and_dry_run(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bundle = make_isolated_bundle(root)
            dry_target = root / "dry"
            dry = subprocess.run(
                [str(bundle / "harness.sh"), "install", "--mode", "copy", "--dry-run", "--target", str(dry_target)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(dry.returncode, 0, dry.stderr)
            self.assertFalse(dry_target.exists())

            copy_target = root / "copy"
            res = subprocess.run(
                [str(bundle / "harness.sh"), "install", "--mode", "copy", "--target", str(copy_target)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertTrue((copy_target / "rules" / "base.md").is_file())
            self.assertFalse((copy_target / "rules" / "base.md").is_symlink())
            chk = subprocess.run(
                [str(bundle / "harness.sh"), "check", "--mode", "copy", "--no-skills", "--target", str(copy_target)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(chk.returncode, 0, chk.stderr)

    def test_refuses_without_replace_and_backs_up_with_replace(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bundle = make_isolated_bundle(root)
            target = root / "target"
            (target / "rules").mkdir(parents=True)
            (target / "rules" / "base.md").write_text("# Old\n", encoding="utf-8")

            refused = subprocess.run(
                [str(bundle / "harness.sh"), "install", "--mode", "symlink", "--target", str(target)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(refused.returncode, 1)
            self.assertFalse((target / "rules" / "base.md").is_symlink())

            replaced = subprocess.run(
                [str(bundle / "harness.sh"), "install", "--mode", "symlink", "--replace", "--target", str(target)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(replaced.returncode, 0, replaced.stderr)
            self.assertTrue((target / "rules" / "base.md").is_symlink())
            backups = list(target.glob(".backup-*"))
            self.assertEqual(len(backups), 1)
            self.assertEqual((backups[0] / "rules" / "base.md").read_text(encoding="utf-8"), "# Old\n")


class BundleInstallerTests(unittest.TestCase):
    def test_filter_entries_symlink_only(self) -> None:
        entries = [
            bi.ManifestEntry("scripts", "guard.py", "scripts/guard.py", False),
            bi.ManifestEntry("scripts", "harness.sh", "harness.sh", True),
        ]
        sym_ok, sym_skip = bi.filter_entries(entries, "symlink")
        self.assertEqual(len(sym_ok), 2)
        self.assertEqual(sym_skip, [])
        copy_ok, copy_skip = bi.filter_entries(entries, "copy")
        self.assertEqual([e.name for e in copy_ok], ["guard.py"])
        self.assertEqual([e.name for e in copy_skip], ["harness.sh"])

    def test_copy_and_symlink_modes_with_symlink_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bundle = make_full_fixture_bundle(root)
            sym_target = root / "sym"
            sym_rep = bi.run_bundle_action(bundle, sym_target, mode="symlink", action="install")
            self.assertFalse(sym_rep.failed)
            self.assertTrue((sym_target / "scripts" / "harness.sh").is_symlink())
            self.assertTrue((sym_target / "scripts" / "check_harness_bundle_sync.py").is_symlink())
            self.assertFalse(bi.run_bundle_action(bundle, sym_target, mode="symlink", action="check").failed)

            copy_target = root / "copy"
            copy_rep = bi.run_bundle_action(bundle, copy_target, mode="copy", action="install")
            self.assertFalse(copy_rep.failed)
            self.assertFalse((copy_target / "scripts" / "harness.sh").exists())
            self.assertTrue((copy_target / "scripts" / "check_harness_bundle_sync.py").is_file())
            skipped = [i for i in copy_rep.items if i.status == "SKIPPED"]
            self.assertEqual([i.rel for i in skipped], ["scripts/harness.sh"])
            copy_chk = bi.run_bundle_action(bundle, copy_target, mode="copy", action="check")
            self.assertFalse(copy_chk.failed)


class HarnessCliTests(unittest.TestCase):
    def _run_cli(self, argv: list[str]) -> tuple[int, str]:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = hc.main(argv)
        return rc, buf.getvalue()

    def test_install_offline_default_and_check_deps_fail_fast(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bundle = make_full_fixture_bundle(root)
            target = root / "cfg"
            skills = root / "skills"
            rc, out = self._run_cli(
                ["--bundle-dir", str(bundle), "install", "--target", str(target), "--skills-target", str(skills), "--json"]
            )
            self.assertEqual(rc, 0)
            payload = json.loads(out)
            self.assertTrue(payload["ok"])
            self.assertNotIn("deps", payload)
            self.assertNotIn("skills", payload)
            self.assertFalse(skills.exists())

            bad_manifest = root / "bad.json"
            bad_manifest.write_text(
                json.dumps(
                    {
                        "schemaVersion": "1.1",
                        "dependencyProfiles": {"core": "core"},
                        "dependencies": [
                            {"id": "absent", "profile": "core", "binary": "no-such-bin-999", "versionArgs": None}
                        ],
                    }
                ),
                encoding="utf-8",
            )
            fail_target = root / "fail-cfg"
            rc_fail, out_fail = self._run_cli(
                [
                    "--bundle-dir",
                    str(bundle),
                    "install",
                    "--check-deps",
                    "--deps-manifest",
                    str(bad_manifest),
                    "--deps-profile",
                    "core",
                    "--target",
                    str(fail_target),
                    "--json",
                ]
            )
            self.assertEqual(rc_fail, 1)
            self.assertFalse(fail_target.exists())
            self.assertFalse(json.loads(out_fail)["ok"])

    def test_install_with_openspec_skills_isolated_and_dry_run(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bundle = make_full_fixture_bundle(root)
            target = root / "cfg"
            work_cwd = root / "cwd"
            work_cwd.mkdir()
            log_file = root / "openspec-call.json"
            fake_bin = root / "bin"
            fake_bin.mkdir()
            fake_cli = fake_bin / "openspec"
            fake_cli.write_text(
                f"#!/usr/bin/env python3\nimport json, os, sys\nopen({str(log_file)!r}, 'w').write(json.dumps({{'argv': sys.argv[1:], 'tel': os.environ.get('OPENSPEC_TELEMETRY')}}))\n",
                encoding="utf-8",
            )
            fake_cli.chmod(0o755)
            prev_cwd = os.getcwd()
            env_patch = {"PATH": f"{fake_bin}:{os.environ.get('PATH', '')}"}
            try:
                os.chdir(work_cwd)
                with mock.patch.dict(os.environ, env_patch, clear=False):
                    rc_dry, out_dry = self._run_cli(
                        ["--bundle-dir", str(bundle), "install", "--target", str(target), "--with-openspec-skills", "--dry-run", "--json"]
                    )
                    self.assertEqual(rc_dry, 0)
                    self.assertEqual(json.loads(out_dry)["openspecSkills"]["status"], "WOULD_INSTALL")
                    self.assertFalse(log_file.exists())

                    rc_run, out_run = self._run_cli(
                        ["--bundle-dir", str(bundle), "install", "--target", str(target), "--with-openspec-skills", "--openspec-tools", "antigravity-cli,agents", "--json"]
                    )
                    self.assertEqual(rc_run, 0)
                    self.assertEqual(json.loads(out_run)["openspecSkills"]["status"], "INSTALLED")
                    recorded = json.loads(log_file.read_text(encoding="utf-8"))
                    self.assertEqual(recorded["tel"], "0")
                    self.assertEqual(recorded["argv"][:7], ["init", "--scope", "global", "--tools", "antigravity-cli,agents", "--force", "--no-animation"])
                    self.assertFalse((work_cwd / "openspec").exists())

                    rc_bad, out_bad = self._run_cli(
                        ["--bundle-dir", str(bundle), "install", "--target", str(target), "--with-openspec-skills", "--openspec-tools", " , ", "--json"]
                    )
                    self.assertEqual(rc_bad, 2)
                    self.assertFalse(json.loads(out_bad)["ok"])
            finally:
                os.chdir(prev_cwd)

    def test_sync_default_local_diff_and_combined_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bundle = make_full_fixture_bundle(root)
            target = root / "cfg"
            self._run_cli(["--bundle-dir", str(bundle), "install", "--target", str(target), "--json"])
            skills_dir = root / "skills"
            (skills_dir / "alpha").mkdir(parents=True)
            (skills_dir / "alpha" / "SKILL.md").write_text("# Alpha\n", encoding="utf-8")
            missing_lock = root / "absent-global.json"

            # Default sync ignores skills even if global lockfile is absent.
            rc, out = self._run_cli(
                [
                    "--bundle-dir",
                    str(bundle),
                    "sync",
                    "--source",
                    str(target),
                    "--global-lock",
                    str(missing_lock),
                    "--json",
                ]
            )
            self.assertEqual(rc, 0)
            payload = json.loads(out)
            self.assertTrue(payload["ok"])
            self.assertEqual(payload["mode"], "diff")
            self.assertIn("local", payload)
            self.assertNotIn("skills", payload)

            # Combined --local --skills --diff does not modify skills-lock.json.
            global_lock = root / "global.json"
            global_lock.write_text(
                json.dumps(
                    {
                        "version": 3,
                        "skills": {
                            "alpha": {
                                "source": "org/a",
                                "sourceType": "github",
                                "skillPath": "skills/alpha/SKILL.md",
                                "commit": "a" * 40,
                            }
                        },
                    }
                ),
                encoding="utf-8",
            )
            lockfile = bundle / "skills-lock.json"
            before = lockfile.read_text(encoding="utf-8")
            rc_comb, out_comb = self._run_cli(
                [
                    "--bundle-dir",
                    str(bundle),
                    "sync",
                    "--local",
                    "--skills",
                    "--diff",
                    "--source",
                    str(target),
                    "--skills-target",
                    str(skills_dir),
                    "--global-lock",
                    str(global_lock),
                    "--skills-lockfile",
                    str(lockfile),
                    "--json",
                ]
            )
            self.assertEqual(rc_comb, 0)
            comb = json.loads(out_comb)
            self.assertTrue(comb["ok"])
            self.assertIn("local", comb)
            self.assertIn("skills", comb)
            self.assertEqual(lockfile.read_text(encoding="utf-8"), before)

    def test_check_aggregated_json_symlink_and_copy(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bundle = make_full_fixture_bundle(root)
            sym_target = root / "sym"
            skills_dir = root / "skills"
            skills_dir.mkdir()
            self._run_cli(["--bundle-dir", str(bundle), "install", "--target", str(sym_target), "--json"])
            rc, out = self._run_cli(
                [
                    "--bundle-dir",
                    str(bundle),
                    "check",
                    "--target",
                    str(sym_target),
                    "--skills-target",
                    str(skills_dir),
                    "--deps",
                    "--deps-profile",
                    "core",
                    "--json",
                ]
            )
            self.assertEqual(rc, 0)
            payload = json.loads(out)
            self.assertTrue(payload["ok"])
            for key in ("bundle", "guard", "skills", "deps"):
                self.assertIn(key, payload)

            copy_target = root / "copy"
            self._run_cli(["--bundle-dir", str(bundle), "install", "--mode", "copy", "--target", str(copy_target), "--json"])
            rc_c, out_c = self._run_cli(
                ["--bundle-dir", str(bundle), "check", "--mode", "copy", "--target", str(copy_target), "--no-skills", "--json"]
            )
            self.assertEqual(rc_c, 0)
            payload_c = json.loads(out_c)
            self.assertTrue(payload_c["ok"])
            self.assertNotIn("guard", payload_c)
            self.assertNotIn("skills", payload_c)

    def test_text_output_reports_sync_drift_and_deps_details(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bundle = make_full_fixture_bundle(root)
            target = root / "cfg"
            self._run_cli(["--bundle-dir", str(bundle), "install", "--target", str(target)])
            (target / "rules" / "drift.md").write_text("# Drift\n", encoding="utf-8")
            rc_sync, out_sync = self._run_cli(["--bundle-dir", str(bundle), "sync", "--source", str(target)])
            self.assertEqual(rc_sync, 1)
            self.assertIn("[NEW_EXPORT] rules/drift.md", out_sync)
            self.assertIn("DRIFT", out_sync)

            bad_manifest = root / "bad.json"
            bad_manifest.write_text(
                json.dumps(
                    {
                        "schemaVersion": "1.1",
                        "dependencyProfiles": {"core": "core"},
                        "dependencies": [
                            {
                                "id": "missing-cli",
                                "profile": "core",
                                "binary": "no-such-bin-999",
                                "versionArgs": None,
                                "install": {"macos": "brew install missing-cli", "ubuntu": "apt install missing-cli"},
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            rc_deps, out_deps = self._run_cli(
                [
                    "--bundle-dir",
                    str(bundle),
                    "check",
                    "--mode",
                    "symlink",
                    "--target",
                    str(target),
                    "--no-skills",
                    "--deps",
                    "--deps-manifest",
                    str(bad_manifest),
                    "--deps-profile",
                    "core",
                ]
            )
            self.assertEqual(rc_deps, 1)
            self.assertIn("core/missing-cli: MISSING", out_deps)
            self.assertIn("missing-cli", out_deps)


class HarnessShIntegrationTests(unittest.TestCase):
    def test_bash_syntax_help_and_unknown_subcommand(self) -> None:
        script = BUNDLE_DIR / "harness.sh"
        self.assertEqual(subprocess.run(["/bin/bash", "-n", str(script)], check=False).returncode, 0)
        self.assertEqual(subprocess.run([str(script)], capture_output=True, text=True, check=False).returncode, 2)
        bad = subprocess.run([str(script), "unknown"], capture_output=True, text=True, check=False)
        self.assertEqual(bad.returncode, 2)
        self.assertIn("unknown", bad.stderr)
        for cmd in ([], ["install"], ["sync"], ["check"], ["prereqs"], ["install-tools"]):
            proc = subprocess.run([str(script), *cmd, "--help"], capture_output=True, text=True, check=False)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertTrue(proc.stdout.strip())

    def test_invocation_via_external_symlink(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bundle = make_full_fixture_bundle(root)
            link = root / "harness.sh"
            link.symlink_to(bundle / "harness.sh")
            target = root / "cfg"
            skills = root / "skills"
            skills.mkdir()
            inst = subprocess.run([str(link), "install", "--target", str(target), "--json"], capture_output=True, text=True, check=False)
            self.assertEqual(inst.returncode, 0, inst.stderr)
            chk = subprocess.run(
                [str(link), "check", "--target", str(target), "--skills-target", str(skills), "--json"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(chk.returncode, 0, chk.stderr)
            self.assertTrue(json.loads(chk.stdout)["ok"])
            it_res = subprocess.run(
                [str(link), "install-tools", "--profile", "core", "--json"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(it_res.returncode, 0, it_res.stderr)
            self.assertEqual(json.loads(it_res.stdout)["mode"], "dry-run")

    def test_bootstrap_without_python3(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bin_dir = Path(tmp) / "bin"
            bin_dir.mkdir()
            for tool in ("bash", "readlink", "diff", "ln", "cp", "mv", "mkdir", "date", "git", "uname"):
                real = shutil.which(tool)
                if real:
                    (bin_dir / tool).symlink_to(real)
            env = dict(os.environ)
            env["PATH"] = str(bin_dir)
            for argv in (["prereqs"], ["prereqs", "--json"], ["install", "--check-deps", "--json"]):
                proc = subprocess.run(
                    [str(bin_dir / "bash"), str(BUNDLE_DIR / "harness.sh"), *argv],
                    env=env,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(proc.returncode, 1)
                if "--json" in argv:
                    payload = json.loads(proc.stdout)
                    self.assertFalse(payload["ok"])
                    self.assertEqual(payload["stage"], "bootstrap")
                else:
                    self.assertIn("python3", proc.stderr)


if __name__ == "__main__":
    unittest.main()

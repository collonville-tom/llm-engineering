#!/usr/bin/env python3
"""Unit and integration tests for harness-bundle inverse sync (sync_from_local)."""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

REAL_BUNDLE_DIR = Path(__file__).resolve().parent.parent
REAL_SCRIPTS_DIR = REAL_BUNDLE_DIR / "scripts"
sys.path.insert(0, str(REAL_SCRIPTS_DIR))

import sync_from_local as sfl  # noqa: E402


def create_fixture_workspace(tmp: str) -> tuple[Path, Path]:
    """Create an isolated repo/harness-bundle and local config directory."""
    root = Path(tmp)
    bundle = root / "repo" / "harness-bundle"
    local_cfg = root / "local-config"
    for rel in ("rules", "skills", "scripts", "templates"):
        (bundle / rel).mkdir(parents=True)
    for rel in ("rules", "skills", "scripts"):
        (local_cfg / rel).mkdir(parents=True)

    # Copy the real secret scanner and install.sh into the fixture bundle.
    scanner_dst = bundle / "skills" / "commit-secret-check" / "scripts" / "check_staged_secrets.py"
    scanner_dst.parent.mkdir(parents=True)
    shutil.copy2(
        REAL_BUNDLE_DIR / "skills" / "commit-secret-check" / "scripts" / "check_staged_secrets.py",
        scanner_dst,
    )
    shutil.copy2(REAL_BUNDLE_DIR / "install.sh", bundle / "install.sh")
    shutil.copy2(REAL_SCRIPTS_DIR / "sync_from_local.sh", bundle / "scripts" / "sync_from_local.sh")
    shutil.copy2(REAL_SCRIPTS_DIR / "sync_from_local.py", bundle / "scripts" / "sync_from_local.py")

    (bundle / "rules" / "base.md").write_text("# Base rule\n", encoding="utf-8")
    (bundle / "templates" / "hooks.template.json").write_text("{}\n", encoding="utf-8")
    (bundle / "templates" / "mcp_config.template.json").write_text('{"mcpServers": {}}\n', encoding="utf-8")
    manifest = {
        "schemaVersion": "1.1",
        "rules": [{"name": "base.md", "source": "rules/base.md"}],
        "skills": [
            {"name": "commit-secret-check", "source": "skills/commit-secret-check"}
        ],
        "scripts": [
            {"name": "sync_from_local.sh", "source": "scripts/sync_from_local.sh"},
            {"name": "sync_from_local.py", "source": "scripts/sync_from_local.py"},
        ],
        "templates": [
            "templates/hooks.template.json",
            "templates/mcp_config.template.json",
        ],
    }
    (bundle / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    # Wire valid symlinks in local_cfg.
    (local_cfg / "rules" / "base.md").symlink_to((bundle / "rules" / "base.md").resolve())
    (local_cfg / "skills" / "commit-secret-check").symlink_to(
        (bundle / "skills" / "commit-secret-check").resolve()
    )
    (local_cfg / "scripts" / "sync_from_local.sh").symlink_to(
        (bundle / "scripts" / "sync_from_local.sh").resolve()
    )
    (local_cfg / "scripts" / "sync_from_local.py").symlink_to(
        (bundle / "scripts" / "sync_from_local.py").resolve()
    )
    return bundle, local_cfg


class SyncFromLocalTests(unittest.TestCase):
    def test_clean_state_with_openspec_base_skills(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bundle, local_cfg = create_fixture_workspace(tmp)
            for name in sfl.OPENSPEC_BASE_SKILLS:
                (local_cfg / "skills" / name).mkdir(parents=True)
            rc = sfl.main(["--diff", "--source", str(local_cfg), "--bundle-dir", str(bundle)])
            self.assertEqual(rc, 0)

    def test_new_exports_and_dynamic_install_check(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bundle, local_cfg = create_fixture_workspace(tmp)
            (local_cfg / "rules" / "custom.md").write_text("# Custom\n", encoding="utf-8")

            skill_dir = local_cfg / "skills" / "my-skill"
            (skill_dir / "__pycache__").mkdir(parents=True)
            (skill_dir / "__pycache__" / "junk.pyc").write_bytes(b"pyc")
            (skill_dir / ".DS_Store").write_bytes(b"ds")
            (skill_dir / "SKILL.md").write_text("# My skill\n", encoding="utf-8")

            script_path = local_cfg / "scripts" / "helper.sh"
            script_path.write_text("#!/usr/bin/env bash\necho ok\n", encoding="utf-8")
            script_path.chmod(script_path.stat().st_mode | stat.S_IXUSR)

            diff_rc = sfl.main(["--diff", "--source", str(local_cfg), "--bundle-dir", str(bundle)])
            self.assertEqual(diff_rc, 1)

            apply_rc = sfl.main(["--apply", "--source", str(local_cfg), "--bundle-dir", str(bundle)])
            self.assertEqual(apply_rc, 0)

            self.assertTrue((local_cfg / "rules" / "custom.md").is_symlink())
            self.assertTrue((local_cfg / "skills" / "my-skill").is_symlink())
            self.assertTrue((local_cfg / "scripts" / "helper.sh").is_symlink())
            exported_skill = bundle / "skills" / "my-skill"
            self.assertFalse((exported_skill / "__pycache__").exists())
            self.assertFalse((exported_skill / ".DS_Store").exists())
            self.assertTrue(os.access(bundle / "scripts" / "helper.sh", os.X_OK))

            recheck_rc = sfl.main(["--diff", "--source", str(local_cfg), "--bundle-dir", str(bundle)])
            self.assertEqual(recheck_rc, 0)

            inst = subprocess.run(
                [str(bundle / "install.sh"), "--check", "--target", str(local_cfg)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(inst.returncode, 0, inst.stderr)
            self.assertIn("OK: rules/custom.md", inst.stdout)
            self.assertIn("OK: skills/my-skill", inst.stdout)
            self.assertIn("OK: scripts/helper.sh", inst.stdout)

    def test_adopt_override_updates_bundle_and_backups(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bundle, local_cfg = create_fixture_workspace(tmp)
            rule_local = local_cfg / "rules" / "base.md"
            rule_local.unlink()
            rule_local.write_text("# Updated locally\n", encoding="utf-8")

            rc_diff = sfl.main(["--diff", "--source", str(local_cfg), "--bundle-dir", str(bundle)])
            self.assertEqual(rc_diff, 1)

            rc_apply = sfl.main(["--apply", "--source", str(local_cfg), "--bundle-dir", str(bundle)])
            self.assertEqual(rc_apply, 0)
            self.assertTrue(rule_local.is_symlink())
            self.assertEqual((bundle / "rules" / "base.md").read_text(encoding="utf-8"), "# Updated locally\n")
            backups = list(local_cfg.glob(".backup-sync-*"))
            self.assertEqual(len(backups), 1)
            self.assertTrue((backups[0] / "rules" / "base.md").is_file())

    def test_blocks_secrets_personal_paths_and_forbidden_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bundle, local_cfg = create_fixture_workspace(tmp)
            fake_gh = "ghp_" + "Z" * 38
            personal_path = "/Us" + "ers/alice/private/file"
            (local_cfg / "rules" / "secret.md").write_text(f"token: {fake_gh}\n", encoding="utf-8")
            (local_cfg / "rules" / "path.md").write_text(f"ref: {personal_path}\n", encoding="utf-8")
            (local_cfg / "rules" / "hosts.yml").write_text("github.com: {}\n", encoding="utf-8")

            proc = subprocess.run(
                [
                    sys.executable,
                    str(bundle / "scripts" / "sync_from_local.py"),
                    "--apply",
                    "--json",
                    "--source",
                    str(local_cfg),
                    "--bundle-dir",
                    str(bundle),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 1)
            payload = json.loads(proc.stdout)
            self.assertFalse(payload["ok"])
            self.assertEqual(payload["blockedCount"], 3)
            self.assertNotIn(fake_gh, proc.stdout)
            self.assertFalse((bundle / "rules" / "secret.md").exists())
            self.assertFalse((bundle / "rules" / "path.md").exists())
            self.assertFalse((bundle / "rules" / "hosts.yml").exists())
            self.assertFalse((local_cfg / "rules" / "secret.md").is_symlink())

    def test_external_and_missing_symlinks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bundle, local_cfg = create_fixture_workspace(tmp)
            outside = Path(tmp) / "outside.md"
            outside.write_text("# Outside\n", encoding="utf-8")
            (local_cfg / "rules" / "ext.md").symlink_to(outside)
            (local_cfg / "rules" / "base.md").unlink()

            rc_apply = sfl.main(["--apply", "--source", str(local_cfg), "--bundle-dir", str(bundle)])
            self.assertEqual(rc_apply, 1)
            self.assertTrue((local_cfg / "rules" / "base.md").is_symlink())
            self.assertFalse((bundle / "rules" / "ext.md").exists())

    def test_templates_sanitized_exclusions_and_no_templates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bundle, local_cfg = create_fixture_workspace(tmp)
            home_str = str(Path.home())
            fake_auth = "Basic fake-test-auth"
            dummy_api_key = "dummy-test-api-key"

            (local_cfg / ".harness-bundle-local.json").write_text(
                json.dumps(
                    {
                        "localHooks": ["ignored-hook"],
                        "localMcpServers": ["ignored-mcp"],
                        "localRules": ["ignored.md"],
                    }
                ),
                encoding="utf-8",
            )
            (local_cfg / "rules" / "ignored.md").write_text("# Local only\n", encoding="utf-8")
            (local_cfg / "hooks.json").write_text(
                json.dumps(
                    {
                        "ignored-hook": {"cmd": "x"},
                        "my-hook": {"command": f"{home_str}/.local/bin/tool"},
                    }
                ),
                encoding="utf-8",
            )
            (local_cfg / "mcp_config.json").write_text(
                json.dumps(
                    {
                        "mcpServers": {
                            "ignored-mcp": {"url": "http://localhost:1234"},
                            "my-srv": {
                                "url": "https://internal.example.invalid/mcp",
                                "headers": {"Authorization": fake_auth},
                                "env": {"API_KEY": dummy_api_key},
                            },
                        }
                    }
                ),
                encoding="utf-8",
            )

            # --no-templates skips both hooks.json and mcp_config.json.
            no_tpl_rc = sfl.main(
                ["--diff", "--no-templates", "--source", str(local_cfg), "--bundle-dir", str(bundle)]
            )
            self.assertEqual(no_tpl_rc, 0)

            apply_rc = sfl.main(["--apply", "--source", str(local_cfg), "--bundle-dir", str(bundle)])
            self.assertEqual(apply_rc, 0)

            hooks_tpl = json.loads((bundle / "templates" / "hooks.template.json").read_text(encoding="utf-8"))
            self.assertNotIn("ignored-hook", hooks_tpl)
            self.assertEqual(hooks_tpl["my-hook"]["command"], "${HOME}/.local/bin/tool")

            mcp_tpl_text = (bundle / "templates" / "mcp_config.template.json").read_text(encoding="utf-8")
            mcp_tpl = json.loads(mcp_tpl_text)
            self.assertNotIn("ignored-mcp", mcp_tpl["mcpServers"])
            self.assertEqual(mcp_tpl["mcpServers"]["my-srv"]["url"], "${MY_SRV_URL}")
            self.assertEqual(
                mcp_tpl["mcpServers"]["my-srv"]["headers"]["Authorization"],
                "Basic ${MY_SRV_AUTHORIZATION}",
            )
            self.assertEqual(mcp_tpl["mcpServers"]["my-srv"]["env"]["API_KEY"], "${MY_SRV_API_KEY}")
            self.assertNotIn(fake_auth, mcp_tpl_text)
            self.assertNotIn(dummy_api_key, mcp_tpl_text)

    def test_include_filter_and_wrapper_symlink(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bundle, local_cfg = create_fixture_workspace(tmp)
            (local_cfg / "rules" / "keep.md").write_text("# Keep\n", encoding="utf-8")
            (local_cfg / "rules" / "skip.md").write_text("# Skip\n", encoding="utf-8")

            wrapper_link = Path(tmp) / "sync_from_local.sh"
            wrapper_link.symlink_to(bundle / "scripts" / "sync_from_local.sh")
            proc = subprocess.run(
                [
                    str(wrapper_link),
                    "--apply",
                    "--include",
                    "keep.md",
                    "--source",
                    str(local_cfg),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertTrue((local_cfg / "rules" / "keep.md").is_symlink())
            self.assertFalse((local_cfg / "rules" / "skip.md").is_symlink())


if __name__ == "__main__":
    unittest.main()

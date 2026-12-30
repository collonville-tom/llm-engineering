#!/usr/bin/env python3
"""Unit tests for check_harness_bundle_sync immutability guard and config overlay."""

from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

BUNDLE_DIR = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = BUNDLE_DIR / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import check_harness_bundle_sync as chbs  # noqa: E402


class PreToolUseImmutabilityTests(unittest.TestCase):
    def _call_pre_tool_use(self, target_path: Path) -> dict[str, object]:
        payload = {
            "hookEventName": "PreToolUse",
            "toolCall": {"name": "edit_file", "args": {"Path": str(target_path)}},
        }
        return chbs.handle_pre_tool_use(payload)

    def test_denies_editing_openspec_base_skills(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "gemini-config"
            agents = Path(tmp) / "agents-skills"
            with mock.patch.object(chbs, "CONFIG_DIR", cfg), mock.patch.object(chbs, "AGENTS_SKILLS_DIR", agents):
                for skill in ("openspec", "openspec-archive-change"):
                    with self.subTest(skill=skill):
                        res = self._call_pre_tool_use(cfg / "skills" / skill / "SKILL.md")
                        self.assertEqual(res.get("decision"), "deny")
                        self.assertIn("lecture seule", str(res.get("reason")))

    def test_denies_editing_third_party_skills(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "gemini-config"
            agents = Path(tmp) / "agents-skills"
            with mock.patch.object(chbs, "CONFIG_DIR", cfg), mock.patch.object(chbs, "AGENTS_SKILLS_DIR", agents):
                res = self._call_pre_tool_use(agents / "tdd" / "SKILL.md")
                self.assertEqual(res.get("decision"), "deny")
                self.assertIn("~/.agents/skills/", str(res.get("reason")))

    def test_denies_unlinked_file_and_allows_managed_symlink(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "repo"
            bundle_rule = repo / "harness-bundle" / "rules" / "demo.md"
            bundle_rule.parent.mkdir(parents=True)
            bundle_rule.write_text("# Demo\n", encoding="utf-8")

            cfg = root / "gemini-config"
            (cfg / "rules").mkdir(parents=True)
            managed_link = cfg / "rules" / "demo.md"
            managed_link.symlink_to(bundle_rule)
            agents = root / "agents-skills"

            with mock.patch.object(chbs, "CONFIG_DIR", cfg), mock.patch.object(
                chbs, "AGENTS_SKILLS_DIR", agents
            ), mock.patch.object(chbs, "REPO_DIR", repo):
                denied = self._call_pre_tool_use(cfg / "rules" / "new.md")
                self.assertEqual(denied.get("decision"), "deny")
                self.assertIn("harness.sh", str(denied.get("reason")))
                self.assertNotIn("install.sh", str(denied.get("reason")))
                self.assertNotIn("sync_from_local.sh", str(denied.get("reason")))
                allowed_link = self._call_pre_tool_use(managed_link)
                self.assertEqual(allowed_link, {})
                allowed_repo = self._call_pre_tool_use(repo / "README.md")
                self.assertEqual(allowed_repo, {})

    def test_stop_hook_detects_obsolete_script_and_guides_to_harness_sh(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg = root / "gemini-config"
            (cfg / "scripts").mkdir(parents=True)
            (cfg / "scripts" / "sync_from_local.sh").symlink_to(root / "old.sh")
            with mock.patch.object(chbs, "CONFIG_DIR", cfg), mock.patch.object(
                chbs, "LOCAL_EXCLUSIONS_PATH", cfg / ".harness-bundle-local.json"
            ):
                res = chbs.handle_stop({"terminationReason": "NO_TOOL_CALL"})
            self.assertEqual(res.get("decision"), "continue")
            self.assertIn("sync_from_local.sh", str(res.get("reason")))
            self.assertIn("harness.sh sync --diff", str(res.get("reason")))
            self.assertIn("harness.sh check", str(res.get("reason")))


class OpenSpecOverlayContractTests(unittest.TestCase):
    def test_config_yaml_redirects_archive_to_delivery_skill(self) -> None:
        config_text = (BUNDLE_DIR / "openspec" / "config.yaml").read_text(encoding="utf-8")
        self.assertIn("operations:", config_text)
        self.assertIn("archive:", config_text)
        self.assertIn("openspec-archive-delivery", config_text)


if __name__ == "__main__":
    unittest.main()

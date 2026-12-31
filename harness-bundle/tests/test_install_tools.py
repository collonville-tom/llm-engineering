#!/usr/bin/env python3
"""Offline tests for commit-secret-check with rtk and install_tools engine."""

from __future__ import annotations

import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

BUNDLE_DIR = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = BUNDLE_DIR / "scripts"
SECRET_SCRIPT = BUNDLE_DIR / "skills" / "commit-secret-check" / "scripts" / "check_staged_secrets.py"
sys.path.insert(0, str(SECRET_SCRIPT.parent))
sys.path.insert(0, str(SCRIPTS_DIR))

import check_prerequisites as cp  # noqa: E402
import check_staged_secrets as css  # noqa: E402
import install_tools as it  # noqa: E402


class CommitSecretCheckRtkTests(unittest.TestCase):
    def _init_repo_with_file(self, root: Path, filename: str, content: str) -> Path:
        repo = root / "repo"
        repo.mkdir(parents=True)
        subprocess.run(["git", "init", "-q"], cwd=str(repo), check=True)
        subprocess.run(["git", "config", "user.email", "test@example.invalid"], cwd=str(repo), check=True)
        subprocess.run(["git", "config", "user.name", "Test User"], cwd=str(repo), check=True)
        (repo / filename).write_text(content, encoding="utf-8")
        subprocess.run(["git", "add", filename], cwd=str(repo), check=True)
        return repo

    def _run_hook(self, command: str, cwd: Path) -> dict[str, object]:
        payload = {
            "cwd": str(cwd),
            "toolCall": {"name": "run_command", "args": {"CommandLine": command}},
        }
        buf = io.StringIO()
        with mock.patch("sys.stdin", io.StringIO(json.dumps(payload))), redirect_stdout(buf):
            rc = css.handle_hook()
        self.assertEqual(rc, 0)
        return json.loads(buf.getvalue())

    def test_rtk_git_commit_blocks_staged_secret_and_allows_clean(self) -> None:
        self.assertIsNotNone(css.GIT_COMMIT_RE.search("rtk git commit -m test"))
        self.assertIsNotNone(css.GIT_COMMIT_RE.search("git commit -m test"))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dirty = self._init_repo_with_file(root / "dirty_case", ".env", "API_KEY=fake-test-value-123456\n")
            res_git = self._run_hook("git commit -m test", dirty)
            res_rtk = self._run_hook("rtk git commit -m test", dirty)
            self.assertEqual(res_git.get("decision"), "deny")
            self.assertEqual(res_rtk.get("decision"), "deny")
            self.assertEqual(res_rtk.get("reason"), res_git.get("reason"))

            clean = self._init_repo_with_file(root / "clean_case", "README.md", "# Clean\n")
            self.assertEqual(self._run_hook("rtk git commit -m clean", clean), {})


class InstallToolsUnitTests(unittest.TestCase):
    def test_classify_install_cmd(self) -> None:
        self.assertEqual(it.classify_install_cmd("npm install -g mcporter@0.20.1"), ("runnable", "npm install -g mcporter@0.20.1"))
        self.assertEqual(it.classify_install_cmd("")[0], "skip")
        self.assertEqual(it.classify_install_cmd("# Installed alongside Node.js")[0], "skip")
        self.assertEqual(it.classify_install_cmd("Preinstalled on macOS")[0], "skip")
        self.assertEqual(it.classify_install_cmd("COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /usr/local/bin/")[0], "skip")

    def test_topological_order_and_cycle_detection(self) -> None:
        specs = [
            {"id": "openspec", "profile": "bundle", "dependsOn": ["npm"]},
            {"id": "mcporter", "profile": "optim", "dependsOn": ["node", "npm"]},
            {"id": "npm", "profile": "toolchain", "dependsOn": ["node"]},
            {"id": "node", "profile": "toolchain", "dependsOn": ["curl"]},
            {"id": "curl", "profile": "core"},
        ]
        ordered = [s["id"] for s in it.topological_order(specs)]
        self.assertEqual(ordered, ["curl", "node", "npm", "openspec", "mcporter"])

        cycle = [
            {"id": "a", "profile": "core", "dependsOn": ["b"]},
            {"id": "b", "profile": "core", "dependsOn": ["a"]},
        ]
        with self.assertRaises(ValueError):
            it.topological_order(cycle)

    def test_plan_actions_and_render_shell_script(self) -> None:
        specs = [
            {"id": "bash", "profile": "core", "install": {"macos": "Preinstalled on macOS", "ubuntu": "apt-get install -y bash"}},
            {"id": "rtk", "profile": "optim", "install": {"macos": "brew install rtk", "ubuntu": "echo install-rtk"}},
            {"id": "npm", "profile": "toolchain", "install": {"macos": "brew install node", "ubuntu": "# Installed alongside Node"}},
        ]
        items = {
            "bash": cp.CheckItem(id="bash", profile="core", status="OK"),
            "rtk": cp.CheckItem(id="rtk", profile="optim", status="MISSING"),
            "npm": cp.CheckItem(id="npm", profile="toolchain", status="MISSING"),
        }
        dry_actions, dry_skipped = it.plan_actions(specs, items, "macos", force=False, emit_script=False)
        self.assertEqual([a["id"] for a in dry_actions], ["rtk", "npm"])
        self.assertEqual([s["id"] for s in dry_skipped], ["bash"])

        force_actions, force_skipped = it.plan_actions(specs, items, "macos", force=True, emit_script=False)
        self.assertEqual([a["id"] for a in force_actions], ["rtk", "npm"])
        self.assertEqual([s["id"] for s in force_skipped], ["bash"])

        em_actions, em_skipped = it.plan_actions(specs, {}, "ubuntu", force=False, emit_script=True)
        script_ub = it.render_shell_script("ubuntu", ["core", "toolchain", "optim"], em_actions, em_skipped)
        self.assertTrue(script_ub.startswith("#!/usr/bin/env bash\nset -euo pipefail\n"))
        self.assertIn("apt-get update", script_ub)
        self.assertIn("# SKIP (npm): # Installed alongside Node", script_ub)

        script_mac = it.render_shell_script("macos", ["optim"], dry_actions, dry_skipped)
        self.assertNotIn("apt-get update", script_mac)


class InstallToolsCliTests(unittest.TestCase):
    def _run_cli(self, argv: list[str]) -> tuple[int, str]:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = it.main(argv)
        return rc, buf.getvalue()

    def _write_test_manifest(self, root: Path, cycle: bool = False) -> Path:
        deps = [
            {"id": "tool-b", "profile": "bundle", "binary": "tool-b", "dependsOn": ["tool-a"], "install": {"macos": "echo b", "ubuntu": "echo b"}},
            {"id": "tool-a", "profile": "toolchain", "binary": "tool-a", "dependsOn": ["tool-b"] if cycle else [], "install": {"macos": "echo a", "ubuntu": "echo a"}},
        ]
        manifest = root / "manifest.json"
        manifest.write_text(json.dumps({"schemaVersion": "1.1", "dependencyProfiles": {"toolchain": "t", "bundle": "b"}, "dependencies": deps}), encoding="utf-8")
        return manifest

    def test_emit_script_real_manifest_bash_syntax_and_order(self) -> None:
        for profile in ("optim", "harnesses", "harnesses-extra", "all"):
            with self.subTest(profile=profile):
                rc, script = self._run_cli(["--profile", profile, "--os", "ubuntu", "--emit-script"])
                self.assertEqual(rc, 0)
                self.assertTrue(script.startswith("#!/usr/bin/env bash\nset -euo pipefail\n"))
                self.assertNotIn("/Us" + "ers/", script)
                self.assertNotIn("/ho" + "me/", script)
                chk = subprocess.run(["/bin/bash", "-n"], input=script, text=True, capture_output=True, check=False)
                self.assertEqual(chk.returncode, 0, chk.stderr)
                if profile == "harnesses":
                    self.assertNotIn("# [harnesses-extra] goose", script)
                    self.assertLess(script.index("# [harnesses] codex\n"), script.index("# [harnesses] codex-acp"))
                    for hid in ("copilot", "opencode", "claude", "codex", "codex-acp", "mistral-vibe", "aider"):
                        self.assertIn(f"# [harnesses] {hid}", script)
                if profile == "harnesses-extra":
                    self.assertIn("# [harnesses-extra] goose", script)
                if profile == "all":
                    self.assertIn("apt-get update", script)
                    self.assertLess(script.index("# [core] curl"), script.index("# [toolchain] node"))
                    self.assertLess(script.index("# [toolchain] node"), script.index("# [bundle] openspec"))
                    self.assertLess(script.index("# [toolchain] node"), script.index("# [optim] mcporter"))
                    self.assertLess(script.index("# [toolchain] uv\n"), script.index("# [toolchain] uv-python-3.12"))
                    self.assertLess(script.index("# [toolchain] uv-python-3.12"), script.index("# [harnesses] mistral-vibe"))
                    self.assertLess(script.index("# [toolchain] uv-python-3.12"), script.index("# [harnesses] aider"))
                    self.assertLess(script.index("# [harnesses] codex\n"), script.index("# [harnesses] codex-acp"))
                    self.assertLess(script.index("# [harnesses] aider"), script.index("# [harnesses-extra] goose"))

    def test_dry_run_apply_force_and_failure_with_mocks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            manifest = self._write_test_manifest(Path(tmp))
            probe_map = {
                "tool-a": cp.CheckItem(id="tool-a", profile="toolchain", status="OK"),
                "tool-b": cp.CheckItem(id="tool-b", profile="bundle", status="MISSING"),
            }
            with mock.patch("install_tools.cp.probe_dependency", side_effect=lambda s, _: probe_map[s["id"]]), mock.patch(
                "install_tools.run_install_command"
            ) as run_mock:
                rc, out = self._run_cli(["--manifest", str(manifest), "--profile", "toolchain,bundle", "--json"])
                self.assertEqual(rc, 0)
                run_mock.assert_not_called()
                payload = json.loads(out)
                self.assertEqual(payload["mode"], "dry-run")
                self.assertEqual([a["id"] for a in payload["actions"]], ["tool-b"])

            with mock.patch("install_tools.cp.probe_dependency", side_effect=lambda s, _: probe_map[s["id"]]), mock.patch(
                "install_tools.run_install_command", return_value=(0, "ok", "")
            ) as run_mock, mock.patch(
                "install_tools._verify_profiles", return_value=(True, {"ok": True, "summary": {"dependenciesOk": 2, "dependenciesTotal": 2}})
            ):
                rc, out = self._run_cli(["--manifest", str(manifest), "--profile", "toolchain,bundle", "--apply", "--json"])
                self.assertEqual(rc, 0)
                self.assertEqual(run_mock.call_count, 1)
                self.assertTrue(json.loads(out)["ok"])

            with mock.patch("install_tools.cp.probe_dependency", side_effect=lambda s, _: probe_map[s["id"]]), mock.patch(
                "install_tools.run_install_command", return_value=(1, "", "boom")
            ) as run_mock, mock.patch(
                "install_tools._verify_profiles", return_value=(False, {"ok": False, "summary": {"dependenciesOk": 1, "dependenciesTotal": 2}})
            ):
                rc, out = self._run_cli(["--manifest", str(manifest), "--profile", "toolchain,bundle", "--apply", "--force", "--json"])
                self.assertEqual(rc, 1)
                self.assertEqual(run_mock.call_count, 2)
                payload = json.loads(out)
                self.assertFalse(payload["ok"])
                self.assertEqual(payload["actions"][0]["result"], "FAILED")

    def test_invalid_profile_and_cycle_return_exit_code_2(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ok_manifest = self._write_test_manifest(Path(tmp), cycle=False)
            cycle_manifest = Path(tmp) / "cycle.json"
            cycle_manifest.write_text(json.dumps({
                "schemaVersion": "1.1",
                "dependencyProfiles": {"toolchain": "t", "bundle": "b"},
                "dependencies": [
                    {"id": "a", "profile": "toolchain", "binary": "a", "dependsOn": ["b"]},
                    {"id": "b", "profile": "bundle", "binary": "b", "dependsOn": ["a"]},
                ],
            }), encoding="utf-8")
            rc_prof, out_prof = self._run_cli(["--manifest", str(ok_manifest), "--profile", "nope", "--json"])
            self.assertEqual(rc_prof, 2)
            self.assertFalse(json.loads(out_prof)["ok"])
            rc_cyc, out_cyc = self._run_cli(["--manifest", str(cycle_manifest), "--profile", "all", "--json"])
            self.assertEqual(rc_cyc, 2)
            self.assertIn("cycle", json.loads(out_cyc)["error"].lower())


if __name__ == "__main__":
    unittest.main()

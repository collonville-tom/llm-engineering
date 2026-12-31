#!/usr/bin/env python3
"""Unit and integration tests for harness-bundle prerequisite checker."""

from __future__ import annotations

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

import check_prerequisites as cp  # noqa: E402


class VersionAndProfileTests(unittest.TestCase):
    def test_parse_version_real_formats(self) -> None:
        samples = [
            ("v26.15.1", None, "26.15.1", (26, 15, 1)),
            ("jq-1.7.1-apple", None, "1.7.1", (1, 7, 1)),
            ("GitHub Copilot CLI 1.0.129.", None, "1.0.129", (1, 0, 129)),
            ("ripgrep 16.0.0", None, "16.0.0", (16, 0, 0)),
            ("git version 2.54.0 (Apple Git-157)", None, "2.54.0", (2, 54, 0)),
            ("cpython-3.11.18-macos-aarch64-none", r"cpython-(3\.11\.\d+)", "3.11.18", (3, 11, 18)),
            ("cpython-3.12.16-macos-aarch64-none", r"cpython-(3\.12\.\d+)", "3.12.16", (3, 12, 16)),
            ("opencode v2.6.6", None, "2.6.6", (2, 6, 6)),
            ("2.1.358 (Claude Code)", None, "2.1.358", (2, 1, 358)),
            ("codex-cli 0.180.0", None, "0.180.0", (0, 180, 0)),
            ("@agentclientprotocol/codex-acp 2.18.0", None, "2.18.0", (2, 18, 0)),
            ("vibe 3.2.10", None, "3.2.10", (3, 2, 10)),
            ("aider 0.86.2", None, "0.86.2", (0, 86, 2)),
            ("1.64.0", None, "1.64.0", (1, 64, 0)),
            ("GNU bash, version 3.2.57(1)-release", None, "3.2.57", (3, 2, 57)),
        ]
        for text, pattern, expected_raw, expected_tuple in samples:
            with self.subTest(text=text):
                raw, parsed = cp.parse_version(text, pattern)
                self.assertEqual(raw, expected_raw)
                self.assertEqual(parsed, expected_tuple)

    def test_compare_versions(self) -> None:
        self.assertEqual(cp.compare_versions("2.4.1", "2.4.1"), 0)
        self.assertEqual(cp.compare_versions("2.5", "2.4.9"), 1)
        self.assertEqual(cp.compare_versions("2.3.9", "2.4.0"), -1)
        self.assertEqual(cp.compare_versions("unknown", "1.0.0"), -1)

    def test_resolve_profiles(self) -> None:
        available = ["core", "bundle", "toolchain", "harnesses"]
        self.assertEqual(cp.resolve_profiles("core", available), ["core"])
        self.assertEqual(cp.resolve_profiles("core,bundle,core", available), ["core", "bundle"])
        self.assertEqual(cp.resolve_profiles("all", available), available)
        with self.assertRaises(ValueError):
            cp.resolve_profiles("core,unknown", available)

    def test_format_dep_rows_aligns_harnesses_extra(self) -> None:
        deps = [
            cp.CheckItem(id="bash", profile="core", status="OK", version="3.2.57", path="/bin/bash"),
            cp.CheckItem(id="goose", profile="harnesses-extra", status="OK", version="1.64.0", path="/usr/local/bin/goose"),
        ]
        lines = cp.format_dep_rows(deps)
        self.assertEqual(lines[2].index("bash"), lines[3].index("goose"))
        self.assertEqual(lines[0].index("TOOL"), lines[2].index("bash"))


class ManifestContractTests(unittest.TestCase):
    def test_real_manifest_schema_and_safety(self) -> None:
        manifest = cp.load_manifest(BUNDLE_DIR / "manifest.json")
        self.assertEqual(manifest["schemaVersion"], "1.1")
        self.assertEqual([item["name"] for item in manifest["scripts"]], ["check_harness_bundle_sync.py", "harness.sh"])
        self.assertTrue(manifest["scripts"][1].get("symlinkOnly"))
        for script_entry in manifest["scripts"]:
            self.assertTrue((BUNDLE_DIR / script_entry["source"]).is_file(), script_entry["source"])
        by_id = {dep["id"]: dep for dep in manifest["dependencies"]}
        self.assertEqual(by_id["ast-grep"]["binary"], "ast-grep")
        self.assertNotIn("sg", by_id["ast-grep"].get("alternativeBinaries", []))
        self.assertIn("sha256sum", by_id["checksum"]["alternativeBinaries"])
        self.assertEqual(by_id["gh"]["versionEnv"]["GH_CONFIG_DIR"], "${TMPDIR}")
        self.assertTrue(by_id["notebooklm-mcp-cli"]["toleratePermissionError"])
        self.assertEqual(by_id["curl"]["profile"], "core")
        self.assertEqual(by_id["node"]["minVersion"], "24.0.0")
        self.assertIn("optim", manifest["dependencyProfiles"])
        self.assertEqual(by_id["rtk"]["pinnedVersion"], "1.0.1")
        self.assertEqual(by_id["mcporter"]["pinnedVersion"], "0.20.1")
        self.assertEqual(by_id["neuledge-context"]["pinnedVersion"], "2.0.6")
        self.assertEqual(by_id["neuledge-context"]["binary"], "context")
        self.assertIn("dockerfileHint", by_id["uv"])
        for dep_id in ("node", "uv", "gh", "rtk", "opencode", "goose"):
            ubuntu_cmd = by_id[dep_id]["install"]["ubuntu"]
            self.assertIn("sha256sum", ubuntu_cmd)
            self.assertFalse(ubuntu_cmd.lstrip().startswith(("#", "COPY --from=")))
        self.assertIn("harnesses-extra", manifest["dependencyProfiles"])
        self.assertEqual(by_id["uv-python-3.12"]["pinnedVersion"], "3.12.16")
        self.assertEqual(by_id["uv-python-3.12"]["dependsOn"], ["uv"])
        for hid in ("copilot", "opencode", "claude", "codex", "codex-acp", "mistral-vibe", "aider"):
            self.assertEqual(by_id[hid]["profile"], "harnesses")
        self.assertIn("--allow-scripts=@anthropic-ai/claude-code", by_id["claude"]["install"]["ubuntu"])
        self.assertEqual(by_id["codex-acp"]["dependsOn"], ["npm", "codex"])
        self.assertEqual(by_id["mistral-vibe"]["additionalBinaries"], ["vibe-acp", "vibe-app-server"])
        self.assertEqual(by_id["mistral-vibe"]["dependsOn"], ["uv", "uv-python-3.12"])
        self.assertEqual(by_id["aider"]["dependsOn"], ["uv", "uv-python-3.12"])
        self.assertEqual(by_id["goose"]["profile"], "harnesses-extra")
        self.assertTrue(by_id["goose"].get("optional"))
        for dep in manifest["dependencies"]:
            for parent in dep.get("dependsOn") or []:
                self.assertIn(parent, by_id, f"{dep['id']} dependsOn missing {parent}")
        os_cfg = manifest["openspecBaseSkills"]
        self.assertEqual(os_cfg["defaultTools"], ["antigravity-cli", "agents"])
        self.assertEqual(len(os_cfg["skills"]), 7)
        self.assertIn("token-optimization-tools.md", [r["name"] for r in manifest["rules"]])
        self.assertTrue((BUNDLE_DIR / "rules" / "token-optimization-tools.md").is_file())


class ProbeBehaviorTests(unittest.TestCase):
    def test_additional_binaries_missing(self) -> None:
        spec = {
            "id": "npm",
            "profile": "toolchain",
            "binary": "npm",
            "additionalBinaries": ["npx"],
            "versionArgs": ["--version"],
            "minVersion": "10.0.0",
        }
        with mock.patch("check_prerequisites.shutil.which", side_effect=lambda b: "/bin/npm" if b == "npm" else None):
            item = cp.probe_binary_dep(spec, "macos")
        self.assertEqual(item.status, "MISSING")
        self.assertIn("npx", item.detail)

    def test_alternative_binary_checksum(self) -> None:
        spec = {
            "id": "checksum",
            "profile": "core",
            "binary": "shasum",
            "alternativeBinaries": ["sha256sum"],
            "versionArgs": None,
        }
        with mock.patch(
            "check_prerequisites.shutil.which",
            side_effect=lambda b: "/usr/bin/sha256sum" if b == "sha256sum" else None,
        ):
            item = cp.probe_binary_dep(spec, "ubuntu")
        self.assertEqual(item.status, "OK")
        self.assertEqual(item.path, "/usr/bin/sha256sum")
        self.assertIn("sha256sum", item.detail)

    def test_command_dep_uv_python(self) -> None:
        spec = {
            "id": "uv-python-3.11",
            "profile": "toolchain",
            "checkType": "command",
            "command": ["uv", "python", "list", "--only-installed"],
            "versionRegex": r"cpython-(3\.11\.\d+)",
            "minVersion": "3.11.0",
        }
        with mock.patch(
            "check_prerequisites.run_probe_cmd",
            return_value=(0, "cpython-3.11.18-macos-aarch64-none /x/python3.11\n", ""),
        ), mock.patch("check_prerequisites.shutil.which", return_value="/opt/homebrew/bin/uv"):
            ok_item = cp.probe_command_dep(spec, "macos")
        self.assertEqual(ok_item.status, "OK")
        self.assertEqual(ok_item.version, "3.11.18")

        with mock.patch(
            "check_prerequisites.run_probe_cmd",
            return_value=(0, "cpython-3.9.6-macos-aarch64-none /usr/bin/python3\n", ""),
        ):
            missing_item = cp.probe_command_dep(spec, "macos")
        self.assertEqual(missing_item.status, "MISSING")

    def test_nlm_permission_error_tolerated_with_warning(self) -> None:
        spec = {
            "id": "notebooklm-mcp-cli",
            "profile": "bundle",
            "binary": "nlm",
            "additionalBinaries": ["notebooklm-mcp"],
            "versionArgs": ["--version"],
            "minVersion": "0.21.4",
            "toleratePermissionError": True,
            "writablePathWarning": "~/.notebooklm-mcp-cli",
        }
        with mock.patch("check_prerequisites.shutil.which", side_effect=lambda b: f"/bin/{b}"), mock.patch(
            "check_prerequisites.run_probe_cmd",
            return_value=(1, "nlm version 0.21.4\n", "PermissionError: Cannot write to ~/.notebooklm-mcp-cli"),
        ), mock.patch("check_prerequisites.is_path_writable", return_value=False):
            item = cp.probe_binary_dep(spec, "macos")
        self.assertEqual(item.status, "OK")
        self.assertEqual(item.version, "0.21.4")
        self.assertEqual(len(item.warnings), 2)

    def test_is_path_writable_handles_stat_permission_error(self) -> None:
        with mock.patch("pathlib.Path.exists", side_effect=PermissionError("denied")):
            self.assertFalse(cp.is_path_writable("~/.notebooklm-mcp-cli"))

    def test_hardcoded_python_warning(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tpl = root / "templates" / "hooks.template.json"
            tpl.parent.mkdir(parents=True)
            tpl.write_text('{"cmd": "/usr/bin/python3 foo.py"}\n', encoding="utf-8")
            warnings = cp.check_hardcoded_python(root)
            self.assertEqual(len(warnings), 1)
            self.assertIn("templates/hooks.template.json", warnings[0])

            tpl.write_text('{"cmd": "python3 foo.py"}\n', encoding="utf-8")
            self.assertEqual(cp.check_hardcoded_python(root), [])


class RuntimeAndFormattingTests(unittest.TestCase):
    def test_runtime_checks_handle_permission_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp)
            with mock.patch("pathlib.Path.is_file", side_effect=PermissionError("denied")), mock.patch(
                "pathlib.Path.is_dir", side_effect=PermissionError("denied")
            ), mock.patch.dict(os.environ, {}, clear=True), mock.patch(
                "check_prerequisites.shutil.which", return_value=None
            ):
                items = cp.run_runtime_checks(cfg)
            by_id = {item.id: item for item in items}
            self.assertEqual(by_id["jenkins-mcp-env"].status, "MISSING")
            self.assertEqual(by_id["openspec-base-skills"].status, "MISSING")
            self.assertIn("harness.sh install --with-openspec-skills", by_id["openspec-base-skills"].remediation)

    def test_runtime_checks_hide_secrets(self) -> None:
        fake_token = "ghp_TESTSECRETVALUE_DO_NOT_LEAK"
        fake_auth = "BASIC_TESTSECRETVALUE_DO_NOT_LEAK"
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp)
            for name in cp.OPENSPEC_BASE_SKILLS:
                (cfg / "skills" / name).mkdir(parents=True)
            env = {
                "GH_TOKEN": fake_token,
                "JENKINS_MCP_URL": "https://jenkins.example.invalid/mcp",
                "JENKINS_BASIC_AUTH_BASE64": fake_auth,
            }
            with mock.patch.dict(os.environ, env, clear=False), mock.patch(
                "check_prerequisites.is_path_writable", return_value=True
            ):
                items = cp.run_runtime_checks(cfg)
            report = cp.Report("1.1", "ubuntu", "override:ubuntu", ["core"], True, [], items, [])
            rendered_json = cp.format_json(report, strict_warnings=False)
            rendered_table = cp.format_table(report)
            self.assertTrue(json.loads(rendered_json)["ok"])
            self.assertNotIn(fake_token, rendered_json)
            self.assertNotIn(fake_auth, rendered_json)
            self.assertNotIn(fake_token, rendered_table)
            self.assertNotIn(fake_auth, rendered_table)

    def test_print_install_ubuntu_and_invalid_profile(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            manifest_path = Path(tmp) / "manifest.json"
            manifest_path.write_text(
                json.dumps(
                    {
                        "schemaVersion": "1.1",
                        "dependencyProfiles": {"toolchain": "dev"},
                        "dependencies": [
                            {
                                "id": "missing-tool",
                                "profile": "toolchain",
                                "binary": "definitely-not-installed-xyz",
                                "versionArgs": None,
                                "install": {"ubuntu": "apt-get install -y missing-tool"},
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            proc = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPTS_DIR / "check_prerequisites.py"),
                    "--bundle-dir",
                    tmp,
                    "--manifest",
                    str(manifest_path),
                    "--profile",
                    "toolchain",
                    "--os",
                    "ubuntu",
                    "--print-install",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("# missing-tool (MISSING)", proc.stdout)
            self.assertIn("apt-get install -y missing-tool", proc.stdout)

            bad = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPTS_DIR / "check_prerequisites.py"),
                    "--manifest",
                    str(manifest_path),
                    "--profile",
                    "nonexistent",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(bad.returncode, 2)


class WrapperAndInstallerTests(unittest.TestCase):
    def test_wrapper_via_symlink(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            link_path = Path(tmp) / "harness.sh"
            link_path.symlink_to(BUNDLE_DIR / "harness.sh")
            proc = subprocess.run(
                [str(link_path), "prereqs", "--profile", "core", "--json"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            payload = json.loads(proc.stdout)
            self.assertTrue(payload["ok"])
            self.assertEqual(payload["profiles"], ["core"])

    def test_wrapper_bootstrap_without_python3(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bin_dir = Path(tmp) / "bin"
            bin_dir.mkdir()
            for tool in ("bash", "readlink", "diff", "ln", "cp", "mv", "mkdir", "date", "git", "uname"):
                real = shutil.which(tool)
                if real:
                    (bin_dir / tool).symlink_to(real)
            env = dict(os.environ)
            env["PATH"] = str(bin_dir)
            proc_txt = subprocess.run(
                [str(bin_dir / "bash"), str(BUNDLE_DIR / "harness.sh"), "prereqs"],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc_txt.returncode, 1)
            self.assertIn("python3", proc_txt.stderr)

            proc_json = subprocess.run(
                [str(bin_dir / "bash"), str(BUNDLE_DIR / "harness.sh"), "prereqs", "--json"],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc_json.returncode, 1)
            payload = json.loads(proc_json.stdout)
            self.assertFalse(payload["ok"])
            self.assertEqual(payload["stage"], "bootstrap")

    def test_harness_sh_install_check_deps_success_and_fail_fast(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target_ok = Path(tmp) / "target-ok"
            proc_ok = subprocess.run(
                [
                    str(BUNDLE_DIR / "harness.sh"),
                    "install",
                    "--mode",
                    "copy",
                    "--check-deps",
                    "--deps-profile",
                    "core",
                    "--target",
                    str(target_ok),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc_ok.returncode, 0, proc_ok.stderr)
            self.assertTrue((target_ok / "scripts" / "check_harness_bundle_sync.py").is_file())
            self.assertFalse((target_ok / "scripts" / "harness.sh").exists())

            bad_manifest = Path(tmp) / "bad-manifest.json"
            bad_manifest.write_text(
                json.dumps(
                    {
                        "schemaVersion": "1.1",
                        "dependencyProfiles": {"core": "core"},
                        "dependencies": [
                            {
                                "id": "missing-dep",
                                "profile": "core",
                                "binary": "no-such-binary-999",
                                "versionArgs": None,
                                "install": {"macos": "brew install missing-dep"},
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            target_fail = Path(tmp) / "target-fail"
            proc_fail = subprocess.run(
                [
                    str(BUNDLE_DIR / "harness.sh"),
                    "install",
                    "--mode",
                    "copy",
                    "--check-deps",
                    "--deps-profile",
                    "core",
                    "--deps-manifest",
                    str(bad_manifest),
                    "--target",
                    str(target_fail),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc_fail.returncode, 1)
            self.assertFalse(target_fail.exists())


if __name__ == "__main__":
    unittest.main()

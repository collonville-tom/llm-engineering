#!/usr/bin/env python3
"""Offline unit and integration tests for sync_third_party_skills."""

from __future__ import annotations

import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

BUNDLE_DIR = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = BUNDLE_DIR / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import sync_third_party_skills as stp  # noqa: E402


def git(cmd: list[str], cwd: Path) -> str:
    proc = subprocess.run(["git", *cmd], cwd=str(cwd), capture_output=True, text=True, check=True)
    return proc.stdout.strip()


def make_skill_repo(root: Path) -> tuple[Path, str, str, str]:
    """Create a local Git repo with two commits C1 (v1) and C2 (v2) for exact-SHA tests."""
    repo = root / "upstream-repo"
    skill_dir = repo / "skills" / "demo-skill"
    skill_dir.mkdir(parents=True)
    git(["init", "-q"], repo)
    git(["config", "user.email", "test@example.invalid"], repo)
    git(["config", "user.name", "Test User"], repo)
    (skill_dir / "SKILL.md").write_text("# Demo v1\n", encoding="utf-8")
    hash_v1 = stp.compute_dir_sha256(skill_dir)
    git(["add", "."], repo)
    git(["commit", "-q", "-m", "v1"], repo)
    c1 = git(["rev-parse", "HEAD"], repo)

    (skill_dir / "SKILL.md").write_text("# Demo v2\n", encoding="utf-8")
    git(["add", "."], repo)
    git(["commit", "-q", "-m", "v2"], repo)
    c2 = git(["rev-parse", "HEAD"], repo)
    return repo, c1, c2, hash_v1


class HashAndLockContractTests(unittest.TestCase):
    def test_sha256_deterministic_and_ignores_junk(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skill = Path(tmp) / "s"
            skill.mkdir()
            (skill / "SKILL.md").write_text("# Hello\n", encoding="utf-8")
            base = stp.compute_dir_sha256(skill)
            (skill / ".DS_Store").write_bytes(b"junk")
            (skill / "__pycache__").mkdir()
            (skill / "__pycache__" / "mod.pyc").write_bytes(b"pyc")
            self.assertEqual(stp.compute_dir_sha256(skill), base)

    def test_real_lockfile_contract(self) -> None:
        lock_path = BUNDLE_DIR / "skills-lock.json"
        raw_text = lock_path.read_text(encoding="utf-8")
        data = json.loads(raw_text)
        self.assertEqual(data["version"], 2)
        self.assertEqual(len(data["skills"]), 33)
        self.assertIn("ponytail", data["skills"])
        self.assertIn("ponytail-audit", data["skills"])
        self.assertNotIn("ponytail-review", data["skills"])
        self.assertNotIn("installedAt", raw_text)
        self.assertNotIn("lastSelectedAgents", raw_text)
        self.assertNotIn("/Us" + "ers/", raw_text)
        for name, entry in data["skills"].items():
            self.assertNotIn(name, stp.OPENSPEC_BASE_SKILLS)
            self.assertRegex(entry["commit"], re.compile(r"^[0-9a-f]{40}$"))
            self.assertRegex(entry["computedHash"], re.compile(r"^[0-9a-f]{64}$"))
            self.assertTrue(entry["skillPath"].endswith("SKILL.md"))


class CaptureAndInstallTests(unittest.TestCase):
    def test_capture_merges_and_excludes_openspec(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            global_skills = root / "global-skills"
            proj_skills = root / "proj-skills"
            (global_skills / "alpha").mkdir(parents=True)
            (global_skills / "alpha" / "SKILL.md").write_text("# Alpha\n", encoding="utf-8")
            (global_skills / "openspec-explore").mkdir(parents=True)
            (global_skills / "openspec-explore" / "SKILL.md").write_text("# OS\n", encoding="utf-8")
            (proj_skills / "beta").mkdir(parents=True)
            (proj_skills / "beta" / "SKILL.md").write_text("# Beta\n", encoding="utf-8")

            global_lock = root / "global.json"
            global_lock.write_text(
                json.dumps(
                    {
                        "version": 3,
                        "lastSelectedAgents": ["cursor"],
                        "skills": {
                            "alpha": {
                                "source": "org/a",
                                "sourceType": "github",
                                "skillPath": "skills/alpha/SKILL.md",
                                "commit": "a" * 40,
                                "installedAt": "2026-01-01T00:00:00Z",
                            },
                            "openspec-explore": {
                                "source": "Fission-AI/OpenSpec",
                                "sourceType": "github",
                                "skillPath": "skills/openspec-explore/SKILL.md",
                                "commit": "b" * 40,
                            },
                        },
                    }
                ),
                encoding="utf-8",
            )
            proj_lock = root / "proj.json"
            proj_lock.write_text(
                json.dumps(
                    {
                        "version": 2,
                        "skills": {
                            "beta": {
                                "source": "org/b",
                                "sourceType": "github",
                                "skillPath": "skills/beta/SKILL.md",
                                "commit": "c" * 40,
                            }
                        },
                    }
                ),
                encoding="utf-8",
            )
            out_lock = root / "skills-lock.json"
            rc = stp.main(
                [
                    "--capture",
                    "--global-lock",
                    str(global_lock),
                    "--target",
                    str(global_skills),
                    "--merge-lock",
                    str(proj_lock),
                    "--merge-skills-dir",
                    str(proj_skills),
                    "--lockfile",
                    str(out_lock),
                ]
            )
            self.assertEqual(rc, 0)
            written = json.loads(out_lock.read_text(encoding="utf-8"))
            self.assertEqual(list(written["skills"].keys()), ["alpha", "beta"])
            self.assertNotIn("installedAt", json.dumps(written))

    def test_install_exact_sha_tamper_detection_and_prune(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo, c1, _, hash_v1 = make_skill_repo(root)
            target = root / "target-skills"
            target.mkdir()
            (target / "openspec-explore").mkdir()
            (target / "extra-unlocked").mkdir()

            lock_path = root / "skills-lock.json"
            lock_data = {
                "version": 2,
                "skills": {
                    "demo-skill": {
                        "commit": c1,
                        "computedHash": hash_v1,
                        "skillPath": "skills/demo-skill/SKILL.md",
                        "source": "local/demo",
                        "sourceType": "local",
                        "sourceUrl": repo.as_uri(),
                    }
                },
            }
            lock_path.write_text(json.dumps(lock_data, indent=2), encoding="utf-8")

            # Dry-run does not touch target.
            rc_dry = stp.main(["--install", "--dry-run", "--lockfile", str(lock_path), "--target", str(target)])
            self.assertEqual(rc_dry, 0)
            self.assertFalse((target / "demo-skill").exists())

            # Real install checks out C1 (not HEAD C2).
            rc_inst = stp.main(["--install", "--lockfile", str(lock_path), "--target", str(target)])
            self.assertEqual(rc_inst, 0)
            self.assertEqual((target / "demo-skill" / "SKILL.md").read_text(encoding="utf-8"), "# Demo v1\n")

            # Check fails because extra-unlocked is present.
            self.assertEqual(stp.main(["--check", "--lockfile", str(lock_path), "--target", str(target)]), 1)

            # Prune removes unlocked skill while preserving openspec-explore.
            rc_prune = stp.main(["--install", "--prune", "--lockfile", str(lock_path), "--target", str(target)])
            self.assertEqual(rc_prune, 0)
            self.assertFalse((target / "extra-unlocked").exists())
            self.assertTrue((target / "openspec-explore").is_dir())
            self.assertEqual(stp.main(["--check", "--lockfile", str(lock_path), "--target", str(target)]), 0)

            # Tamper local file -> check detects HASH_MISMATCH.
            (target / "demo-skill" / "SKILL.md").write_text("# Tampered\n", encoding="utf-8")
            self.assertEqual(stp.main(["--check", "--lockfile", str(lock_path), "--target", str(target)]), 1)

            # Tamper lock hash -> install refuses without writing into target.
            bad_target = root / "bad-target"
            lock_data["skills"]["demo-skill"]["computedHash"] = "0" * 64
            lock_path.write_text(json.dumps(lock_data, indent=2), encoding="utf-8")
            proc = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPTS_DIR / "sync_third_party_skills.py"),
                    "--install",
                    "--json",
                    "--lockfile",
                    str(lock_path),
                    "--target",
                    str(bad_target),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 1)
            payload = json.loads(proc.stdout)
            self.assertFalse(payload["ok"])
            self.assertEqual(payload["skills"][0]["status"], "HASH_MISMATCH")
            self.assertFalse((bad_target / "demo-skill").exists())

    def test_wrapper_symlink_and_installer_dry_run(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            wrapper = root / "harness.sh"
            wrapper.symlink_to(BUNDLE_DIR / "harness.sh")
            empty_target = root / "empty"
            empty_target.mkdir()
            proc = subprocess.run(
                [str(wrapper), "check", "--mode", "copy", "--json", "--target", str(root / "cfg"), "--skills-target", str(empty_target)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 1)
            payload = json.loads(proc.stdout)
            self.assertEqual(payload["skills"]["count"], 33)

            inst = subprocess.run(
                [
                    str(BUNDLE_DIR / "harness.sh"),
                    "install",
                    "--mode",
                    "copy",
                    "--dry-run",
                    "--target",
                    str(root / "cfg"),
                    "--with-skills",
                    "--skills-target",
                    str(empty_target),
                    "--json",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            inst_payload = json.loads(inst.stdout)
            self.assertTrue(inst_payload["bundle"]["ok"])
            self.assertEqual(inst_payload["skills"]["count"], 33)
            if inst.returncode != 0:
                self.assertIn("FETCH_ERROR", inst.stdout)


if __name__ == "__main__":
    unittest.main()

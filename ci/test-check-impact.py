#!/usr/bin/env python3
"""Exercise impact evaluation and fallback without a Nix installation."""

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).with_name("check-impact.sh")

MOCK_NIX = r'''import json
import os
import sys

args = " ".join(sys.argv[1:])
mode = os.environ["MOCK_MODE"]
selected = "''[\"sif\"]''" in args
combined = "--file" in sys.argv
head = os.environ["MOCK_HEAD"] in args
kind = "combined" if combined else "selected" if selected else "full"

with open(os.environ["MOCK_CALLS"], "a") as f:
    f.write(kind + (":head" if head else ":base") + "\n")

if (mode == "basefail" and selected and not head or
    mode == "headfail" and combined or
    mode == "fullfail" and not selected):
    sys.exit(1)

result = {
    "names": ["saga", "sif"],
    "systems": {
        "sif": "/nix/store/" + ("new" if head else "old") + ".drv"
    },
}

if not selected:
    result["systems"]["saga"] = "/nix/store/same.drv"

result["deployNodes"] = (
    ["saga"] if mode in {"nodeploy", "unexpectedchecks"}
    else ["saga", "sif"]
)

if combined:
    result["deployChecks"] = {
        "deploy-activate": "/nix/store/activate.drv",
        "deploy-schema": "/nix/store/schema.drv",
    }

    if mode in {"nodeploy", "emptychecks"}:
        result["deployChecks"] = {}
    if mode == "baddeploynodes":
        result["deployNodes"] = ["saga"]
    if mode == "badnames":
        result["names"] = ["sif"]

    if mode == "badpath":
        result["systems"]["sif"] = "invalid"

    if mode == "badchecks":
        del result["deployChecks"]["deploy-schema"]

    if mode == "badjson":
        print("invalid JSON")
        sys.exit(0)

print(json.dumps(result))
'''


class ImpactTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)

        self.env = os.environ.copy()
        self.env.update({
            "GIT_AUTHOR_NAME": "CI Test",
            "GIT_AUTHOR_EMAIL": "ci@example.invalid",
            "GIT_COMMITTER_NAME": "CI Test",
            "GIT_COMMITTER_EMAIL": "ci@example.invalid",
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_CONFIG_NOSYSTEM": "1",
        })

        self.git("init", "-q")
        self.git("commit", "-q", "--allow-empty", "-m", "base")
        self.base = self.git("rev-parse", "HEAD")

        self.git("commit", "-q", "--allow-empty", "-m", "head")
        self.head = self.git("rev-parse", "HEAD")

        ci = self.repo / "ci"
        ci.mkdir()
        shutil.copyfile(SCRIPT, ci / SCRIPT.name)

        (ci / "plan-impact.py").write_text(
            'import json, os\n'
            'print(json.dumps({"hosts": json.loads(os.environ["MOCK_SCOPE"]), '
            '"reason": "test"}))\n'
        )

        bin_dir = self.repo / "bin"
        bin_dir.mkdir()

        nix = bin_dir / "nix"
        nix.write_text(f"#!{sys.executable}\n" + MOCK_NIX)
        nix.chmod(0o755)

        self.calls = self.repo / "calls.log"
        self.output = self.repo / "step-output"
        self.output.touch()

        self.env.update({
            "GITHUB_OUTPUT": str(self.output),
            "PATH": str(bin_dir) + os.pathsep + self.env["PATH"],
            "MOCK_HEAD": self.head,
            "MOCK_CALLS": str(self.calls),
        })

    def git(self, *args):
        return subprocess.check_output(
            ["git", *args],
            cwd=self.repo,
            env=self.env,
            text=True,
        ).strip()

    def run_impact(self, mode="ok", selective=True, scope='["sif"]'):
        args = ["bash", "ci/check-impact.sh", self.base, self.head]

        if selective:
            args.append("--selective")

        return subprocess.run(
            args,
            cwd=self.repo,
            env={
                **self.env,
                "MOCK_MODE": mode,
                "MOCK_SCOPE": scope,
            },
            capture_output=True,
            text=True,
            timeout=30,
        )

    def assert_full(self, result, fallback=True):
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Impact scope: full", result.stdout)
        self.assertEqual(self.output.read_text(), "validation_scope=full\n")
        self.assertRegex(result.stdout, r"Not evaluated:\s+0\b")
        self.assertRegex(result.stdout, r"sif\s+CHANGED")
        self.assertRegex(result.stdout, r"saga\s+UNCHANGED")

        self.assertEqual(
            "falling back to full impact evaluation" in result.stdout,
            fallback,
        )

        self.assertEqual(
            self.calls.read_text().splitlines()[-2:],
            ["full:base", "full:head"],
        )

    def test_selective_success(self):
        result = self.run_impact()

        self.assertEqual(result.returncode, 0, result.stderr)

        self.assertIn(
            "Selected host and deploy check derivations evaluated.",
            result.stdout,
        )

        self.assertRegex(result.stdout, r"sif\s+CHANGED")
        self.assertRegex(result.stdout, r"saga\s+NOT_EVALUATED")
        self.assertEqual(self.output.read_text(), "validation_scope=selective\n")

        self.assertEqual(
            self.calls.read_text().splitlines(),
            ["selected:base", "combined:head"],
        )

    def test_base_failure(self):
        self.assert_full(self.run_impact("basefail"))

    def test_head_failure(self):
        self.assert_full(self.run_impact("headfail"))

    def test_mismatched_host_inventory(self):
        self.assert_full(self.run_impact("badnames"))

    def test_invalid_derivation(self):
        self.assert_full(self.run_impact("badpath"))

    def test_incomplete_deploy_checks(self):
        self.assert_full(self.run_impact("badchecks"))

    def test_missing_all_deploy_checks(self):
        self.assert_full(self.run_impact("emptychecks"))

    def test_changed_deploy_inventory(self):
        self.assert_full(self.run_impact("baddeploynodes"))

    def test_unexpected_deploy_checks(self):
        self.assert_full(self.run_impact("unexpectedchecks"))

    def test_host_without_deploy_node(self):
        result = self.run_impact("nodeploy")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(
            "Selected host and deploy check derivations evaluated.",
            result.stdout,
        )
        self.assertEqual(
            self.calls.read_text().splitlines(),
            ["selected:base", "combined:head"],
        )

    def test_local_execution_without_step_output(self):
        del self.env["GITHUB_OUTPUT"]
        result = self.run_impact()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.output.read_text(), "")

    def test_invalid_json(self):
        self.assert_full(self.run_impact("badjson"))

    def test_full_mode(self):
        self.assert_full(
            self.run_impact(selective=False),
            fallback=False,
        )

        self.assertEqual(
            self.calls.read_text().splitlines(),
            ["full:base", "full:head"],
        )

    def test_planner_requests_full(self):
        self.assert_full(
            self.run_impact(scope="null"),
            fallback=False,
        )

        self.assertEqual(
            self.calls.read_text().splitlines(),
            ["full:base", "full:head"],
        )

    def test_full_failure_is_not_ignored(self):
        result = self.run_impact("fullfail", selective=False)

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.output.read_text(), "")

        self.assertNotIn(
            "=== Infrastructure impact report ===",
            result.stdout,
        )


if __name__ == "__main__":
    unittest.main()

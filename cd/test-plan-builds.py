#!/usr/bin/env python3
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("plan-builds.py")
A = "/nix/store/" + "a" * 32 + "-system.drv"
B = "/nix/store/" + "b" * 32 + "-system.drv"


class PlannerTests(unittest.TestCase):
    def run_plan(self, candidate, previous=None):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            new = root / "candidate.json"
            new.write_text(json.dumps(candidate) if not isinstance(candidate, str) else candidate)
            cmd = [sys.executable, str(SCRIPT), str(new)]
            if previous is not None:
                old = root / "previous.json"
                if previous != "MISSING":
                    old.write_text(json.dumps(previous))
                cmd += ["--previous", str(old)]
            result = subprocess.run(cmd, capture_output=True, text=True)
            return result.returncode, json.loads(result.stdout) if result.stdout else None

    def test_initial(self):
        code, result = self.run_plan({"saga": A})
        self.assertEqual((code, result["build"]), (0, ["saga"]))

    def test_identical(self):
        code, result = self.run_plan({"saga": A}, {"saga": A})
        self.assertEqual((code, result["build"], result["reuse_candidates"]), (0, [], ["saga"]))

    def test_selective(self):
        code, result = self.run_plan({"saga": B, "sif": A}, {"saga": A, "sif": A})
        self.assertEqual((code, result["changed"], result["unchanged"]), (0, ["saga"], ["sif"]))

    def test_added_workstation(self):
        code, result = self.run_plan({"saga": A, "odin": B}, {"saga": A})
        self.assertEqual((code, result["added"], result["build"]), (0, ["odin"], ["odin"]))

    def test_removed_blocks(self):
        code, result = self.run_plan({"saga": A}, {"saga": A, "sif": B})
        self.assertEqual((code, result["removed"], result["blocked"]), (2, ["sif"], True))

    def test_invalid_inputs(self):
        for candidate, previous in [({}, None), ({"saga": "bad"}, None),
                                    ({"saga": A}, {}), ({"saga": A}, "MISSING"),
                                    ('{"saga": 1, "saga": 2}', None),
                                    ("not json", None), ({"../saga": A}, None)]:
            with self.subTest(candidate=candidate, previous=previous):
                self.assertEqual(self.run_plan(candidate, previous), (1, None))


if __name__ == "__main__":
    unittest.main()

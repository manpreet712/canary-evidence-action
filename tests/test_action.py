# SPDX-License-Identifier: Apache-2.0
"""Exercise the installed action contract from a separate caller workspace."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


RUNNER = Path(__file__).resolve().parents[1] / "run.py"
CONFIG = "private folder/plan.json"
COUNTS = "private folder/totals.csv"
FILES = {"CE_CONFIG": CONFIG, "CE_COUNTS": COUNTS}
HEADER = "window,arm,route,assigned,observed,failed\n"
CONTROL = "private-window,control,private-route,4,4,0\n"
CANDIDATE = "private-window,candidate,private-route,16,14,0\n"


class ActionTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.workspace = self.root / "caller workspace"
        self.plan = self.workspace / CONFIG
        self.counts = self.workspace / COUNTS
        self.plan.parent.mkdir(parents=True)
        self.plan.write_text(json.dumps({
            "window": "private-window", "mix": {"private-route": 1}, "threshold": "1/16",
            "expected": {"control": {"private-route": 4}, "candidate": {"private-route": 16}},
        }), encoding="utf-8")
        self.counts.write_text(HEADER + CONTROL + CANDIDATE, encoding="utf-8")

    def invoke(self, decision, code, **inputs):
        output = self.root / "outputs"
        summary = self.root / "summary.md"
        for file in (output, summary):
            file.write_text("", encoding="utf-8")
        env = {k: v for k, v in os.environ.items() if not k.startswith(("GITHUB_", "CE_"))}
        env.update(GITHUB_WORKSPACE=str(self.workspace), GITHUB_OUTPUT=str(output),
                   GITHUB_STEP_SUMMARY=str(summary), **inputs)
        result = subprocess.run(
            [sys.executable, "-I", "-B", "-S", RUNNER], cwd=self.workspace, env=env,
            capture_output=True, text=True, timeout=10,
        )
        report = summary.read_text(encoding="utf-8")
        raw = output.read_text(encoding="utf-8")
        combined = result.stdout + result.stderr + raw + report
        self.assertEqual(result.returncode, code, combined)
        for private in ("private-window", "private-route", "private folder", str(self.root)):
            self.assertNotIn(private, combined)
        lines = raw.splitlines()
        values = dict(line.split("=", 1) for line in lines)
        self.assertEqual(len(values), len(lines), "duplicate output key")
        self.assertEqual(values["decision"], decision)
        self.assertEqual(values["exit-code"], str(code))
        if decision == "INVALID":
            for field in ("lower", "upper", "threshold", "unresolved"):
                self.assertFalse(values.get(field))
        else:
            self.assertEqual(values["synthetic"], inputs.get("CE_SAMPLE", "false"))
        if inputs.get("CE_SUMMARY") == "false":
            self.assertEqual(report, "")
        elif decision != "INVALID":
            self.assertIn(decision, report)
        return values

    def test_explicit_bundled_sample(self):
        values = self.invoke("HOLD", 3, CE_SAMPLE="true")
        self.assertEqual((values["lower"], values["upper"], values["threshold"],
                          values["unresolved"]), ("0", "1/100", "1/200", "2"))

    def test_local_counts_and_exact_boundary(self):
        # Each missing candidate result contributes 1/16 to the upper bound.
        for seen, failed, decision, code, lower, upper in (
            (14, 0, "HOLD", 3, "0", "1/8"),
            (15, 0, "PROMOTE", 0, "0", "1/16"),
            (15, 1, "HOLD", 3, "1/16", "1/8"),
            (16, 2, "STOP", 4, "1/8", "1/8"),
        ):
            with self.subTest(observed=seen, failed=failed):
                row = f"private-window,candidate,private-route,16,{seen},{failed}\n"
                self.counts.write_text(HEADER + CONTROL + row, encoding="utf-8")
                values = self.invoke(decision, code, **FILES)
                self.assertEqual((values["lower"], values["upper"]), (lower, upper))
                self.assertEqual(values["threshold"], "1/16")
                self.assertEqual(values["unresolved"], str(16 - seen))

    def test_summary_opt_out_preserves_result(self):
        self.invoke("HOLD", 3, CE_SUMMARY="false", **FILES)

    def test_reject_ambiguous_or_missing_inputs(self):
        for inputs in ({}, {"CE_CONFIG": CONFIG}, {"CE_COUNTS": COUNTS},
                       dict(FILES, CE_SAMPLE="true"), {"CE_SAMPLE": "true", "CE_CONFIG": CONFIG},
                       dict(FILES, CE_COUNTS="private folder/missing.csv")):
            with self.subTest(inputs=inputs):
                self.invoke("INVALID", 2, **inputs)

    def test_reject_absolute_or_outside_paths_even_with_valid_evidence(self):
        outside = self.root / "outside.csv"
        outside.write_bytes(self.counts.read_bytes())
        (self.workspace / "linked.csv").symlink_to(outside)
        for path in (str(self.counts), "../outside.csv", "linked.csv"):
            with self.subTest(path=path):
                self.invoke("INVALID", 2, CE_CONFIG=CONFIG, CE_COUNTS=path)

    def test_reject_incomplete_duplicate_or_inconsistent_rows(self):
        for row in ("", CANDIDATE * 2, CANDIDATE.replace("16,14", "17,14"),
                    CANDIDATE.replace("14,0", "14,15"), CANDIDATE.replace("14,0", "14.5,0")):
            with self.subTest(row=row):
                self.counts.write_text(HEADER + CONTROL + row, encoding="utf-8")
                self.invoke("INVALID", 2, **FILES)

    def test_invalid_plan_has_no_numeric_verdict(self):
        self.plan.write_text('{"window":"private-window",', encoding="utf-8")
        self.invoke("INVALID", 2, **FILES)


if __name__ == "__main__":
    unittest.main()

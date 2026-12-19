# SPDX-License-Identifier: Apache-2.0
"""Assess one closed canary window on a GitHub Actions runner."""

import csv
import os
from pathlib import Path
import sys

# The action uses isolated Python. Import the bundled evaluator from this
# action's directory, never the repository that supplied the counts.
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from canary_evidence.counts import assess_csv

EXITS = {"PROMOTE": 0, "INVALID": 2, "HOLD": 3, "STOP": 4}
GUIDANCE = {
    "PROMOTE": "Every completion meets the limit. Keep other rollout checks in place.",
    "HOLD": "Missing outcomes could change the decision. Recover evidence or collect a new window.",
    "STOP": "Even the smallest possible excess exceeds the limit. Review the candidate.",
    "INVALID": "No verdict. Check the input selection, file paths, plan and count totals.",
}


def flag(name, default):
    value = os.environ.get(name, default)
    if value not in ("true", "false"):
        raise ValueError("expected a boolean flag")
    return value == "true"


def local_file(workspace, name):
    path = Path(name)
    if not name or path.is_absolute() or ".." in path.parts:
        raise ValueError("expected a workspace path")
    resolved = (workspace / path).resolve(strict=True)
    if not resolved.is_relative_to(workspace) or not resolved.is_file():
        raise ValueError("expected a regular workspace file")
    return resolved


def assess(sample):
    config, counts = os.getenv("CE_CONFIG", ""), os.getenv("CE_COUNTS", "")
    if sample:
        if config or counts:
            raise ValueError("ambiguous input")
        return assess_csv(ROOT / "examples/config.json", ROOT / "examples/window.csv")
    base = Path(os.environ["GITHUB_WORKSPACE"])
    if not base.is_absolute():
        raise ValueError("expected a workspace")
    base = base.resolve(strict=True)
    return assess_csv(local_file(base, config), local_file(base, counts))


def report(result, sample, summary):
    decision = result["decision"]
    code = EXITS[decision]
    fields = {"decision": decision, "exit-code": code, "synthetic": str(sample).lower()}
    source = "Synthetic sample" if sample else "Workspace files"
    title = f"Canary Evidence · {decision}"
    lines = [f"### {title}", "", source, "", GUIDANCE[decision]]
    if decision != "INVALID":
        # Only calculated numbers and fixed labels may reach workflow files.
        for key in ("lower", "upper", "threshold", "unresolved"):
            fields[key] = result[key]
        lines.extend([
            "", "| Candidate minus control | Value |", "| --- | ---: |",
            f"| Minimum excess failure rate | {fields['lower']} |",
            f"| Maximum excess failure rate | {fields['upper']} |",
            f"| Allowed excess | {fields['threshold']} |",
            f"| Unresolved requests | {fields['unresolved']} |",
        ])
    if summary:
        with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf-8") as stream:
            stream.write("\n".join(lines) + "\n\n")
    with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as stream:
        for key, value in fields.items():
            stream.write(f"{key}={value}\n")
    print(f"{title} · {source}. {GUIDANCE[decision]}")
    return code


def main():
    summary = sample = False
    try:
        summary = flag("CE_SUMMARY", "true")
        sample = flag("CE_SAMPLE", "false")
        result = assess(sample)
    except (ValueError, OSError, KeyError, csv.Error, RuntimeError, OverflowError):
        result = {"decision": "INVALID"}
    try:
        return report(result, sample, summary)
    except (OSError, KeyError, ValueError):
        print("Could not write the GitHub Actions result.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())

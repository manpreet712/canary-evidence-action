# SPDX-License-Identifier: Apache-2.0
"""Evaluate exact totals for a closed window without expanding requests."""

import csv
from pathlib import Path
import re

from .core import _count_interval
from .schema import _fields, _identifier, _require, loads, validate_plan

HEADER = ("window", "arm", "route", "assigned", "observed", "failed")
COUNT = re.compile(r"(?:0|[1-9][0-9]{0,31})")


def assess_counts(config, rows):
    """Return bounds for one row per arm and route. No ID recovery is possible."""
    window, mix, threshold, expected = validate_plan(config)
    missing, failures = {}, {}
    try:
        rows = iter(rows)
    except TypeError as exc:
        raise ValueError("expected an iterable of count rows") from exc
    for row in rows:
        _fields(row, HEADER)
        _require(row["window"] == window, "wrong count window")
        key = _identifier(row["arm"]), _identifier(row["route"])
        _require(key in expected, "unknown arm or route")
        _require(key not in missing, "duplicate count row")
        assigned, observed, failed = (row[k] for k in HEADER[3:])
        _require(all(type(n) is int and 0 <= n < 10**32 for n in (assigned, observed, failed)),
                 "counts must be nonnegative integers of at most 32 digits")
        _require(assigned == expected[key], "assignment counts disagree")
        _require(failed <= observed <= assigned, "expected failed <= observed <= assigned")
        missing[key] = assigned - observed
        failures[key] = failed
    _require(missing.keys() == expected.keys(), "missing arm or route")
    result = _count_interval(mix, threshold, expected, missing, failures)
    return dict(result, threshold=str(threshold))


def _rows(stream):
    reader = csv.reader(stream, strict=True)
    _require(next(reader, []) == list(HEADER), "expected columns " + ",".join(HEADER))
    for values in reader:
        _require(len(values) == len(HEADER), f"wrong column count on line {reader.line_num}")
        row = dict(zip(HEADER, values))
        for key in HEADER[3:]:
            _require(COUNT.fullmatch(row[key]), f"invalid {key} count on line {reader.line_num}")
            row[key] = int(row[key])
        yield row


def _assess_files(config, window):
    plan = loads(config.read_text(encoding="utf-8-sig"))
    with window.open("r", encoding="utf-8-sig", newline="") as stream:
        return assess_counts(plan, _rows(stream))


def assess_csv(config_path, csv_path):
    """Read a local JSON plan and a strict CSV of measured totals."""
    return _assess_files(Path(config_path), Path(csv_path))

# SPDX-License-Identifier: Apache-2.0
"""Read a single closed window, with optional simulated recovery replies."""

import json
import re
from collections import Counter
from fractions import Fraction

ARMS = ("control", "candidate")
NUMBER = re.compile(r"-?[0-9]{1,32}(?:[.][0-9]{1,32}|/[0-9]{1,32})?")


def _require(ok, message):
    if not ok:
        raise ValueError(message)


def _object(pairs):
    out = {}
    for key, value in pairs:
        _require(key not in out, "duplicate JSON field")
        out[key] = value
    return out


def _reject_float(_):
    raise ValueError("use integer labels and quote noninteger rates")


def loads(text):
    """Reject duplicate fields and floating-point inputs before validation."""
    try:
        return json.loads(text, object_pairs_hook=_object, parse_float=_reject_float,
                          parse_constant=_reject_float)
    except RecursionError as exc:
        raise ValueError("input nested too deeply") from exc


def _fields(obj, names):
    _require(isinstance(obj, dict) and obj.keys() == set(names),
             "wrong field set, check the input contract")


def _identifier(value):
    _require(isinstance(value, str) and 0 < len(value) <= 128 and
             value.isprintable() and value.strip() == value,
             "identifiers must be 1 to 128 printable characters without edge spaces")
    return value


def _rational(value):
    _require(type(value) in (int, str) and NUMBER.fullmatch(str(value)),
             "expected an integer or quoted decimal or fraction")
    try:
        return Fraction(value)
    except (ValueError, ZeroDivisionError) as exc:
        raise ValueError("invalid rate or denominator") from exc


PLAN_FIELDS = ("window", "mix", "threshold", "expected")


def validate_plan(data):
    """Normalize a fixed route mix, allowed excess and assignment totals."""
    _fields(data, PLAN_FIELDS)
    window = _identifier(data["window"])
    threshold = _rational(data["threshold"])
    _require(-1 <= threshold <= 1, "expected a threshold between -1 and 1")
    _require(isinstance(data["mix"], dict), "expected a route mix")
    mix = {_identifier(route): _rational(w) for route, w in data["mix"].items()}
    _require(sum(mix.values()) == 1 and all(w >= 0 for w in mix.values()),
             "route weights must be nonnegative and sum to one")
    expected = {}
    _fields(data["expected"], ARMS)
    for arm in ARMS:
        _fields(data["expected"][arm], mix)
        for route, count in data["expected"][arm].items():
            _require(type(count) is int and count > 0, "missing or invalid denominator")
            expected[arm, route] = count
    return window, mix, threshold, expected


def validate(data):
    """Return normalized values without changing the input."""
    _require(isinstance(data, dict), "expected a JSON object")
    required = {*PLAN_FIELDS, "assignments", "observations"}
    _require(required <= data.keys() <= required | {"max_per_epoch", "lookups"},
             "missing or unexpected window fields")
    window, mix, threshold, expected = validate_plan({k: data[k] for k in PLAN_FIELDS})
    limit = data.get("max_per_epoch", 0)
    _require(type(limit) is int and 0 <= limit <= 8, "max_per_epoch must be 0 to 8")

    def rows(section, *names):
        items = data.get(section, [])
        _require(isinstance(items, list), "expected a list in " + section)
        for row in items:
            _fields(row, ("window", "id", *names))
            _require(row["window"] == window, "wrong window in " + section)
            yield _identifier(row["id"]), row

    assignments = {}
    for key, row in rows("assignments", "arm", "route"):
        cell = _identifier(row["arm"]), _identifier(row["route"])
        _require(cell in expected, "unknown arm or route")
        _require(key not in assignments, "duplicate assignment")
        assignments[key] = cell
    _require(Counter(assignments.values()) == expected, "assignment counts disagree")

    known, replies, seen = {}, {}, {}
    for section, extra in (("observations", ()), ("lookups", ("epoch",))):
        for key, row in rows(section, "failed", *extra):
            _require(key in assignments, "unassigned ID")
            label = row["failed"]
            if section == "observations" or label is not None:
                _require(type(label) is int and label in (0, 1), "expected 0 or 1")
                _require(seen.setdefault(key, label) == label, "conflicting labels")
            if section == "observations":
                _require(key not in known, "duplicate observation")
                known[key] = label
            else:
                epoch = row["epoch"]
                _require(type(epoch) is int and epoch in (0, 1), "invalid epoch")
                _require((epoch, key) not in replies, "duplicate reply")
                replies[epoch, key] = label
    return mix, threshold, assignments, known, replies

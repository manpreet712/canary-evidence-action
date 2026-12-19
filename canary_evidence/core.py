# SPDX-License-Identifier: Apache-2.0
"""Exact arithmetic for a fixed set of binary request outcomes."""

from fractions import Fraction
from heapq import nlargest


def _exact(value):
    if type(value) not in (int, Fraction):
        raise ValueError("use integers or fractions in the same units")
    return value


def verdict(lower, upper, threshold):
    """Classify an interval. Equality with the allowed excess permits a pass."""
    _exact(threshold)
    if _exact(lower) > _exact(upper):
        raise ValueError("inverted bounds")
    if upper <= threshold:
        return "PROMOTE"
    return "STOP" if lower > threshold else "HOLD"


def cannot_resolve(lower, upper, threshold, weights, remaining):
    """Prove a HOLD cannot resolve under the single-label call budget.

    Supply one absolute weight per distinct unresolved ID, including missed IDs.
    A false result means the budget alone does not rule out a decision. Neither
    accessibility nor the helpfulness of a future response is assumed.
    """
    if type(remaining) is not int or remaining < 0:
        raise ValueError("remaining must be a nonnegative integer")
    if verdict(lower, upper, threshold) != "HOLD":
        return False
    values = tuple(_exact(v) for v in weights)
    if any(v < 0 for v in values) or sum(values) != upper - lower:
        raise ValueError("absolute unresolved weights must sum to the interval width")
    movement = sum(nlargest(remaining, values))
    return lower + movement <= threshold and upper - movement > threshold


def interval(mix, threshold, assignments, known):
    """Calculate the range of standardized candidate minus control failures."""
    from collections import Counter

    counts = Counter(assignments.values())
    missing = Counter()
    failures = Counter()
    for key, cell in assignments.items():
        if key in known:
            failures[cell] += known[key]
        else:
            missing[cell] += 1
    return _count_interval(mix, threshold, counts, missing, failures)


def _count_interval(mix, threshold, counts, missing, failures):
    """Bound excess failures using validated totals for each arm and route."""
    lower = upper = Fraction(0)
    cells = []
    for (arm, route), n in sorted(counts.items()):
        f, u = failures[arm, route], missing[arm, route]
        cells.append(dict(arm=arm, route=route, assigned=n, failures=f, missing=u))
        unit = mix[route] / n
        if arm == "candidate":
            lower += unit * f
            upper += unit * (f + u)
        else:
            lower -= unit * (f + u)
            upper -= unit * f
    return dict(lower=str(lower), upper=str(upper), decision=verdict(lower, upper, threshold),
                unresolved=sum(missing.values()), cells=cells)

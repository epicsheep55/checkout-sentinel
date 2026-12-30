"""Separate detection of a seeded defect from a broken test harness."""

from __future__ import annotations

from collections import Counter

ALL_CASES = frozenset(
    f"{prefix}-{index:02d}"
    for prefix, size in (("RULE", 4), ("API", 10), ("UI", 6))
    for index in range(1, size + 1)
)
# An expected failure in the wrong assertion is itself a regression.
# Fingerprints are independent of the implementation and include both sides.
FINGERPRINTS = {
    "clean": {},
    "rounding": {
        "RULE-01": ("Discount in cents", 188, 187),
        "RULE-03": ("Totals differing from Decimal oracle", 0, 24),
        "UI-01": ("Total after 15% discount", "$14.62", "$14.63"),
    },
    "retry": {
        "API-04": ("Repeated request", 200, 201),
        "API-05": ("Key used for a different payload", [409, "KEY_REUSED"], [201, None]),
        "API-08": ("HTTP outcomes, sorted", [200] * 5 + [201], [201] * 5 + [409]),
        "API-10": ("Replay accepted", 200, 409),
        "UI-02": ("Receipt after retry", "FS-0001", "FS-0002"),
    },
    "stock": {
        "API-06": ("Stale commit", [409, "INSUFFICIENT_STOCK"], [201, None]),
        "API-07": ("HTTP outcomes, sorted", [201] + [409] * 5, [201] * 6),
        "UI-03": ("Checkout after the last lamp sells", "Your bag", "Receipt"),
    },
}
EXPECTED = {mode: frozenset(cases) for mode, cases in FINGERPRINTS.items()}


def problems(run: dict) -> list[str]:
    """A crashing browser, skipped case or unexpected failure can never count as a kill."""
    mode = run["mode"]
    expected = EXPECTED[mode]
    rows = run["cases"]
    ids = [row["id"] for row in rows]
    errors = []
    if run["exit"] != (1 if expected else 0):
        errors.append(f"Unexpected pytest exit {run['exit']}")
    if set(ids) != ALL_CASES:
        missing = ", ".join(sorted(ALL_CASES - set(ids)))
        extra = ", ".join(sorted(set(ids) - ALL_CASES))
        errors.append(f"Case set changed. Missing [{missing}], extra [{extra}]")
    if len(ids) != len(set(ids)):
        errors.append("Duplicate IDs: " + ", ".join(k for k, v in Counter(ids).items() if v > 1))
    for row in rows:
        code = row["id"]
        misses = [check for check in row["checks"] if not check["ok"]]
        want = "failed" if code in expected else "passed"
        if row["status"] != want:
            errors.append(f"{code} expected {want}, observed {row['status']}")
        if not row["checks"] or len(misses) != int(code in expected):
            errors.append(f"{code} missing or inconsistent assertion evidence")
        elif misses:
            check = misses[0]
            if (check["label"], check["expected"], check["actual"]) != FINGERPRINTS[mode][code]:
                errors.append(f"{code} did not match the expected fault signature")
        if any(c["ok"] != (c["expected"] == c["actual"]) for c in row["checks"]):
            errors.append(f"{code} inconsistent assertion result")
        if code.startswith("UI-") and row["status"] == "failed" and not row.get("screenshot"):
            errors.append(f"{code} missing browser screenshot")
    return errors

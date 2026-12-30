# Defect study · A half-cent discount

**Environment** · Fold Supply, local synthetic checkout with the `rounding` fault enabled.

**Impact** · An order can cost one cent more than the amount specified by the promotion policy. In the recorded matrix, this happened in 24 of 94 valid basket and coupon combinations. This is a controlled experiment.

## Reproduction

```sh
uv run python -m store.server --fault rounding
```

1. Open http://127.0.0.1:8312/ and add one Grid journal.
2. Enter `DESK15`, then press Enter.
3. Inspect **Discount**, **Shipping** and **Total**.

| Line | Expected | Observed |
| --- | ---: | ---: |
| Subtotal | $12.50 | $12.50 |
| Discount | $1.88 | $1.87 |
| Shipping | $4.00 | $4.00 |
| Total | **$14.62** | **$14.63** |

[Browser evidence captured on failure](store.png)

## Isolation

When UI-01 detects the incorrect total, the first question is whether display formatting changed the price. RULE-01 reproduces the discrepancy without a browser or HTTP server. The pricing function already returns 187 cents of savings. The renderer displays the received amount correctly.

The discount is 15% of 1,250 cents, or 187.5 cents. Truncating to the lower whole cent gives 187. The shop policy rounds a half-cent upwards to 188. With nonnegative integer amounts the reference implementation calculates `(subtotal * 15 + 50) // 100` once per basket.

## Regression proof

RULE-03 computes the expected amounts separately with `Decimal` and `ROUND_HALF_UP`. It checks six possible journal quantities, four tray quantities and two lamp quantities, removes the empty basket and evaluates each remaining basket twice, with and without the promotion. That produces (6 × 4 × 2 − 1) × 2 = 94 combinations.

```sh
uv run python -m sentinel --mode rounding
uv run python -m sentinel --mode clean
```

Each command replaces the generated viewer with a report for that run. Use `uv run python -m sentinel` for a fresh side-by-side comparison of all four modes. The seeded fault stays in the lab to protect the regression test against future weakening.

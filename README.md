# Checkout Sentinel

A regression lab for three small checkout mistakes with expensive consequences. A coupon adds a cent, a retried request creates two orders, or six shoppers manage to buy the very last lamp.

The lab runs the same 20 cases against a clean shop and three deliberately broken versions. A run passes only when the baseline is clean and each fault produces its exact expected symptoms. Open the report to compare one case across all four runs.

[**Open the interactive demo ↗**](https://epicsheep55.github.io/checkout-sentinel/) · [Offline sample](docs/index.html) · [Test design](docs/test-design.md) · [Defect walkthrough](docs/one-cent.md) · [Storefront](docs/store.png)

![Recorded report with the expected and observed checkout totals, test list, fault comparison and a browser screenshot](docs/report.png)

## Inspect the evidence in a minute

Open the [live report](https://epicsheep55.github.io/checkout-sentinel/) or download the raw [docs/index.html](docs/index.html) for offline use. The sample embeds genuine results and screenshots from a local run with synthetic products. It has no dependencies on a live test service.

1. Open **Price rounding**, choose **UI-01** and enlarge the browser capture. The receipt preview is one cent too high.
2. Open **Last unit**, select **HTTP** and inspect **API-07**. Six independent clients tried to reserve one item.
3. Under **Compare API-07 across runs**, choose **Clean baseline**. Check that only one shopper received HTTP 201.
4. Each case has a command for reproducing it locally. Export JSON for the full matrix without the embedded images.

| Recorded run | Passing cases | Detected failures | Evidence |
| --- | ---: | ---: | --- |
| Clean baseline | 20 | 0 | Correct prices, inventory and receipts |
| Price rounding | 17 | 3 | 24 of 94 cart and coupon combinations disagree with a decimal oracle |
| Order retry | 15 | 5 | A second receipt replaces the original after an identical request |
| Last unit | 17 | 3 | All six buyers receive a success response for one lamp |

These are four executions of the same suite. Three detected mutations demonstrate coverage of those particular faults. They do not establish a defect detection rate for other systems.

## Run locally

Use Python 3.12, [uv](https://docs.astral.sh/uv/getting-started/installation/) and Google Chrome. The first setup needs network access to download the locked packages and a browser driver through Selenium Manager. The test traffic stays on loopback. Every browser uses a disposable profile.

```sh
uv sync --locked --python 3.12
uv run python -m pytest -q
uv run python -m sentinel
```

The first test command runs the reference store plus the evidence and viewer self-tests. The second command runs the full fault matrix and generates **`artifacts/report.html`**. Intentionally broken runs print pytest failures. Use the final **Gate passed** message and the process exit code to decide whether the experiment succeeded.

| Goal | Command |
| --- | --- |
| Run the 14 pricing and HTTP scenarios without opening Chrome | `uv run python -m pytest -m "unit or contract"` |
| Run just the six store UI scenarios | `uv run python -m pytest -m "browser and not report"` |
| Verify the report and gate | `uv run python -m pytest -m report` |
| Run a single controlled experiment | `uv run python -m sentinel --mode retry` |
| See a deliberately failing Selenium check | `uv run python -m pytest --fault rounding tests/test_browser.py::test_coupon_rounding` |
| Measure branch and line coverage for the shop | `uv run python -m pytest --cov=store --cov-branch --cov-report=term-missing` |
| Check formatting and lint | `uv run ruff format --check .` and `uv run ruff check .` |

### Test the published demos locally

The [optional portfolio suite](examples/portfolio/README.md) applies the same Selenium approach to five self-contained pages. Ten checks exercise desktop and touch-emulated layouts, including changed totals, replays, filtering and file imports. The checkout regression run is self-contained and does not require the other repositories.

## Try the storefront

```sh
uv run python -m store.server --port 8312
```

Open [the local shop](http://127.0.0.1:8312/). Add a grid journal and enter `DESK15`. The total should be **$14.62**. Place a test order, then choose **Retry last request**. The receipt ID should remain unchanged. Stop the server with Ctrl+C. Restart with `--fault rounding` to see the defect below.

![Fold Supply, a fictional shop with three original illustrated products. The seeded rounding error shows a total of $14.63.](docs/store.png)

The demo has no accounts, payments or personal data fields. Stock lives in memory for the lifetime of the server. Use the exact loopback address printed at startup. The server rejects other hosts.

## What to inspect in the code

- [The domain model](store/domain.py) uses integer cents, immutable basket identities and a single critical section around replay checks and inventory writes.
- [The decimal oracle](tests/test_rules.py) enumerates every feasible basket independently from the production pricing implementation.
- [HTTP tests](tests/test_contract.py) synchronize six clients with a barrier and verify both the HTTP response distribution and the remaining inventory.
- [Selenium page objects](tests/pages.py) use explicit conditions tied to the actual request lifecycle. [The browser suite](tests/test_browser.py) includes a 390 px viewport, stale quotes and keyboard coupon entry.
- [The evidence gate](sentinel/gate.py) checks case identities, individual mismatches, screenshots and pytest exit codes. [The viewer tests](tests/test_viewer.py) exercise the report in Chrome.
- [GitHub Actions](.github/workflows/regression.yml) is configured to check code style, run the experiment and retain a seven-day evidence artifact. Local results and CI runs are separate sources of evidence.

## Scope and authorship

This is an AI-assisted portfolio project built with OpenAI Codex. AI contributed to design, implementation, tests and documentation. The original fictional store keeps every scenario reproducible and independent of external retailers. It simulates a single-process checkout and has no payment gateway, distributed transactions or persistent customer records. The [test design](docs/test-design.md) covers these boundaries, failure modes and extension points.

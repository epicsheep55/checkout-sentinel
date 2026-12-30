# Acceptance checks for offline demos

These optional tests exercise the public HTML exports of five sibling projects. Use them after changing a demo or its bundler. The main checkout suite runs independently.

## Run

From the Checkout Sentinel repository root, use Python 3.11+, Chrome, and the existing locked development dependencies. Selenium Manager can provision a matching ChromeDriver on first use. For an offline run, install the matching driver first and set `SE_OFFLINE=true`.

```sh
uv sync --frozen
uv run --frozen python -m pytest examples/portfolio -q
```

Missing sibling exports are skipped by default. For the full release check, put the four other repositories next to this one, retaining their names below. Each repository supplies its own `docs/index.html`. No other project dependencies or local services are needed.

```sh
uv run --frozen python -m pytest examples/portfolio -q --require-all --captures artifacts/previews
```

| Folder | What the browser verifies |
| --- | --- |
| `checkout-sentinel` | The clean report has 20 cases. Filter the rounding defect, check the one-cent discrepancy and open its evidence. |
| `shortlist-lab` | Search for one fictional employer, inspect the match explanation and switch to board and agenda. |
| `parcel-proof` | Inspect a disputed parcel, compare 223 vs 221 deliveries and verify that replay leaves the displayed totals unchanged. |
| `signal-triage` | Switch to a DHCP incident, open the evidence table, inspect a client and close its detail dialog. |
| `citebench` | Trace a blocked release to Q05, try a policy question, swap tuned builds and import 40 synthetic abstentions. |

## What a pass means

A full run has ten cases. Headless Chrome tests the five pages at 1440 × 940 and again with touch emulation at 390 × 844. Each viewport uses its own temporary browser profile. A separate loopback server per case serves only the selected HTML snapshot at the root URL. The test site blocks external scripts, images, API requests and form submissions. Keep the fixtures synthetic.

The suite checks visible images, severe browser errors, page and dialog width, and scenario-specific outcomes. A table inside its own horizontal scroller is fine. A whole page wider than the viewport fails. To repeat just one scenario, append `-k "signal and mobile"`.

With `--captures`, the suite saves the initial render of each page as `<project>.png` and `<project>-mobile.png` before interaction. It also attempts a local `-failure.png` capture if an interaction fails. Use a new output directory for each comparison to keep old failures separate. Results cover these static exports and emulated dimensions. They do not measure live services, real devices or other browser engines.

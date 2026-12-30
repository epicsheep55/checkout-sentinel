# Test design and operating limits

## Architecture

```mermaid
flowchart LR
    P[pytest] --> U[Rule tests]
    P --> C[HTTP client]
    P --> W[Selenium page objects]
    W --> B[Headless Chrome]
    B --> S[Loopback shop]
    C --> S
    S --> D[Checkout model]
    U --> D
    U --> O[Independent Decimal oracle]
    P --> E[JSON evidence and PNG captures]
    E --> G[Expected failure gate]
    E --> H[Offline HTML report]
```

The shop has no runtime packages outside the Python standard library. Each HTTP or Selenium case receives a new shop on an OS-assigned loopback port. Its state cannot leak into the next case. Chrome sessions are reused within a pytest process to avoid repeated browser startup. The fixture launches a clean desktop session and a separate emulated mobile session, then quits both on teardown.

## Decisions and limits

| Risk | Design | Boundary |
| --- | --- | --- |
| Rounding on the wrong line | One integer-cent calculation per basket, compared against decimal arithmetic | Positive USD prices only |
| Double submission | An order key identifies a normalized cart. A retry returns its original receipt before checking stock | Keys last only as long as one server process |
| Overselling | Stock checks, writes and receipt publication share one lock | A production cluster would need persistent constraints and a database transaction |
| Stale quote | An HTTP client buys the last lamp between the browser quote and commit | No payment provider or inventory reservation timeout |
| Brittle UI automation | Stable `data-test` selectors and an explicit request phase for each cart action | The test contract depends on the UI updating that phase correctly |
| Spurious detection | Exact error signatures, expected pytest exit, complete case set and browser screenshots | Only three manually defined mutations are modeled |

The design favors deterministic, fast local reproduction. The concurrency tests check invariants across possible schedules. A barrier releases six clients together. It does not guarantee a specific thread interleaving or model production traffic.

## Contract

| Operation | Request | Successful result |
| --- | --- | --- |
| `GET /api/catalog` | No body | Product metadata, inventory, active experiment |
| `POST /api/quote` | JSON cart | Integer-cent subtotal, discount, shipping and total |
| `POST /api/orders` | Same JSON and `Idempotency-Key` | HTTP 201 for a new order, HTTP 200 for an exact replay |

```json
{
  "items": {"pad": 1, "tray": 1},
  "promo": "DESK15"
}
```

An exhausted item or reuse of a key with a different payload gives HTTP 409. Invalid cart values give HTTP 422. The API rejects unknown fields, duplicate JSON keys and quantities encoded as booleans. All fixtures are synthetic.

### Why API-03 splits a request

A Windows run intermittently lost the response to an invalid request. The server had enough information in the headers to reject it, then closed the socket while the body was still arriving. The client sometimes saw a connection reset instead of the expected error.

For the 403, 413 and 415 cases, the test sends headers, waits until a response is readable, then finishes sending the body. It checks the original status and JSON code without retrying. The server responds immediately and discards late bytes for at most one second or 16 KiB. The JSON input limit stays at 8 KiB. This is a small loopback fixture with one request per connection.

## Interpreting failures

1. Read the earliest failed assertion and its actual value. A screenshot preserves browser state at the failure.
2. Compare the same case with the clean baseline using the inspector. Check whether the rule, API or browser layer first exposes the outcome.
3. Use the generated pytest command from the repository root. A direct run against an injected fault is expected to exit with status 1.
4. Run the full matrix after a change. The experiment launcher exits 0 for a correct reference matrix, 1 for an unexpected result and 2 if it cannot assemble evidence.

A missing driver, time-out, skipped test, unexpected assertion, changed case set or omitted failure screenshot invalidates the gate. No test retries hide instability. Browser and API durations include fixture setup and teardown. Browser startup is charged to the first test using the session. The durations are diagnostic timings, not performance benchmarks.

## Refresh the sample

```sh
uv run python -m sentinel
uv run python -c "from shutil import copyfile; copyfile('artifacts/report.html', 'docs/index.html'); copyfile('artifacts/rounding/UI-01.png', 'docs/store.png')"
uv run python -m pytest -q -m report
uv run python -c "from shutil import copyfile; copyfile('artifacts/report.png', 'docs/report.png')"
```

The viewer self-test loads only the stored report data, renders it with the current templates and checks that the output still matches the sample before testing the controls. Keep all three screenshots in the embedded report synthetic. Browser captures are restricted to the fixture's exact loopback URL. The public sample contains no terminal logs, absolute paths, system account names or external image requests.

## Extending the suite

Add a `case` marker with a stable ID, scenario title and layer. Declare that ID in `sentinel/gate.py` and use the `expect` fixture to preserve expected and observed values. Add a fault fingerprint only after confirming the intended business outcome with an independent calculation. Check that unrelated cases still pass and document any new boundary assumptions.

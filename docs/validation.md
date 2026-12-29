# Validation record

## Workbench verification

On Windows 11 with Python 3.13.14, 22 test methods passed. These include evidence corruption, cancellation during a dropout, quarantine decisions, an 80-ticket queue, HTTP origin checks, a simulated register bank and ROS outcome mapping. The register bank and outcome tests do not execute a PLC runtime or ROS middleware.

PyModbus 3.11.4 matched all 20 reference traces with a planned disconnect after tick 2 and a 2 ms server delay per tick. The browser check exercised a defective controller, a recovery, a denied retry, operator confirmation, stepping and the 20-case batch in Chrome. The screenshot and WebM were captured from that local application.

## Original baseline

Local measurements on 29 December 2026, Windows 11, Python 3.13.14. The benchmark compares complete logical traces against one in-memory reference per scenario. It excludes report creation and includes connection setup for each TCP scenario.

| Command | Observed result |
| --- | --- |
| python -m unittest discover -s tests -v | 12 tests passed including 100 dropout seeds and 4 injected defects |
| python -m amrtest run --tcp | 20 of 20 policies passed |
| python -m amrtest run --suite examples/boundary.json --tcp | 3 of 3 passed |
| python -m amrtest benchmark --runs 100 | 2,000 traces matched, median 20-case suite 1.00 ms |
| python -m amrtest benchmark --tcp --runs 10 | 200 traces matched, median 20-case suite 216.52 ms |
| python -m amrtest.fleet | First five tickets completed at 300 simulated ms and second five at 700 ms |

The loopback suite replayed with identical observations. The defective missing-receipt trace reproduced its failure at 300 ms. The separately written PowerShell client returned DELIVER for normal and RECOVER for lost_receipt. This verifies two client implementations against the same fixture, not third-party conformance.

Simulated time is unrelated to execution speed. Do not interpret these timings as physical latency or warehouse capacity. Check [hosted CI](https://github.com/mechdrive/amr-integration-testbench/actions) for Linux, Docker, C++ and Python 3.11 results.

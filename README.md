# AMR Integration Testbench

**Can a mobile robot prove it picked up a load before it marks the job delivered?**

A conveyor moves a tote. The completion sensor turns on. The receipt for the current job never arrives. Trusting the sensor can record a false success. Retrying can repeat a transfer that has already happened.

This testbench helps robotics integrators catch those decisions before commissioning a station. A simulated conveyor, controller and independent behaviour checks run on one clock. Use the reference controller or connect your own through a loopback Modbus TCP interface.

[Failure investigation](docs/engineering.md) · [Controller interface](docs/protocol.md) · [Measured results](docs/validation.md) · [Scenario definitions](scenarios/suite.json)

## Try the transfer lab

Run from the project root with Python 3.11 or newer.

~~~sh
python -m amrtest.dashboard
~~~

Open [the local dashboard](http://127.0.0.1:8765/). Choose **Lost receipt**, set the controller to **Ignore missing receipt**, and run the scenario. The red FAIL below is an intentional fault caught by the checker. Switch back to **Reference policy** to see the reservation retained at timeout. Try **Reset & retry** and then **Confirm load**. The simulator rejects a second move when the first one already happened.

![Testbench catches an unverified pickup at 300 ms with the receipt register still zero](docs/dashboard.png)

[Watch the recorded experiment](docs/demo.webm) · [Dashboard and adapter guide](docs/workbench.md)

Playback follows recorded samples. The animated drawing is a schematic, not a physics simulation. The default dashboard uses local Modbus TCP. No Python packages are required for the dashboard or the core CLI.

## One failure in three steps

Observed with the deliberately defective controller in the missing-receipt experiment.

| Time | Station evidence | Decision | Verdict |
| --- | --- | --- | --- |
| 0 ms | Docked, ready, sensor clear | Reserve station | Valid |
| 100 ms | ACK for ticket 1 | Start transfer | Valid |
| 300 ms | Sensor high, load moved, receipt 0 | Mark delivered | **Fail. No receipt for ticket 1** |

The reference controller waits. At 800 ms it requests recovery and retains the reservation. DELIVER means confirming this station pickup, not arrival at a downstream destination.

## Reproduce it

Use the same project directory. The command-line experiments below use only the Python standard library.

~~~sh
python -m amrtest run --tcp --out runs/good
python -m amrtest replay runs/good/trace.json
python -m amrtest run --tcp --case lost_receipt --bug blind_success --out runs/bad
~~~

The last command **intentionally exits 1**. Open `runs/bad/report.html` in a browser. Compare the orange receipt cell at 300 ms with the same case in the good report. Omit `--out` for a new timestamped directory each time.

Download or open the included [failure report](docs/failure.html) and [passing suite](docs/verified.html) locally. GitHub's file viewer displays HTML source.

## What can this catch?

| Integration problem | Case | Required behaviour |
| --- | --- | --- |
| Old acknowledgement starts a new job | stale_ack | Match the ticket before starting |
| Duplicate command after retry | duplicate | Start only once |
| Link disappears during motion | transient_loss, offline | Verify evidence before the deadline or recover |
| Two robots compete for one station | contested | Preserve exclusive ownership |
| Sensor and receipt disagree | lost_receipt, stuck_low | Reject incomplete evidence |
| Receipt arrives exactly at timeout | [Boundary suite](examples/boundary.json) | Accept 700 ms, reject 800 ms |

## Architecture

~~~mermaid
flowchart LR
    A[Scenario and clock] --> B[Station and load model]
    B -->|Signals| C{Adapter}
    C --> D[Python controller]
    C -->|Modbus TCP| E[External controller]
    D -->|Command| B
    E -->|Command| B
    B --> F[Trace including physical outcome]
    F --> G[Policy checks]
    G --> H[HTML timeline, JSON and JUnit XML]
~~~

Each run samples 11 ticks from 0 to 1,000 ms. Time advances on each command, including WAIT. Only the checker sees the internal movement count.

## Further experiments

~~~sh
python -m amrtest run --suite examples/boundary.json
python -m amrtest.fleet
python -m unittest discover -s tests -v
python -m amrtest benchmark --runs 100
python -m amrtest benchmark --tcp --runs 10
~~~

The default fleet exercise queues ten tickets at five stations. Try `python -m amrtest.fleet --stations 8 --depth 10` for 80 tickets. It tests FIFO reservation reuse without modelling travel.

## Scope

This synthetic fixture tests one explicit pickup policy. The optional ROS 2 and soft-PLC examples require separate runtimes. The tests do not certify protocol conformance or validate physical safety. Recovery ends the original decision trace. Operator actions are separate, simulated follow-ups.

[Contributing](CONTRIBUTING.md) · [Security scope](SECURITY.md) · [Release notes](CHANGELOG.md)

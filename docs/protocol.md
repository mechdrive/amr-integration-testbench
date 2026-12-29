# Connect your controller

Open two terminals in the repository root. Start the fixture first.

~~~sh
python -m amrtest serve --case lost_receipt --out runs/external
~~~

Run the separate .NET example from Windows PowerShell.

~~~powershell
.\examples\controller.ps1
~~~

Expect terminal code 4 and a passing report. Repeat with normal and a new output directory for code 3. The fixture accepts one local connection within 30 seconds. Socket inactivity timeout is five seconds. Each tick allows up to 32 requests including its final write.

## Modbus TCP contract

127.0.0.1 port 15020, unit 1, protocol 0. All offsets are zero-based. Values are unsigned big-endian 16-bit words. Transaction IDs are echoed. This register layout is specific to this project.

For each tick from 0 to 10 read 11 holding registers at offset 0 with function 03. Write the observed tick and command number as two registers at offset 100 with function 16. A valid write advances the simulation 100 ms. Send WAIT on every remaining tick after a terminal command.

| Offset | Meaning |
| --- | --- |
| 0 | Tick |
| 1 | Current ticket |
| 2, 3 | Docked, ready |
| 4 | Acknowledged ticket, 0 absent |
| 5 | Transfer sensor |
| 6 | Receipt ticket, 0 absent |
| 7 | Signal availability, 0 masks other station inputs |
| 8, 9, 10 | Trip, cancellation, retry |
| 100, 101 | Expected tick, command |

| Code | Command | Effect |
| --- | --- | --- |
| 0 | WAIT | Advance without action |
| 1 | REQUEST | Attempt reservation |
| 2 | START | Request a move |
| 3 | DELIVER | Record pickup and release |
| 4 | RECOVER | End decisions and retain the reservation |
| 5 | CANCEL | Cancel before start and release |

Unsupported functions return exception 01, unmapped offsets 02 and invalid arguments 03. Malformed transport headers close the connection. A successful write confirms receipt of a command. The checker evaluates its correctness after execution.

## Artifacts

- report.html contains expandable events and sample tables. It needs no web server.
- trace.json contains schema 1, mode, defect, inputs, observations and failures. before and owner identify reservations before and after the command. moves is internal ground truth. rival marks a contention attempt.
- junit.xml contains one test case per scenario with failure details.
- `python -m amrtest check runs/external/trace.json` checks recorded observations without rerunning the external controller.
- `python -m amrtest replay runs/good/trace.json` reruns built-in logic in memory and compares observations and verdicts. Use check for external traces.

Exit 0 means pass, 1 means a policy violation, 2 means input, transport or replay error. Replaying an intentionally defective controller returns 1 when its original failure reproduces.

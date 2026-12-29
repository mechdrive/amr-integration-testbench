# Why test a handoff across components?

## The integration gap

A developer can unit-test a register parser, verify a sensor and still miss a false success in the mission controller. Which job owned the signal? Did a retry trigger another start? Was the station reassigned while the load was unaccounted for?

[Open-RMF issue 330](https://github.com/open-rmf/rmf_demos/issues/330) reports task execution continuing after a failed dispenser interaction. Its discussion explains why recovery depends on the integration policy. [Upstream phase tests](https://github.com/open-rmf/rmf_ros2/blob/main/rmf_fleet_adapter/test/phases/test_DispenseItem.cpp) already cover several message outcomes. [DispenserResult](https://github.com/open-rmf/rmf_internal_msgs/blob/main/rmf_dispenser_msgs/msg/DispenserResult.msg) includes a request ID and status.

Our narrower experiment tests a fictional pickup policy with integer tickets and physical ground truth. It neither reproduces nor patches that issue. Unlike a [general Modbus simulator](https://pymodbus.readthedocs.io/en/stable/source/simulator/simulator.html), the test evaluates a sequence of decisions even when every protocol response is valid.

## Example policy

~~~mermaid
stateDiagram-v2
    [*] --> Waiting
    Waiting --> Reserved: docked and ready with sensor clear
    Reserved --> Moving: current ticket acknowledged
    Reserved --> Cancelled: pre-start cancellation
    Moving --> Delivered: sensor and receipt before deadline
    Waiting --> Recovery: inconsistent sensor or deadline
    Reserved --> Recovery: refusal or deadline
    Moving --> Recovery: trip or deadline
~~~

1. Reserve while docked and ready with a clear sensor. Require a matching ACK before motion.
2. Two ticks after START, the plant records one move unless jammed. It suppresses repeated starts. The checker still flags duplicate commands.
3. Neither the sensor nor a receipt alone proves a pickup. Match both before tick 8. The 800 ms deadline is an experimental constant.
4. Delivery and pre-start cancellation release the station. Recovery preserves any existing reservation until reconciliation, which is outside the test.
5. Continue observing for two ticks beyond the deadline. Motion already started may finish even after a trip.

## Demonstrate detection

Use `python -m amrtest run --case FAULT --bug BUG`. Each example should exit 1. Remove the bug option to compare the reference controller.

| FAULT | BUG | Violation |
| --- | --- | --- |
| lost_receipt | blind_success | Delivery without matching evidence |
| stale_ack | accept_stale | Start with an unrelated ACK |
| duplicate | repeat | Duplicate start |
| jam | ignore_timeout | Missed deadline |

## Write a case

Copy [the boundary suite](../examples/boundary.json) and use `python -m amrtest run --suite path/to/file.json`. Each object requires a name, a fault from [the suite](../scenarios/suite.json), an unsigned 32-bit seed and an expected DELIVER, RECOVER or CANCEL.

Optional ack_tick is absolute. move_ticks is relative to START. Both accept integers 1 through 10. drops lists unavailable ticks from 0 to 10. The intermittent preset also selects two distinct ticks from 1 to 6 using the seed.

Change drops from [7] to [6] in the second boundary case. The receipt becomes visible before the deadline. The old RECOVER expectation should now fail.

## Model limits

- Docking and alarms are discrete inputs. Robot and PLC restart presets share a latched trip signal. They do not restart processes.
- Link loss masks evidence while the test socket stays open. Physical movement can continue. Reconnection and heartbeat timing require separate tests.
- The checker shares a clock convention with the simulator. Deliberate defects expose selected blind spots, without proving exhaustive coverage.
- Fixed fleet queues do not establish route feasibility, arbitrary scheduling fairness or warehouse throughput.

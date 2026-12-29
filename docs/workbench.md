# Using the workbench

## Trace a missing receipt

Run `python -m amrtest.dashboard` from the repository root. Open http://127.0.0.1:8765/ on the same machine. Ctrl+C stops the server. The browser keeps the current experiment in memory.

1. Run the lost receipt preset with the reference policy. Move the slider to 300 ms. Physical movement is one and the receipt register is zero.
2. At 800 ms the controller requests RECOVER. The station keeps its reservation. The test passes because this is the predefined outcome.
3. Try a reset and retry. The operator model blocks it because the load already moved. Confirming the load simulates an inspection that reconciles the reservation without starting again.
4. Select jam and run again. This time no load moved. Reset and retry creates a fresh ticket in a new, healthy simulation. If a move could still be pending, the retry stays blocked.
5. Choose lost receipt and the defective controller that ignores the receipt. The failure occurs at 300 ms. The operator panel is intentionally disabled when the policy itself failed.

Run scenario applies all editor changes to a new simulation. Play, pause, reset and step only change the playback position. Editing while replaying does not change recorded evidence. The station diagram and registers follow the selected tick. Session counts cover single runs since page load. Batch runs use the selected controller and transport with the 20 original presets. The mean uses only terminal decisions and simulated time.

Save case downloads a one-case JSON suite for the CLI. Trace JSON includes the original trace and any operator follow-up. Replay verifies the original trace only. Signals CSV contains the original sample table. Print uses browser print facilities. Record WebM captures a silent schematic in compatible browsers. Keep the tab active and avoid moving the slider during recording.

## Independent Modbus client

Optional dependency in a separate environment. Use the matching environment interpreter for both commands.

~~~sh
python -m pip install --no-deps -r requirements-interop.txt
python -m amrtest.interoperability --cut 2 --delay-ms 2
~~~

The Python Modbus client and the station exchange 11 scans. After the indicated acknowledged write both sides close the socket. The next connection must resume at the correct tick with the same controller and station state. Use -1 to disable reconnection or 0 through 9 to move it. Delay is a wall-clock pause before each scan. Scenario drops mask selected input samples. Neither test drops IP packets, replays an unacknowledged write or emulates Wi-Fi roaming.

## C++17 controller

On a development machine with a C++17 compiler, run from the repository root.

~~~sh
g++ -std=c++17 -Wall -Wextra -Werror examples/controller.cpp -o /tmp/amr-controller
python -m amrtest.scan --native /tmp/amr-controller
~~~

The adapter starts one process per case, sends the 11 input words as a space-separated line and reads a single decimal command per scan. It uses standard streams, not a network client. The PowerShell example instead uses raw TCP as described in [the protocol](protocol.md).

## Optional runtime examples

**Structured Text.** The example in [transfer.st](../examples/transfer.st) requires a dedicated isolated test runtime. Map R to holding registers 0 through 13 starting at zero and expose only the synthetic slave on loopback port 15021, unit 1. Use atomic block updates for inputs. Registers 0–10 contain the standard snapshot. Register 11 is the request sequence. Zero resets the program. The response contains command and acknowledged sequence at 12–13. With the optional PyModbus environment use `python -m amrtest.scan --synthetic-plc`. It writes inputs and waits for the sequence to match. The included register-bank test double is not proof of runtime-specific mapping.

**ROS 2 and Open-RMF messages.** In an isolated local ROS 2 environment with rclpy, std_msgs and rmf_dispenser_msgs, run `python -m amrtest.ros_bridge --ros-args -p scenario:=lost_receipt`. Use the same isolated ROS domain in each terminal. Observe /amrtest/dispenser_results and /amrtest/trace before sending the request below.

~~~sh
ros2 topic pub --once /amrtest/dispenser_requests rmf_dispenser_msgs/msg/DispenserRequest "{target_guid: synthetic_bay, request_guid: pickup_01}"
~~~

The bridge translates a matching request into one synthetic scenario and returns SUCCESS only after delivery. A repeated request ID returns the cached result within a process. It ignores the requested item list and does not implement dispenser discovery, queue state, full task cancellation or fleet navigation. Both runtime examples need validation in their target environments.

## Reproduce the verification

- `python -m unittest discover -s tests -v` runs the standard library tests.
- `docker compose run --rm verify` runs the core tests in a container with an isolated network namespace. Loopback remains available.
- `python -m tools.browser_check --chrome /path/to/chrome` uses an existing Chrome or Chromium executable with a temporary profile. Add --capture to refresh docs/dashboard.png and docs/demo.webm in a browser that supports WebM.

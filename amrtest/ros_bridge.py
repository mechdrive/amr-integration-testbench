"""Local ROS 2 demonstrator. Only synthetic, namespaced messages."""
import json
import os

from .__main__ import DEFAULT, load
from .engine import check, simulate


def evaluate(case):
    rows = simulate(case)
    if check(case, rows):
        raise ValueError("Policy check failed")
    return rows, any(r["command"] == "DELIVER" for r in rows)


def main():
    os.environ["ROS_LOCALHOST_ONLY"] = "1"
    os.environ["ROS_AUTOMATIC_DISCOVERY_RANGE"] = "LOCALHOST"
    import rclpy
    from rmf_dispenser_msgs.msg import DispenserRequest, DispenserResult
    from std_msgs.msg import String
    rclpy.init()
    node = rclpy.create_node("pickup_fixture", namespace="/amrtest")
    cases = {c["fault"]: c for c in load(DEFAULT)}
    trace = node.create_publisher(String, "trace", 10)
    results = node.create_publisher(DispenserResult, "dispenser_results", 10)
    seen = {}

    def request(msg):
        if msg.target_guid != "synthetic_bay" or not msg.request_guid:
            return
        fault = node.get_parameter("scenario").value
        if fault not in cases:
            node.get_logger().error("Unknown scenario")
            return
        if msg.request_guid not in seen:
            rows, success = evaluate(cases[fault])
            trace.publish(String(data=json.dumps({"request": msg.request_guid, "rows": rows})))
            seen[msg.request_guid] = success
        out = DispenserResult()
        out.request_guid = msg.request_guid
        out.source_guid = msg.target_guid
        out.time = node.get_clock().now().to_msg()
        out.status = out.SUCCESS if seen[msg.request_guid] else out.FAILED
        results.publish(out)

    node.declare_parameter("scenario", "normal")
    node.create_subscription(DispenserRequest, "dispenser_requests", request, 10)
    try:
        rclpy.spin(node)
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()

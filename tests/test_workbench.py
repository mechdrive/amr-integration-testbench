import json
import threading
import unittest
import urllib.error
import urllib.request
from types import SimpleNamespace

from amrtest.__main__ import DEFAULT, load
from amrtest.dashboard import Dashboard, experiment, ThreadingHTTPServer, HOST
from amrtest.engine import Controller, Signals, COMMANDS, check, simulate
from amrtest.fleet import exercise
from amrtest.recovery import reconcile
from amrtest.ros_bridge import evaluate
from amrtest.scan import soft_plc

CASES = {c["fault"]: c for c in load(DEFAULT)}


class MemoryPLC:
    def write_registers(self, start, words, device_id):
        assert (start, device_id) == (0, 1)
        self.seq = words[11]
        if not self.seq:
            self.control = Controller()
            self.action = 0
        else:
            self.action = COMMANDS.index(self.control.step(words[0], Signals(*words[1:11])))
        return SimpleNamespace(isError=lambda: False)

    def read_holding_registers(self, start, count, device_id):
        assert (start, count, device_id) == (12, 2, 1)
        return SimpleNamespace(isError=lambda: False, registers=[self.action, self.seq])


class Workbench(unittest.TestCase):
    def test_soft_plc_register_contract(self):
        client = MemoryPLC()
        for case in CASES.values():
            self.assertEqual(soft_plc(case, client), simulate(case))

    def test_ros_outcome_mapping(self):
        for case in CASES.values():
            self.assertEqual(evaluate(case)[1], case["expect"] == "DELIVER")

    def test_held_cancellation(self):
        case = dict(CASES["cancel"], drops=[1, 2])
        rows = simulate(case)
        self.assertEqual(rows[3]["command"], "CANCEL")
        self.assertFalse(check(case, rows))

    def test_reject_corruption(self):
        case = CASES["normal"]
        for field in ("sensor", "ack", "moves", "owner", "rival"):
            rows = simulate(case)
            rows[3][field] ^= 1
            self.assertTrue(check(case, rows))
        for bad in (False, None, -1, 2, "0"):
            rows = simulate(case)
            rows[3]["sensor"] = bad
            with self.assertRaises(ValueError):
                check(case, rows)

    def test_recovery_requires_evidence(self):
        case = CASES["lost_receipt"]
        rows = simulate(case)
        self.assertEqual(reconcile(case, rows, "retry")["status"], "Blocked")
        self.assertEqual(reconcile(case, rows, "confirm")["status"], "Reconciled")
        self.assertEqual(reconcile(case, simulate(case, "blind_success"), "confirm")["status"], "Unavailable")

    def test_retry_new_ticket(self):
        case = CASES["jam"]
        result = reconcile(case, simulate(case), "retry")
        self.assertEqual(result["retry"][-1]["ticket"], 2)
        self.assertEqual(result["retry"][-1]["moves"], 1)

    def test_no_retry_if_move_still_pending(self):
        case = dict(CASES["normal"], move_ticks=10, expect="RECOVER")
        self.assertEqual(reconcile(case, simulate(case), "retry")["status"], "Blocked")

    def test_queue(self):
        self.assertEqual(len(exercise(8, 10)), 80)
        self.assertEqual(exercise(1, 3)[-1], (1100, 1, 3))
        with self.assertRaises(ValueError):
            exercise(0, 1)

    def test_input_guards(self):
        for data in ({"case": []}, {"case": dict(CASES["jam"], name="a\x00b")},
                     {"case": CASES["normal"], "mode": "remote"}):
            with self.assertRaises(ValueError):
                experiment(data)

    def test_http(self):
        with ThreadingHTTPServer((HOST, 0), Dashboard) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                url = f"http://{HOST}:{server.server_port}/run"
                def request(data, origin=url[:-4]):
                    return urllib.request.urlopen(urllib.request.Request(url, data=json.dumps(data).encode(),
                        headers={"Content-Type": "application/json", "Origin": origin}), timeout=3)
                with request({"case": CASES["normal"], "mode": "loopback"}) as res:
                    self.assertFalse(json.load(res)["results"][0]["failures"])
                with self.assertRaises(urllib.error.HTTPError) as bad:
                    request({})
                self.assertEqual(bad.exception.code, 400)
                with self.assertRaises(urllib.error.HTTPError) as cross:
                    request({}, "https://example.org")
                self.assertEqual(cross.exception.code, 403)
            finally:
                server.shutdown()
                thread.join()

import json
import socket
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from amrtest import engine, wire
from amrtest.__main__ import DEFAULT, load
from amrtest.fleet import exercise
from amrtest.report import write, result

CASES = {c["fault"]: c for c in load(DEFAULT)}


class BenchTests(unittest.TestCase):
    def test_all_policies(self):
        self.assertEqual(set(CASES), engine.FAULTS)
        for key, case in CASES.items():
            with self.subTest(key=key):
                rows = engine.simulate(case)
                self.assertEqual(engine.check(case, rows), [])
                self.assertEqual(rows, engine.simulate(case))

    def test_tcp_equivalence(self):
        for key, case in CASES.items():
            with self.subTest(key=key):
                self.assertEqual(wire.loopback(case), engine.simulate(case))

    def test_mutants(self):
        for fault, bug, reason in [
            ("stale_ack", "accept_stale", "stale ACK"),
            ("lost_receipt", "blind_success", "matching evidence"),
            ("duplicate", "repeat", "duplicate start"),
            ("jam", "ignore_timeout", "deadline missed"),
        ]:
            case = CASES[fault]
            with self.subTest(bug=bug):
                errors = engine.check(case, wire.loopback(case, bug))
                self.assertIn(reason, errors[0])

    def test_dropout_seeds(self):
        for seed in range(100):
            case = dict(CASES["intermittent"], seed=seed)
            rows = engine.simulate(case)
            self.assertEqual(engine.check(case, rows), [])
            self.assertEqual(sum(not r["online"] for r in rows), 2)

    def test_quarantine(self):
        case = CASES["lost_receipt"]
        rows = engine.simulate(case)
        self.assertEqual(rows[-1]["moves"], 1)
        self.assertEqual(rows[-1]["owner"], 1)
        rows[-1]["owner"] = 0
        self.assertIn("quarantine", engine.check(case, rows)[0])

    def test_premature_recovery(self):
        case = CASES["jam"]
        rows = engine.simulate(case)
        rows[2]["command"] = "RECOVER"
        self.assertIn("premature", engine.check(case, rows)[0])

    def test_fleet(self):
        self.assertEqual(exercise(), [(300, i, i) for i in range(1, 6)] +
                         [(700, i, i+5) for i in range(1, 6)])

    def test_invalid_suite(self):
        for patch in (dict(seed=-1), dict(expect="DONE"), dict(fault="bad"), dict(host="x")):
            with self.assertRaises(ValueError):
                engine.validate(dict(CASES["normal"], **patch))

    def test_wire_exceptions(self):
        a, b = socket.socketpair()
        with a, b:
            a.settimeout(2)
            b.settimeout(2)
            for tx, request in enumerate(["0600000001", "03000b0001", "0300000000",
                                          "10006400020400010001", "10006400020400000001"]):
                wire.send(a, tx, bytes.fromhex(request))
            call = wire.station_adapter(b)
            self.assertEqual(call(0, engine.Station(CASES["normal"], 1).sample(0), None), "REQUEST")
            for tx, expected in enumerate(["8601", "8302", "8303", "9003", "1000640002"]):
                self.assertEqual(wire.receive(a), (tx, bytes.fromhex(expected)))

    def test_invalid_header(self):
        a, b = socket.socketpair()
        with a, b:
            a.sendall(bytes.fromhex("00000001000201"))
            with self.assertRaises(ValueError):
                wire.receive(b)

    def test_report_and_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)/"report"
            case = dict(CASES["normal"], name="<script>test</script>")
            results = [result(case, engine.simulate(case))]
            write(folder, results, "memory", "none")
            with self.assertRaises(FileExistsError):
                write(folder, results, "memory", "none")
            self.assertNotIn("<script>", (folder/"report.html").read_text(encoding="utf8"))
            self.assertEqual(ET.parse(folder/"junit.xml").getroot().get("failures"), "0")
            path = folder/"trace.json"
            cmd = [sys.executable, "-B", "-m", "amrtest", "replay", str(path)]
            self.assertEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
            data = load(path)
            data["results"][0]["rows"][0]["ready"] = 0
            path.write_text(json.dumps(data), encoding="utf8")
            self.assertEqual(subprocess.run(cmd, capture_output=True).returncode, 2)

    def test_cli_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)/"bad"
            cmd = [sys.executable, "-B", "-m", "amrtest", "run", "--case", "lost_receipt",
                   "--bug", "blind_success", "--out", str(target)]
            run = subprocess.run(cmd, capture_output=True)
            self.assertEqual(run.returncode, 1)
            self.assertEqual(ET.parse(target/"junit.xml").getroot().get("failures"), "1")

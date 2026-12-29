"""Scan an external controller over pipes or an isolated soft PLC over PyModbus."""
import argparse
import subprocess
import time
from dataclasses import astuple

from .__main__ import load, DEFAULT
from .engine import COMMANDS, simulate, check


def command(code):
    if code not in range(len(COMMANDS)):
        raise ValueError("Invalid controller output")
    return COMMANDS[code]


def native(case, executable):
    with subprocess.Popen([executable], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as proc:
        def step(tick, signals, _):
            print(tick, *astuple(signals), file=proc.stdin, flush=True)
            return command(int(proc.stdout.readline()))
        try:
            rows = simulate(case, adapter=step)
            if proc.wait(timeout=3):
                raise RuntimeError("Controller failed")
            return rows
        finally:
            if proc.poll() is None:
                proc.kill()


def soft_plc(case, client):
    """For a dedicated test runtime only. Exchange sequence last to reject stale outputs."""
    def step(tick, signals, _):
        seq = tick + 1
        sent = client.write_registers(0, [tick, *astuple(signals), seq], device_id=1)
        if sent.isError():
            raise ConnectionError("PLC input write rejected")
        end = time.monotonic() + 2
        while time.monotonic() < end:
            reply = client.read_holding_registers(12, count=2, device_id=1)
            if not reply.isError() and reply.registers[1] == seq:
                return command(reply.registers[0])
            time.sleep(0.01)
        raise TimeoutError("PLC scan did not acknowledge sequence")
    reset = client.write_registers(0, [0]*12, device_id=1)
    if reset.isError():
        raise ConnectionError("Reset failed")
    for _ in range(100):
        out = client.read_holding_registers(12, count=2, device_id=1)
        if not out.isError() and out.registers == [0, 0]:
            break
        time.sleep(0.01)
    else:
        raise TimeoutError("PLC reset not acknowledged")
    return simulate(case, adapter=step)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    group = cli.add_mutually_exclusive_group(required=True)
    group.add_argument("--native")
    group.add_argument("--synthetic-plc", action="store_true")
    args = cli.parse_args()
    client = None
    if args.synthetic_plc:
        from pymodbus.client import ModbusTcpClient
        client = ModbusTcpClient("127.0.0.1", port=15021, timeout=2, retries=0)
        if not client.connect():
            raise ConnectionError("Start the isolated PLC fixture on loopback port 15021")
    try:
        cases = load(DEFAULT)
        for case in cases:
            rows = soft_plc(case, client) if client else native(case, args.native)
            failures = check(case, rows)
            if failures:
                raise RuntimeError((case["name"], failures))
        print(len(cases), "external scan scenarios passed")
    finally:
        if client:
            client.close()

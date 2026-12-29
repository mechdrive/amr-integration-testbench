"""Exercise the fixture using the optional third-party Modbus stack."""
import argparse
import time
from concurrent.futures import ThreadPoolExecutor

from pymodbus.client import ModbusTcpClient

from .__main__ import DEFAULT, load
from .engine import COMMANDS, Controller, Signals, check, simulate
from .wire import HOST, listener, station_adapter


class Session:
    """Keep the simulation clock across a controlled loopback disconnect."""

    def __init__(self, server, cut, delay_ms):
        self.server = server
        self.cut = cut
        self.delay_ms = delay_ms
        self.sock = None
        self.connections = 0

    def step(self, tick, signals, controller):
        if self.sock is None:
            self.sock = self.server.accept()[0]
            self.sock.settimeout(4)
            self.connections += 1
        time.sleep(self.delay_ms / 1000)
        command = station_adapter(self.sock)(tick, signals, controller)
        if tick == self.cut:
            self.sock.close()
            self.sock = None
        return command

    def run(self, case):
        try:
            return simulate(case, adapter=self.step)
        finally:
            if self.sock:
                self.sock.close()


def exercise(case, cut=2, delay_ms=0):
    if cut not in range(-1, 10) or not 0 <= delay_ms <= 250:
        raise ValueError("cut must be -1..9 and delay 0..250 ms")
    with listener(0) as server, ThreadPoolExecutor(1) as pool:
        server.settimeout(4)
        session = Session(server, cut, delay_ms)
        future = pool.submit(session.run, case)
        client = ModbusTcpClient(HOST, port=server.getsockname()[1], timeout=2, retries=0)
        control = Controller()
        try:
            for tick in range(11):
                if tick in (0, cut + 1) and not client.connect():
                    raise ConnectionError("Cannot open fixture")
                reply = client.read_holding_registers(0, count=11, device_id=1)
                if reply.isError() or reply.registers[0] != tick:
                    raise ValueError("Unexpected tick after connection")
                cmd = control.step(tick, Signals(*reply.registers[1:]))
                reply = client.write_registers(100, [tick, COMMANDS.index(cmd)], device_id=1)
                if reply.isError():
                    raise ValueError("Rejected command")
                if tick == cut:
                    client.close()
        finally:
            client.close()
        rows = future.result()
        if session.connections != 1 + int(cut >= 0) or rows != simulate(case) or check(case, rows):
            raise RuntimeError(case["name"])
        return rows


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--cut", type=int, default=2)
    cli.add_argument("--delay-ms", type=int, default=0)
    args = cli.parse_args()
    suite = load(DEFAULT)
    for case in suite:
        exercise(case, args.cut, args.delay_ms)
    print(len(suite), "PyModbus traces verified; cut after tick", args.cut, "delay ms", args.delay_ms)

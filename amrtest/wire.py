"""Loopback-only, lockstep Modbus TCP test fixture."""
import socket
import struct
from concurrent.futures import ThreadPoolExecutor
from dataclasses import astuple

from .engine import COMMANDS, Signals, simulate

HOST = "127.0.0.1"


def read_exact(sock, n):
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("Peer closed early")
        buf.extend(chunk)
    return bytes(buf)


def receive(sock):
    tx, proto, size, unit = struct.unpack(">HHHB", read_exact(sock, 7))
    if proto or unit != 1 or not 2 <= size <= 254:
        raise ValueError("Bad MBAP header")
    return tx, read_exact(sock, size - 1)


def send(sock, tx, pdu):
    sock.sendall(struct.pack(">HHHB", tx, 0, len(pdu) + 1, 1) + pdu)


def station_adapter(sock):
    def step(tick, s, _controller):
        words = (tick,) + astuple(s)
        for _ in range(32):
            tx, pdu = receive(sock)
            fn = pdu[0]
            response = bytes([fn | 128, 3])
            if fn == 3 and len(pdu) == 5:
                start, count = struct.unpack(">HH", pdu[1:])
                if 0 < count <= 125:
                    response = b"\x83\x02"
                    if start + count <= len(words):
                        response = bytes([3, 2 * count]) + struct.pack(
                            f">{count}H", *words[start:start + count])
            elif fn == 16 and len(pdu) == 10:
                addr, count, length, index, action = struct.unpack(">HHBHH", pdu[1:])
                if addr != 100:
                    response = b"\x90\x02"
                elif (count, length, index) == (2, 4, tick) and action < len(COMMANDS):
                    send(sock, tx, pdu[:5])
                    return COMMANDS[action]
            elif fn not in (3, 16):
                response = bytes([fn | 128, 1])
            send(sock, tx, response)
        raise ValueError("Too many requests without a command")
    return step


def listener(port):
    sock = socket.socket()
    try:
        sock.bind((HOST, port))
        sock.listen(1)
        sock.settimeout(30)
        return sock
    except Exception:
        sock.close()
        raise


def serve(server, case):
    with server.accept()[0] as sock:
        sock.settimeout(5)
        return simulate(case, adapter=station_adapter(sock))


def loopback(case, bug="none"):
    from .engine import Controller
    controller = Controller(bug)
    with listener(0) as server, ThreadPoolExecutor(1) as pool:
        future = pool.submit(serve, server, case)
        with socket.create_connection(server.getsockname(), timeout=5) as sock:
            for i in range(11):
                send(sock, 2*i, bytes.fromhex("030000000b"))
                tx, data = receive(sock)
                if tx != 2*i or data[:2] != b"\x03\x16":
                    raise ValueError("Read failed")
                tick, *values = struct.unpack(">11H", data[2:])
                if tick != i:
                    raise ValueError("Out of sync")
                action = COMMANDS.index(controller.step(tick, Signals(*values)))
                write = struct.pack(">BHHBHH", 16, 100, 2, 4, tick, action)
                send(sock, tx+1, write)
                if receive(sock) != (tx+1, write[:5]):
                    raise ValueError("Write failed")
        return future.result()

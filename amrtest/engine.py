"""Discrete-time plant, controller and independent trace checks."""
from dataclasses import dataclass, asdict
from random import Random

FAULTS = set("""normal no_dock stuck_high stuck_low jam plc_restart robot_restart
offline transient_loss stale_ack late_ack duplicate lost_receipt cancel
contested unexpected_load refused delayed_ack intermittent lost_dock""".split())
BUGS = {"none", "ignore_timeout", "blind_success", "repeat", "accept_stale"}
COMMANDS = ("WAIT", "REQUEST", "START", "DELIVER", "RECOVER", "CANCEL")
END = {"DELIVER", "RECOVER", "CANCEL"}
DEADLINE = 8


def validate(case):
    if not isinstance(case, dict):
        raise ValueError("Scenario must be an object")
    if set(case) - {"drops", "ack_tick", "move_ticks"} != {"name", "fault", "expect", "seed"}:
        raise ValueError("Expected name, fault, expect, seed")
    if (not isinstance(case["name"], str) or not case["name"].strip() or
            len(case["name"]) > 160 or not case["name"].isprintable()):
        raise ValueError("Missing scenario name")
    if not all(isinstance(case[k], str) for k in ("fault", "expect")) or case["fault"] not in FAULTS or case["expect"] not in END:
        raise ValueError("Unknown fault or terminal outcome")
    if type(case["seed"]) is not int or not 0 <= case["seed"] < 2**32:
        raise ValueError("Seed must be an unsigned 32-bit integer")
    for key in ("ack_tick", "move_ticks"):
        if key in case and (type(case[key]) is not int or not 1 <= case[key] <= 10):
            raise ValueError(f"{key} must be 1..10")
    if "drops" in case and (not isinstance(case["drops"], list) or
            any(type(t) is not int or not 0 <= t <= 10 for t in case["drops"])):
        raise ValueError("drops must be a list of ticks from 0 to 10")


@dataclass
class Signals:
    ticket: int
    dock: int
    ready: int
    ack: int
    sensor: int
    receipt: int
    online: int
    trip: int
    cancel: int
    retry: int


class Station:
    def __init__(self, case, ticket):
        self.ticket = ticket
        self.fault = case["fault"]
        self.started = None
        self.owner = 0
        self.moves = 0
        self.drops = Random(case["seed"]).sample(range(1, 7), 2)
        self.extra_drops = case.get("drops", [])
        self.move_ticks = case.get("move_ticks", 2)
        self.ack_at = case.get("ack_tick", {"late_ack": 9, "delayed_ack": 4}.get(self.fault, 1))

    def sample(self, t):
        f = self.fault
        due = self.started is not None and t >= self.started + self.move_ticks
        if due and f != "jam":
            self.moves = 1
        offline = ((f == "offline" and t >= 3) or
                   (f == "transient_loss" and t in (3, 4)) or
                   (f == "intermittent" and t in self.drops))
        ack = self.owner if t >= self.ack_at else 0
        if ack and f == "stale_ack":
            ack = self.ticket + 1
        high = f == "stuck_high" or (self.moves and f != "stuck_low")
        trip = ((f in ("plc_restart", "robot_restart", "unexpected_load") and t >= 3)
                or (f == "refused" and t >= 1))
        if offline or t in self.extra_drops:
            return Signals(self.ticket, 0, 0, 0, 0, 0, 0, 0, 0, 0)
        return Signals(self.ticket, int(f != "no_dock" and not (f == "lost_dock" and t >= 3)),
                       int(f != "unexpected_load" or t < 3), ack, int(high),
                       self.ticket if self.moves and f != "lost_receipt" else 0,
                       1, int(trip), int(f == "cancel" and t >= 1),
                       int(f == "duplicate" and t == 3))

    def apply_request(self, ticket):
        if not self.owner:
            self.owner = ticket
        return self.owner == ticket

    def apply(self, cmd, t):
        if cmd == "REQUEST":
            self.apply_request(self.ticket)
        if cmd == "START" and self.started is None:
            self.started = t
        if cmd in ("DELIVER", "CANCEL"):
            self.owner = 0


class Controller:
    def __init__(self, bug="none"):
        self.phase = "IDLE"
        self.bug = bug

    def step(self, t, s):
        if self.phase in END:
            return "WAIT"
        cmd = "WAIT"
        if t >= DEADLINE:
            if self.bug != "ignore_timeout":
                cmd = "RECOVER"
        elif not s.online:
            return "WAIT"
        elif s.cancel:
            cmd = "CANCEL"
        elif s.trip or (self.phase != "IDLE" and not s.dock):
            cmd = "RECOVER"
        elif self.phase == "IDLE" and s.dock and s.ready:
            cmd = "RECOVER" if s.sensor else "REQUEST"
        elif self.phase == "REQUEST" and s.ack:
            if s.ack == s.ticket or self.bug == "accept_stale":
                cmd = "START"
        elif self.phase == "START":
            if s.retry and self.bug == "repeat":
                cmd = "START"
            elif s.sensor and (s.receipt == s.ticket or self.bug == "blind_success"):
                cmd = "DELIVER"
        if cmd != "WAIT":
            self.phase = cmd
        return cmd


def simulate(case, bug="none", adapter=None, ticket=1):
    validate(case)
    if bug not in BUGS:
        raise ValueError("Unknown defect")
    station, controller = Station(case, ticket), Controller(bug)
    rows = []
    for tick in range(11):
        s = station.sample(tick)
        prior = station.owner
        if adapter:
            cmd = adapter(tick, s, controller)
        else:
            cmd = controller.step(tick, s)
        station.apply(cmd, tick)
        rival = int(case["fault"] == "contested" and tick == 1)
        if rival:
            station.apply_request(ticket + 1)
        rows.append(dict(ms=tick * 100, **asdict(s), before=prior, owner=station.owner,
                         rival=rival, moves=station.moves, command=cmd))
    return rows


def check(case, rows):
    """Reconstruct station evidence from the observed commands without rerunning the controller."""
    validate(case)
    if not isinstance(rows, list) or len(rows) != 11:
        raise ValueError("Expected 11 samples")
    fields = set(Signals.__annotations__) | {"ms", "command", "before", "owner", "rival", "moves"}
    flags = fields - {"ms", "ticket", "command", "before", "owner", "ack", "receipt"}
    for row in rows:
        if not isinstance(row, dict) or set(row) != fields:
            raise ValueError("Invalid sample fields")
        if any(type(row[k]) is not int or not 0 <= row[k] <= 65535 for k in fields - {"command"}):
            raise ValueError("Non-register sample value")
        if any(row[k] > 1 for k in flags):
            raise ValueError("Invalid binary signal")
    errors, terminal, starts, requested = [], None, 0, False
    ticket = rows[0]["ticket"]
    if not 1 <= ticket <= 65534:
        raise ValueError("Invalid ticket")
    plant = Station(case, ticket)
    for i, r in enumerate(rows):
        cmd = r["command"]
        if r["ms"] != 100 * i or cmd not in COMMANDS or r["ticket"] != ticket:
            raise ValueError("Invalid time, command or ticket")
        def require(ok, reason):
            if not ok:
                errors.append(f'{r["ms"]} ms: {reason}')
        expected = asdict(plant.sample(i))
        require(all(r[k] == v for k, v in expected.items()), "signals contradict scenario")
        require(r["moves"] == plant.moves, "movement contradicts station")
        require(r["rival"] == int(case["fault"] == "contested" and i == 1), "contention mismatch")
        plant.apply(cmd, i)
        if r["rival"]:
            plant.apply_request(ticket + 1)
        require(r["before"] == (rows[i-1]["owner"] if i else 0), "ownership discontinuity")
        require(not terminal or cmd == "WAIT", "command after terminal outcome")
        require(r["online"] or cmd in ("WAIT", "RECOVER"), "acted on unavailable input")
        require(not r["rival"] or r["owner"] == ticket, "station lock lost to rival")
        if i < DEADLINE and cmd == "RECOVER":
            require(r["online"] and (r["trip"] or (requested and not r["dock"]) or
                    (not requested and r["sensor"])), "premature recovery")
        if cmd == "CANCEL":
            require(r["cancel"] and not starts, "invalid cancellation")
        if cmd == "RECOVER" and requested:
            require(r["owner"] == ticket, "reservation lost during recovery")
        if i >= DEADLINE:
            require(cmd in ("WAIT", "RECOVER"), "action at or after deadline")
        if not terminal and r["online"] and i < DEADLINE:
            if r["cancel"]:
                require(cmd == "CANCEL", "cancellation ignored")
            elif r["trip"] or (requested and not r["dock"]):
                require(cmd == "RECOVER", "fault was not handled")
        if cmd == "REQUEST":
            require(not requested and r["owner"] == ticket and r["dock"] and
                    r["ready"] and not r["sensor"], "invalid reservation")
            requested = True
        if cmd == "START":
            starts += 1
            require(starts == 1, "duplicate start")
            require(requested and r["before"] == ticket and r["ack"] == ticket
                    and r["dock"] and r["ready"] and not r["sensor"], "invalid start or stale ACK")
        if cmd == "DELIVER":
            require(starts == 1 and r["sensor"] and r["receipt"] == ticket
                    and r["moves"] == 1 and r["dock"], "delivery lacks matching evidence")
        if cmd in END:
            terminal = cmd
        if terminal == "RECOVER" and requested:
            require(r["owner"] == ticket, "recovery quarantine breached")
        elif terminal:
            require(not r["owner"], "station lock not released")
        require(r["owner"] == plant.owner, "reservation contradicts station")
        if i == DEADLINE:
            require(terminal is not None, "deadline missed")
    if terminal != case["expect"]:
        errors.append(f'Expected {case["expect"]}, observed {terminal or "unfinished"}')
    return errors

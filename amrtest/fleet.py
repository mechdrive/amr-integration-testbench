"""Ten synthetic robots queue in pairs at five stations."""
from .engine import Controller, Station


def exercise(stations=5, depth=2):
    if not 1 <= stations <= 100 or not 1 <= depth <= 100:
        raise ValueError("Use 1..100 stations and robots per station")
    bays = {}
    completed = []
    for i in range(stations):
        case = dict(fault="normal", seed=i)
        bays[i] = (Station(case, i+1), Controller(), [i+1+n*stations for n in range(depth)])
    for tick in range(4*depth):
        for bay, (station, controller, queue) in list(bays.items()):
            if not queue:
                continue
            winner = queue[0]
            local_tick = tick - (depth - len(queue))*4
            signal = station.sample(local_tick)
            cmd = controller.step(local_tick, signal)
            if cmd == "DELIVER" and (station.owner != winner or not station.moves):
                raise RuntimeError("Transfer without ownership or movement")
            station.apply(cmd, local_tick)
            if cmd == "DELIVER":
                completed.append((tick*100, bay+1, queue.pop(0)))
                if queue:
                    station.ticket = queue[0]
                    station.started = None
                    station.moves = 0
                    bays[bay] = (station, Controller(), queue)
            elif len(queue) > 1 and station.apply_request(queue[1]):
                raise RuntimeError("Concurrent ownership")
    if sorted(entry[2] for entry in completed) != list(range(1, stations*depth+1)):
        raise RuntimeError("Incomplete fleet")
    return completed


if __name__ == "__main__":
    import argparse
    cli = argparse.ArgumentParser()
    cli.add_argument("--stations", type=int, default=5)
    cli.add_argument("--depth", type=int, default=2)
    opts = cli.parse_args()
    for ms, bay, robot in exercise(opts.stations, opts.depth):
        print(f"{ms} ms | station {bay} | robot {robot:02} delivered")

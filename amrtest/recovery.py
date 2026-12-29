"""Post-run operator decisions on a synthetic quarantined station."""
from .engine import END, check, simulate


def reconcile(case, rows, decision="hold"):
    if decision not in ("hold", "confirm", "retry"):
        raise ValueError("Unknown recovery choice")
    terminal = next((r["command"] for r in rows if r["command"] in END), None)
    last = rows[-1]
    if check(case, rows) or terminal != "RECOVER":
        return {"status": "Unavailable", "reason": "Requires a valid recovery trace."}
    if decision == "hold":
        return {"status": "Held", "reason": "Inspect the synthetic load before releasing."}
    if decision == "confirm" and last["moves"]:
        return {"status": "Reconciled", "reason": "Operator confirmed the moved load. No second start.", "owner": 0}
    start = next((r["ms"] // 100 for r in rows if r["command"] == "START"), None)
    pending = start is not None and start + case.get("move_ticks", 2) > 10
    if decision == "retry" and not last["moves"] and not pending:
        clean = dict(name="Retry after operator reset", fault="normal", seed=case["seed"], expect="DELIVER")
        retry = simulate(clean, ticket=last["ticket"] + 1)
        if check(clean, retry):
            raise RuntimeError("Retry policy violation")
        return {"status": "Retried", "reason": "Simulated reset. Fresh ticket delivered.", "owner": 0, "retry": retry}
    return {"status": "Blocked", "reason": "Movement evidence conflicts with the selected action. Hold for review."}

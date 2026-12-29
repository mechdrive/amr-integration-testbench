import json
from html import escape
from pathlib import Path
import xml.etree.ElementTree as ET

from .engine import END, check

STYLE = """
*{box-sizing:border-box}body{margin:0;background:#f4f6fa;color:#152942;font:16px/1.55 system-ui}
main{max-width:1120px;padding:36px 22px;margin:auto}header{background:#10263d;color:white;padding:30px;border-radius:12px}
h1{font-size:32px;line-height:1.2;margin:10px 0}small{letter-spacing:2px;color:#88decf;font-weight:700}
details{margin:10px 0;background:white;border:1px solid #dce3ed;border-radius:9px;padding:14px;overflow:auto}
summary{cursor:pointer}strong{display:inline-block;min-width:64px;color:#08715f}.bad{color:#b12b26}
table{font-size:14px;border-collapse:collapse;width:100%;white-space:nowrap}td,th{text-align:right;padding:6px 9px;border-bottom:1px solid #dae4ed}
th{background:#eaf0f6}td:last-child{text-align:left;font-weight:bold}tr:hover{background:#edf5ff}
code{font-size:13px;color:#465d73}header p{margin-bottom:0}b{color:#1e588c}
.lane{display:grid;grid-template-columns:120px repeat(11,minmax(33px,1fr));gap:3px;min-width:580px;
font:13px/26px system-ui;margin:3px 0}.lane span{text-align:center;border-radius:3px;background:#eef2f7}
.lane .on{background:#bdece3;color:#073e39}.lane .warn{background:#ffddba;color:#7a3210}
.lane span:nth-child(10){border-left:3px solid #bb432d}
"""


def timeline(rows):
    lanes = [("Time (ms)", "ms"), ("Link available", "online"), ("Reservation", "owner"),
             ("Station ACK", "ack"), ("Load moved", "moves"), ("Sensor high", "sensor"),
             ("Receipt", "receipt"), ("Fault signal", "trip")]
    parts = []
    for title, key in lanes:
        parts.append(f'<div class="lane">{title}')
        for row in rows:
            val = row[key]
            warning = (key == "trip" and val) or (key == "online" and not val)
            if key in ("receipt", "ack"):
                warning = (val and val != row["ticket"]) or (key == "receipt" and row["sensor"] and not val)
            color = "warn" if warning else "on" if val and key != "ms" else ""
            parts.append(f'<span class="{color}">{val}</span>')
        parts.append("</div>")
    return "".join(parts)


def result(case, rows):
    return dict(case=case, rows=rows, failures=check(case, rows))


def write(folder, results, mode, bug):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=False)
    failed = sum(bool(x["failures"]) for x in results)
    total = len(results)
    root = ET.Element("testsuite", name="AMR transfer", tests=str(total), failures=str(failed))
    parts = [f"""<!doctype html><html lang="en"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <title>AMR transfer verification</title><style>{STYLE}</style><main>
    <header><small>AMR INTEGRATION TESTBENCH / SYNTHETIC RUN</small>
    <h1>{total-failed} passed · {failed} failed</h1>
    <p>Transport: {escape(mode)} &nbsp; / &nbsp; Injected controller defect: {escape(bug)}</p></header>
    <p>Pass means the controller followed the scenario policy. Recovery can be the correct result.
    Expand a case to inspect each 100 ms sample. Times are simulated.</p>"""]
    columns = "ms ticket dock ready ack sensor receipt online trip cancel retry before owner rival moves command".split()
    for n, item in enumerate(results):
        case, rows, issues = item["case"], item["rows"], item["failures"]
        node = ET.SubElement(root, "testcase", classname=case["fault"], name=str(n+1)+" "+case["name"])
        if issues:
            ET.SubElement(node, "failure", message=issues[0]).text = "\n".join(issues)
        end = next((f'{r["command"]} at {r["ms"]} ms' for r in rows if r["command"] in END), "unfinished")
        label = '<strong class="bad">FAIL</strong>' if issues else "<strong>PASS</strong>"
        parts.append(f'<details {"open" if issues else ""}><summary>{label}{escape(case["name"])} · <b>{end}</b></summary>')
        parts.append(f'<code>{escape(case["fault"])} / expected {case["expect"]} / seed {case["seed"]}</code>')
        parts.extend('<p class="bad">'+escape(e)+'</p>' for e in issues)
        parts.append("<p>"+" → ".join(f'{r["ms"]} ms {r["command"]}' for r in rows if r["command"] != "WAIT")+"</p>")
        parts.append(timeline(rows))
        parts.append("<p>Red line = deadline. Orange = missing link, trip or inconsistent evidence. "
                     "Load moved is simulator ground truth. Reservation is sampled after each command.</p>")
        parts.append("<table><tr>"+"".join(f"<th>{k}</th>" for k in columns)+"</tr>")
        for row in rows:
            parts.append("<tr>"+"".join(f"<td>{escape(str(row[k]))}</td>" for k in columns)+"</tr>")
        parts.append("</table></details>")
    parts.append("</main></html>")
    (folder/"report.html").write_text("\n".join(parts), encoding="utf8")
    ET.ElementTree(root).write(folder/"junit.xml", encoding="utf-8", xml_declaration=True)
    data = dict(schema=1, mode=mode, bug=bug, results=results)
    (folder/"trace.json").write_text(json.dumps(data, indent=2), encoding="utf8")
    return failed

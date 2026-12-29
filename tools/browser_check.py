"""Optional headless Chrome check. Run from the repository root."""
import argparse
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path

from amrtest.dashboard import Dashboard, HOST, ThreadingHTTPServer

SCRIPT = """
(async()=>{
 try{
 await init();
 if($('verdict').textContent!=='FAIL'||!$('notice').textContent.includes('300 ms'))throw Error('defect');
 $('bug').value='none';await run();
 if($('outcome').textContent!=='RECOVER')throw Error('recovery');
 await $('retry').onclick();
 if(trace.recovery.status!=='Blocked')throw Error('retry');
 await $('confirm').onclick();
 if(trace.recovery.status!=='Reconciled')throw Error('confirm');
 $('step').click();if($('cursor').value!=='9')throw Error('step');
 await $('batch').onclick();if(!$('metrics').textContent.includes('0 failures'))throw Error('batch');
 document.body.dataset.smoke='pass';
 }catch(e){document.body.dataset.smoke=e.message}
})();
"""


class Preview(Dashboard):
    def do_GET(self):
        if self.path == "/wait":
            self.server.done.wait(14)
            self.send_error(404)
            return
        super().do_GET()

    def answer(self, body, mime="application/json", code=200):
        if mime == "text/html" and "smoke=1" in self.path:
            body = body.replace(b"guard(init)();", SCRIPT.encode())
        if mime == "text/html" and "movie=1" in self.path:
            body = body.replace(b"</html>", b'<img hidden src="/wait"></html>')
            body = body.replace(b"guard(init)();", b"guard(async()=>{await init();await movie()})();")
            body = body.replace(b"save('transfer.webm',video,'video/webm')",
                                b"await fetch('/capture',{method:'POST',body:video})")
        super().answer(body, mime, code)

    def do_POST(self):
        if self.path != "/capture":
            return super().do_POST()
        size = int(self.headers.get("Content-Length", "0"))
        if not self.allowed() or not 1000 < size < 8000000:
            return self.send_error(400)
        self.server.video = self.rfile.read(size)
        self.answer({})
        self.server.done.set()

    def log_message(self, *args):
        pass


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--chrome", default=shutil.which("google-chrome") or shutil.which("chromium"))
    cli.add_argument("--capture", action="store_true")
    opts = cli.parse_args()
    if not opts.chrome:
        cli.error("Use --chrome with your local Chrome executable")
    with ThreadingHTTPServer((HOST, 0), Preview) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        server.video = b""
        server.done = threading.Event()
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as profile:
            url = f"http://{HOST}:{server.server_port}/?bug=blind_success"
            def browser(extra, query):
                args = [opts.chrome, "--headless=new", "--no-first-run", "--disable-background-networking",
                        "--disable-gpu", "--window-size=1550,1130", "--hide-scrollbars",
                        "--user-data-dir="+profile, *extra, url+query]
                return subprocess.run(args, capture_output=True, timeout=45, check=True).stdout
            dom = browser(["--dump-dom", "--virtual-time-budget=9000"], "&smoke=1")
            if b'data-smoke="pass"' not in dom:
                raise RuntimeError(dom[dom.find(b"<body"):][:350])
            print("Dashboard smoke test passed")
            if opts.capture:
                browser(["--screenshot="+str(Path("docs/dashboard.png").resolve()),
                         "--virtual-time-budget=4000"], "")
                dom = browser(["--dump-dom", "--timeout=18500", "--run-all-compositor-stages-before-draw"],
                        "&movie=1")
                if not server.video.startswith(bytes.fromhex("1a45dfa3")):
                    server.shutdown()
                    raise RuntimeError(dom[dom.find(b'<div id="error"'):][:200])
                Path("docs/demo.webm").write_bytes(server.video)
        server.shutdown()
        thread.join()


if __name__ == "__main__":
    main()

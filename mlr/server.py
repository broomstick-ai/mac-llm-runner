"""One model server at a time, always on the same port, whatever the engine.

`mlr serve` starts a small supervisor process. The supervisor takes a lease from mrm (GPU + memory),
starts the engine on a private port, and puts a thin proxy in front of it on the public port. The proxy
makes every engine look the same: any "model" name is accepted, and thinking is off unless asked for.
"""
import http.client
import json
import os
import signal
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import config, engines, models
from .config import HOME

STATE = HOME / "run" / "server.json"


def state():
    """The running server, or None. Cleans up after one that died."""
    if not STATE.exists():
        return None
    try:
        s = json.loads(STATE.read_text())
        os.kill(s["pid"], 0)
        return s
    except (ValueError, KeyError, ProcessLookupError):
        STATE.unlink(missing_ok=True)
        return None


def footprint_gb(pid):
    """Memory used by a process and its children, in GB."""
    pids, todo = [], [pid]
    while todo:
        p = todo.pop()
        pids.append(p)
        todo += [int(x) for x in subprocess.run(["pgrep", "-P", str(p)], capture_output=True, text=True).stdout.split()]
    total = 0.0
    for p in pids:
        out = subprocess.run(["footprint", "-p", str(p)], capture_output=True, text=True).stdout
        for line in out.splitlines():
            if "phys_footprint:" in line and "peak" not in line:
                v, unit = line.split(":")[1].split()[:2]
                total += float(v) * {"KB": 1e-6, "MB": 1e-3, "GB": 1.0}.get(unit, 0)
    return round(total, 1)


def start(name, engine=None, streams=None, pinned=True, priority=None, quiet=False):
    """Make `name` the model being served. Returns the state once it answers requests."""
    cfg = config.load()
    engine = engine or cfg["engine"]
    streams = streams or cfg["streams"]
    engines.ensure(engine)
    d = models.pull(name, quiet=quiet)
    cur = state()
    if cur and cur["dir"] == str(d) and cur["engine"] == engine and cur["streams"] >= streams:
        if pinned and not cur["pinned"]:
            cur["pinned"] = True
            STATE.write_text(json.dumps(cur))
        return wait_ready(quiet)
    if cur:
        stop()
    (HOME / "logs").mkdir(parents=True, exist_ok=True)
    (HOME / "run").mkdir(parents=True, exist_ok=True)
    prio = cfg["priority_serve"] if priority is None else priority
    log = open(HOME / "logs" / "server.log", "w")
    p = subprocess.Popen([sys.executable, "-m", "mlr.server", str(d), name, engine, str(streams), str(prio), "1" if pinned else "0"],
                         stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    STATE.write_text(json.dumps({"pid": p.pid, "phase": "starting", "dir": str(d), "model": name, "engine": engine,
                                 "streams": streams, "pinned": pinned, "port": cfg["port"]}))
    return wait_ready(quiet)


def wait_ready(quiet=False):
    said = None
    while True:
        s = state()
        if s is None:
            tail = (HOME / "logs" / "server.log").read_text()[-1500:] if (HOME / "logs" / "server.log").exists() else ""
            raise SystemExit("mlr: the server stopped while starting. Last lines of its log:\n" + tail)
        if s["phase"] == "ready":
            return s
        if not quiet and s["phase"] != said:
            said = s["phase"]
            print({"waiting": "Waiting for the GPU and memory (see `mrm status`) ...", "loading": "Loading the model ..."}.get(said, "Starting ..."), flush=True)
        time.sleep(0.5)


def stop():
    s = state()
    if not s:
        return False
    try:
        os.kill(s["pid"], signal.SIGTERM)
        for _ in range(120):
            os.kill(s["pid"], 0)
            time.sleep(0.25)
        os.kill(s["pid"], signal.SIGKILL)
    except ProcessLookupError:
        pass
    STATE.unlink(missing_ok=True)
    return True


def chat(body, timeout=3600):
    """Send one chat request to the running server."""
    s = state()
    if not s or s["phase"] != "ready":
        raise RuntimeError("no model is being served")
    conn = http.client.HTTPConnection("127.0.0.1", s["port"], timeout=timeout)
    conn.request("POST", "/v1/chat/completions", json.dumps(body), {"Content-Type": "application/json"})
    r = conn.getresponse()
    data = r.read()
    conn.close()
    if r.status != 200:
        raise RuntimeError(f"server answered {r.status}: {data[:300].decode(errors='replace')}")
    return json.loads(data)


# ------------------------------------------------------------------ the supervisor process

def _proxy(public_port, engine_port, model_field, nothink, shown_name, model_dir, lease):
    last = {"t": 0.0}

    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):
            pass

        def _send(self, code, obj):
            data = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path.rstrip("/") == "/v1/models":
                return self._send(200, {"object": "list", "data": [{"id": shown_name, "object": "model"}]})
            self._send(404, {"error": "mlr serves /v1/chat/completions, /v1/completions and /v1/models"})

        def do_POST(self):
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            try:
                req = json.loads(body)
                req["model"] = model_field
                if not req.pop("think", False):
                    for k, v in nothink.items():
                        req.setdefault(k, v)
                body = json.dumps(req).encode()
            except ValueError:
                pass
            try:
                conn = http.client.HTTPConnection("127.0.0.1", engine_port, timeout=3600)
                conn.request("POST", self.path, body, {"Content-Type": "application/json"})
                r = conn.getresponse()
            except Exception as e:
                return self._send(502, {"error": f"the engine did not answer: {e}"})
            if time.time() - last["t"] > 10:  # while busy, let mrm see how much memory this model really takes
                last["t"] = time.time()
                lease.measure()
            self.send_response(r.status)
            self.send_header("Content-Type", r.getheader("Content-Type", "application/json"))
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            try:
                while True:
                    chunk = r.read1(65536)
                    if not chunk:
                        break
                    self.wfile.write(b"%x\r\n%s\r\n" % (len(chunk), chunk))
                    self.wfile.flush()
                self.wfile.write(b"0\r\n\r\n")
            except (BrokenPipeError, ConnectionResetError):
                pass
            finally:
                conn.close()
            models.touch(model_dir)

    class S(ThreadingHTTPServer):
        request_queue_size = 1024  # many clients may connect in the same instant
        daemon_threads = True

    return S(("127.0.0.1", public_port), H)


def _supervise(model_dir, name, engine, streams, priority, pinned):
    import mrm
    cfg = config.load()
    port = cfg["port"]

    def put(phase, **more):
        STATE.write_text(json.dumps(dict({"pid": os.getpid(), "phase": phase, "dir": model_dir, "model": name, "engine": engine,
                                          "streams": streams, "pinned": pinned, "port": port}, **more)))

    put("waiting")
    # First time: guess from the size on disk. After that mrm sizes it from what this model really used.
    guess = min(mrm.capacity()["ram_gb"], models.ram_gb(model_dir) + 0.25 * streams)
    lease = mrm.acquire(gpu=1, ram_gb=f"auto:{guess}", key=f"mlr:{name}:{engine}:{streams}", priority=priority,
                        name=f"mlr serve {name} ({engine})", group="mlr")
    child = None
    try:
        put("loading")
        argv, model_field, nothink = engines.launch(engine, model_dir, port + 1, streams)
        child = subprocess.Popen(argv, start_new_session=True)
        signal.signal(signal.SIGTERM, lambda *a: sys.exit(0))
        t0 = time.time()
        probe = dict({"model": model_field, "max_tokens": 4, "messages": [{"role": "user", "content": "hi"}]}, **nothink)
        while True:
            if child.poll() is not None:
                raise SystemExit(f"the {engine} engine exited while loading {name} (it may not support this model)")
            try:
                conn = http.client.HTTPConnection("127.0.0.1", port + 1, timeout=1200)
                conn.request("POST", "/v1/chat/completions", json.dumps(probe), {"Content-Type": "application/json"})
                r = conn.getresponse()
                r.read()
                if r.status == 200:
                    break
                if r.status in (400, 404, 500) and time.time() - t0 > 20:
                    raise SystemExit(f"the {engine} engine could not load {name} (HTTP {r.status})")
            except (ConnectionError, OSError):
                pass
            time.sleep(1)
        srv = _proxy(port, port + 1, model_field, nothink, name, model_dir, lease)
        models.touch(model_dir)
        put("ready", load_s=round(time.time() - t0, 1), engine_pid=child.pid, lease_priority=priority)
        threading.Thread(target=lambda: (child.wait(), srv.shutdown()), daemon=True).start()
        srv.serve_forever()
    finally:
        if child and child.poll() is None:
            try:
                os.killpg(child.pid, signal.SIGTERM)
                child.wait(20)
            except Exception:
                try:
                    os.killpg(child.pid, signal.SIGKILL)
                except Exception:
                    pass
        lease.release()
        try:
            if json.loads(STATE.read_text()).get("pid") == os.getpid():
                STATE.unlink()
        except Exception:
            pass


if __name__ == "__main__":
    a = sys.argv[1:]
    _supervise(a[0], a[1], a[2], int(a[3]), int(a[4]), a[5] == "1")

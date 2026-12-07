"""The task queue. Highest priority first; within a priority, everything for the model that is already
loaded runs before mlr switches to another model, because loading is the expensive part."""
import json
import os
import select
import sqlite3
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

from . import bench, config, engines, models, server
from .config import HOME


def _db():
    HOME.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(HOME / "queue.db", timeout=30, isolation_level=None)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("""CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY, priority INTEGER, model TEXT, engine TEXT, kind TEXT,
                 payload TEXT, state TEXT, result TEXT, created REAL, finished REAL)""")
    return c


def _ring():
    with open(HOME / "changed", "a") as f:
        f.write(".")


def wait_change(timeout=None):
    """Sleep until the queue changes. The kernel wakes us; nothing polls."""
    (HOME / "changed").touch()
    fd = os.open(HOME / "changed", os.O_RDONLY)
    kq = select.kqueue()
    try:
        kq.control([select.kevent(fd, select.KQ_FILTER_VNODE, select.KQ_EV_ADD | select.KQ_EV_CLEAR,
                                  select.KQ_NOTE_WRITE | select.KQ_NOTE_EXTEND | select.KQ_NOTE_ATTRIB)], 0)
        kq.control(None, 1, timeout)
    finally:
        kq.close()
        os.close(fd)


def add(kind, model, payload, priority, engine=None):
    c = _db()
    id = c.execute("INSERT INTO tasks(priority,model,engine,kind,payload,state,created) VALUES(?,?,?,?,?, 'queued', ?)",
                   (priority, model, engine or config.load()["engine"], kind, json.dumps(payload), time.time())).lastrowid
    c.close()
    _ring()
    kick()
    return id


def get(id):
    c = _db()
    r = c.execute("SELECT * FROM tasks WHERE id=?", (id,)).fetchone()
    c.close()
    return dict(r) if r else None


def listing(limit=30):
    c = _db()
    rows = [dict(r) for r in c.execute("SELECT * FROM tasks WHERE state IN ('queued','running') ORDER BY priority DESC, created").fetchall()]
    rows += [dict(r) for r in c.execute("SELECT * FROM tasks WHERE state NOT IN ('queued','running') ORDER BY finished DESC LIMIT ?", (limit,)).fetchall()]
    c.close()
    return rows


def wait(id):
    while True:
        t = get(id)
        if t["state"] in ("done", "failed"):
            return t
        wait_change(60)


def cancel(id):
    c = _db()
    n = c.execute("UPDATE tasks SET state='failed', result='\"cancelled\"', finished=? WHERE id=? AND state='queued'", (time.time(), id)).rowcount
    c.close()
    _ring()
    return bool(n)


# ------------------------------------------------------------------ the worker

def worker_pid():
    f = HOME / "run" / "worker.pid"
    try:
        pid = int(f.read_text())
        os.kill(pid, 0)
        return pid
    except (OSError, ValueError):
        return None


def kick():
    """Make sure a worker is running. It exits by itself when the queue is empty."""
    if worker_pid():
        return
    (HOME / "logs").mkdir(parents=True, exist_ok=True)
    (HOME / "run").mkdir(parents=True, exist_ok=True)
    p = subprocess.Popen([sys.executable, "-m", "mlr.tasks"], stdout=open(HOME / "logs" / "worker.log", "a"), stderr=subprocess.STDOUT, start_new_session=True)
    (HOME / "run" / "worker.pid").write_text(str(p.pid))


def _finish(c, id, ok, result):
    c.execute("UPDATE tasks SET state=?, result=?, finished=? WHERE id=?", ("done" if ok else "failed", json.dumps(result), time.time(), id))
    _ring()


def _next_group(c):
    """The tasks to run next: top priority, and within it the loaded model first."""
    rows = c.execute("SELECT * FROM tasks WHERE state='queued' ORDER BY priority DESC, created").fetchall()
    if not rows:
        return []
    s = server.state()
    if s and s["pinned"]:  # `mlr serve` is holding a model in place; only work for that model can run
        rows = [r for r in rows if r["kind"] == "ask" and r["model"] == s["model"] and r["engine"] == s["engine"]]
        if not rows:
            return []
    top = [r for r in rows if r["priority"] == rows[0]["priority"]]
    loaded = [r for r in top if s and r["model"] == s["model"] and r["engine"] == s["engine"] and r["kind"] == "ask"]
    first = (loaded or top)[0]
    if first["kind"] != "ask":
        return [first]
    return [r for r in top if r["kind"] == "ask" and r["model"] == first["model"] and r["engine"] == first["engine"]]


def _blocked_by_pin(c):
    """True when tasks are waiting but none can run because `mlr serve` holds a different model."""
    return not _next_group(c)


def _run_asks(c, group, cfg):
    first = group[0]
    try:
        s = server.start(first["model"], first["engine"], pinned=False, quiet=True, priority=first["priority"])
    except (SystemExit, Exception) as e:
        for r in group:
            _finish(c, r["id"], False, str(e)[:500])
        return

    def one(r):
        try:
            out = server.chat(json.loads(r["payload"]))
            return r["id"], True, {"text": out["choices"][0]["message"].get("content"), "usage": out.get("usage")}
        except Exception as e:
            return r["id"], False, str(e)[:500]

    for r in group:
        c.execute("UPDATE tasks SET state='running' WHERE id=?", (r["id"],))
    with ThreadPoolExecutor(s["streams"]) as ex:
        for id, ok, result in ex.map(one, group):
            _finish(c, id, ok, result)


def _auto(c, cfg):
    """Queue automatic benchmarks when the machine is idle. Returns True if it queued something."""
    import mrm
    if not cfg["auto_bench"] or config.idle_seconds() < cfg["idle_minutes"] * 60 or mrm.status()["used"].get("gpu"):
        return False
    have = {(r["model"], r["engine"]) for r in bench.load_all()}
    for m in models.local():
        for e in engines.installed():
            if engines.ENGINES[e]["format"] == m["format"] and (m["name"], e) not in have:
                add("bench", m["name"], {"quick": False}, cfg["priority_auto"], e)
                return True
    if cfg["auto_download"] and (cfg["allow_metered"] or not config.metered()):
        tried = {r["model"] for r in bench.load_all()} | {m["name"] for m in models.local()}
        found, ram = models.search([], limit=40)
        for cand in found:
            if cand["name"] in tried:
                continue
            try:
                gb = sum(s for _, s in models.files(cand["name"])) / 1e9
                if gb * 1.08 + 2 > ram or gb > cfg["max_disk_gb"]:
                    continue
                models.pull(cand["name"], quiet=True, automatic=True)
            except (SystemExit, Exception):
                continue
            add("bench", cand["name"], {"quick": False}, cfg["priority_auto"], cfg["engine"])
            return True
    return False


def work(forever=False):
    (HOME / "run").mkdir(parents=True, exist_ok=True)
    (HOME / "run" / "worker.pid").write_text(str(os.getpid()))
    c = _db()
    c.execute("UPDATE tasks SET state='queued' WHERE state='running'")  # left over from a worker that died
    while True:
        cfg = config.load()
        group = _next_group(c)
        if not group:
            s = server.state()
            if s and not s["pinned"]:
                server.stop()  # nothing left for this model: give the GPU and memory back
            if not forever:
                # Leave only if the queue is still empty once nobody can mistake us for a live worker.
                (HOME / "run" / "worker.pid").unlink(missing_ok=True)
                if not c.execute("SELECT 1 FROM tasks WHERE state='queued'").fetchone() or _blocked_by_pin(c):
                    return
                (HOME / "run" / "worker.pid").write_text(str(os.getpid()))
                continue
            if not _auto(c, cfg):
                wait_change(300)  # woken at once by a new task; otherwise look again for idle time
            continue
        if group[0]["kind"] == "bench":
            t = group[0]
            c.execute("UPDATE tasks SET state='running' WHERE id=?", (t["id"],))
            _ring()
            out = bench.run(t["model"], t["engine"], quick=json.loads(t["payload"]).get("quick", False),
                            say=lambda line: print(line, flush=True), priority=t["priority"])
            _finish(c, t["id"], "error" not in out, {k: out.get(k) for k in ("tok_s_single", "tok_s_peak", "peak_streams", "error")})
        else:
            _run_asks(c, group, cfg)
    (HOME / "run" / "worker.pid").unlink(missing_ok=True)


if __name__ == "__main__":
    work(forever="--forever" in sys.argv)

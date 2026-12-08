import argparse
import html
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from . import __version__, bench, config, engines, models, server, tasks
from .config import HOME

AGENT = Path.home() / "Library/LaunchAgents/ai.broomstick.mlr.plist"


def cmd_serve(a):
    s = server.start(a.model, a.engine, a.streams)
    print(f"{s['model']} is ready on {s['engine']}.\n  http://127.0.0.1:{s['port']}/v1   (OpenAI-compatible; any model name works)\nStop it with: mlr stop")


def cmd_stop(a):
    print("Stopped." if server.stop() else "Nothing was being served.")
    tasks.kick()  # work that was waiting for the GPU can go now


def cmd_ask(a):
    cfg = config.load()
    s = server.state()
    model = a.model or (s["model"] if s else None)
    if not model:
        sys.exit("mlr: say which model: mlr ask -m MODEL \"your question\"")
    prompt = " ".join(a.prompt) if a.prompt else sys.stdin.read()
    body = {"messages": [{"role": "user", "content": prompt}], "max_tokens": a.max_tokens, "think": a.think}
    id = tasks.add("ask", model, body, cfg["priority_ask"] if a.priority is None else a.priority, a.engine or (s["engine"] if s and s["model"] == model else None))
    if a.no_wait:
        return print(f"queued as task {id}. See it with: mlr queue")
    t = tasks.wait(id)
    r = json.loads(t["result"])
    if t["state"] == "failed":
        sys.exit(f"mlr: {r}")
    print(r["text"])


def cmd_queue(a):
    if a.cancel:
        return print("Cancelled." if tasks.cancel(a.cancel) else "That task is not waiting.")
    rows = tasks.listing()
    if not rows:
        return print("The queue is empty.")
    for t in rows:
        what = json.loads(t["payload"])
        what = what["messages"][-1]["content"][:50].replace("\n", " ") if t["kind"] == "ask" else "benchmark"
        print(f"{t['id']:>5}  {t['state']:<8} prio {t['priority']:<3} {t['model'][:40]:<40} {t['engine']:<10} {what}")
    s = server.state()
    if s and s["pinned"] and any(t["state"] == "queued" and t["model"] != s["model"] for t in rows):
        print(f"\nTasks for other models wait while {s['model']} is being served. Free it with: mlr stop")


def cmd_pull(a):
    models.pull(a.model)


def cmd_ls(a):
    rows = models.local()
    cfg = config.load()
    if not rows:
        print("No models yet. Find one with `mlr search qwen` and fetch it with `mlr pull NAME`.")
    for m in rows:
        print(f"{m['gb']:>6.1f} GB  {m['format']:<4} {m['name']}{'  (pinned)' if m['pinned'] else ''}")
    print(f"\n{models.used_gb():.1f} GB used of {cfg['max_disk_gb']} GB (max_disk_gb)")


def cmd_rm(a):
    models.remove(a.model)
    print("Removed.")


def cmd_pin(a):
    _, d = models.resolve(a.model)
    f = d / ".pinned"
    f.unlink() if a.off else f.write_text("")
    print("Unpinned." if a.off else "Pinned: mlr will never delete it to make room.")


def cmd_search(a):
    rows, ram = models.search(a.words)
    for r in rows:
        print(f"{r['downloads']:>9,}  {r['name']}")
    print(f"\nMLX builds by downloads. Fetch one with: mlr pull NAME   (this Mac can load models up to about {ram / 1.1:.0f} GB)")


def cmd_engines(a):
    if a.action == "add":
        return [engines.add(n) for n in (a.names or [])] or sys.exit("mlr: name an engine, e.g. mlr engines add omlx")
    if a.action == "rm":
        return [engines.remove(n) for n in a.names]
    have = engines.installed()
    for n, e in engines.ENGINES.items():
        mark = f"installed {engines.version(n)}" if n in have else "not installed"
        print(f"{n:<10} {mark:<22} {e['about']}")
    print("\nAdd one with: mlr engines add NAME")


def cmd_bench(a):
    cfg = config.load()
    names = list(engines.ENGINES) if a.engine == "all" else [a.engine or cfg["engine"]]
    _, d = models.resolve(a.model)
    fmt = "gguf" if (d.exists() and any(d.rglob("*.gguf"))) or ".gguf" in a.model else "mlx"
    names = [n for n in names if engines.ENGINES[n]["format"] == fmt] or sys.exit(f"mlr: no chosen engine runs {fmt} models")
    ids = [tasks.add("bench", a.model, {"quick": a.quick}, cfg["priority_bench"], n) for n in names]
    if a.no_wait:
        return print(f"queued {len(ids)} benchmark(s). Follow with: mlr queue   Results: mlr results")
    log = HOME / "logs" / "worker.log"
    pos = log.stat().st_size if log.exists() else 0
    for id, n in zip(ids, names):
        print(f"{a.model} on {n}:", flush=True)
        while True:
            t = tasks.get(id)
            if log.exists():
                with open(log) as f:
                    f.seek(pos)
                    chunk = f.read()
                    pos = f.tell()
                    sys.stdout.write(chunk)
                    sys.stdout.flush()
            if t["state"] in ("done", "failed"):
                break
            tasks.wait_change(5)


def cmd_results(a):
    rows = bench.load_all()
    if a.json:
        return print(json.dumps(rows, indent=1))
    print(bench.table(rows) if rows else "No results yet. Run: mlr bench MODEL")


def cmd_share(a):
    rows = [r for r in bench.load_all() if "error" not in r]
    if not rows:
        return print("Nothing to share yet.")
    for r in rows:
        bench.share(r)


def cmd_report(a):
    rows = sorted((r for r in bench.load_all() if r.get("sweep")), key=lambda r: -(r.get("tok_s_peak") or 0))
    m = config.machine()
    e = html.escape
    trs = ""
    for r in rows:
        c = lambda k: f"{r[k]['passed']}/{r[k]['total']}" if k in r else "–"
        j = f"{r['json']['fields_ok']}/{r['json']['fields']}" if "json" in r else "–"
        mem = max((x.get("memory_gb", 0) for x in r["sweep"]), default=0)
        trs += (f"<tr><td>{e(r['model'])}</td><td>{e(r['engine'])} {e(str(r.get('engine_version', '')))}</td><td class=n>{r.get('disk_gb', 0):.1f}</td>"
                f"<td class=n>{r.get('tok_s_single') or 0:,.0f}</td><td class=n><b>{r.get('tok_s_peak') or 0:,.0f}</b></td><td class=n>{r.get('peak_streams') or '–'}</td>"
                f"<td class=n>{mem:.0f}</td><td class=n>{r.get('prompt_tok_s') or '–'}</td><td class=n>{c('coding')}</td><td class=n>{c('hard')}</td><td class=n>{j}</td></tr>")
    page = f"""<title>mlr results</title>
<style>
:root{{--bg:#f6f7f5;--fg:#17201c;--mute:#5d6b64;--line:#d9dfdb;--panel:#fff}}
@media (prefers-color-scheme: dark){{:root:not([data-theme="light"]){{--bg:#101614;--fg:#e6ece9;--mute:#93a39b;--line:#2a3632;--panel:#17201d;color-scheme:dark}}}}
:root[data-theme="dark"]{{--bg:#101614;--fg:#e6ece9;--mute:#93a39b;--line:#2a3632;--panel:#17201d;color-scheme:dark}}
body{{background:var(--bg);color:var(--fg);font:15px/1.5 system-ui,sans-serif;padding:32px max(16px,env(safe-area-inset-right,0px)) 64px max(16px,env(safe-area-inset-left,0px));max-width:1100px;margin:0 auto}}
h1{{font-size:26px;margin:0 0 4px}} p{{color:var(--mute);margin:0 0 20px}}
.scroll{{overflow-x:auto;border:1px solid var(--line);border-radius:6px;background:var(--panel)}}
table{{border-collapse:collapse;width:100%;font-size:13.5px}} th,td{{padding:8px 12px;border-bottom:1px solid var(--line);text-align:left;white-space:nowrap}}
th{{font-size:11.5px;text-transform:uppercase;letter-spacing:.05em;color:var(--mute);font-weight:500}} .n{{text-align:right;font-variant-numeric:tabular-nums}}
</style>
<h1>Local models on this Mac</h1>
<p>{e(m['chip'])}, {m['ram_gb']} GB, macOS {e(m['macos'])}. Measured by mlr {__version__} on {time.strftime('%d %b %Y')}. Speeds are new tokens per second.</p>
<div class=scroll><table><thead><tr><th>Model</th><th>Engine</th><th class=n>Disk GB</th><th class=n>1 stream</th><th class=n>Peak</th><th class=n>at streams</th>
<th class=n>Memory GB</th><th class=n>Prompt read</th><th class=n>Coding</th><th class=n>Hard coding</th><th class=n>JSON</th></tr></thead><tbody>{trs}</tbody></table></div>
"""
    out = Path(a.out or HOME / "report.html")
    out.write_text(page)
    print(f"Wrote {out} ({len(rows)} results).")


def cmd_config(a):
    if a.key:
        if a.value is None:
            sys.exit(f"mlr: give a value: mlr config {a.key} VALUE")
        config.set_value(a.key, a.value)
    cfg = config.load()
    for k, v in cfg.items():
        if k == "aliases":
            for n, target in v.items():
                print(f"alias.{n:<18} {target}")
        elif k not in config.HIDDEN:
            print(f"{k:<24} {'on' if v is True else 'off' if v is False else v}")


def cmd_auto(a):
    if a.action == "on":
        AGENT.parent.mkdir(parents=True, exist_ok=True)
        (HOME / "logs").mkdir(parents=True, exist_ok=True)
        AGENT.write_text(f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>ai.broomstick.mlr</string>
<key>ProgramArguments</key><array><string>{sys.executable}</string><string>-m</string><string>mlr.tasks</string><string>--forever</string></array>
<key>RunAtLoad</key><true/><key>KeepAlive</key><true/>
<key>StandardOutPath</key><string>{HOME}/logs/worker.log</string><key>StandardErrorPath</key><string>{HOME}/logs/worker.log</string>
</dict></plist>
""")
        config.set_value("auto_bench", "on")
        subprocess.run(["launchctl", "unload", str(AGENT)], capture_output=True)
        subprocess.run(["launchctl", "load", str(AGENT)], check=True)
        cfg = config.load()
        print(f"Automatic benchmarking is on. When this Mac has been idle for {cfg['idle_minutes']} minutes and the GPU is free, "
              "mlr benchmarks the models on disk that have no result yet.")
        print("It will " + ("also download new models to try." if cfg["auto_download"] else "not download anything (mlr config auto_download on).")
              + (" It may delete the least recently used model to make room." if cfg["auto_delete"] else ""))
    elif a.action == "off":
        subprocess.run(["launchctl", "unload", str(AGENT)], capture_output=True)
        AGENT.unlink(missing_ok=True)
        config.set_value("auto_bench", "off")
        print("Automatic benchmarking is off.")
    else:
        cfg = config.load()
        print(f"auto is {'on' if AGENT.exists() else 'off'}  (auto_download {'on' if cfg['auto_download'] else 'off'}, auto_delete {'on' if cfg['auto_delete'] else 'off'})")


def cmd_status(a):
    cfg = config.load()
    s = server.state()
    if s:
        print(f"serving   {s['model']} on {s['engine']} ({s['phase']}), http://127.0.0.1:{s['port']}/v1")
    else:
        print("serving   nothing")
    q = [t for t in tasks.listing(0) if t["state"] in ("queued", "running")]
    print(f"queue     {len(q)} task(s)" + ("" if not q else "   (mlr queue)"))
    print(f"models    {len(models.local())} on disk, {models.used_gb():.1f} of {cfg['max_disk_gb']} GB")
    print(f"engines   {', '.join(engines.installed()) or 'none yet (installed on first use)'}")
    print(f"auto      {'on' if AGENT.exists() else 'off'}")


def main(argv=None):
    p = argparse.ArgumentParser(prog="mlr", description="Run local language models on a Mac, through any engine, with one interface.")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", metavar="COMMAND")

    def add(name, fn, help, *args):
        sp = sub.add_parser(name, help=help)
        for flags, kw in args:
            sp.add_argument(*flags, **kw)
        sp.set_defaults(fn=fn)

    eng = (["--engine", "-e"], {"help": "which engine (default: the `engine` setting)"})
    add("serve", cmd_serve, "serve a model on one fixed port: mlr serve MODEL", (["model"], {}), eng,
        (["--streams"], {"type": int, "help": "requests decoded together (default: the `streams` setting)"}))
    add("stop", cmd_stop, "stop serving and free the GPU and memory")
    add("ask", cmd_ask, "ask a question through the queue: mlr ask -m MODEL \"...\"", (["prompt"], {"nargs": "*"}), (["--model", "-m"], {}), eng,
        (["--priority"], {"type": int}), (["--max-tokens"], {"type": int, "default": 1024}), (["--think"], {"action": "store_true", "help": "let the model think first"}),
        (["--no-wait"], {"action": "store_true"}))
    add("queue", cmd_queue, "what is waiting, running and finished", (["--cancel"], {"type": int, "metavar": "ID"}))
    add("pull", cmd_pull, "download a model: mlr pull org/repo", (["model"], {}))
    add("ls", cmd_ls, "models on disk")
    add("rm", cmd_rm, "delete a model", (["model"], {}))
    add("pin", cmd_pin, "never delete this model to make room", (["model"], {}), (["--off"], {"action": "store_true"}))
    add("search", cmd_search, "find MLX models on Hugging Face: mlr search qwen coder", (["words"], {"nargs": "*"}))
    add("engines", cmd_engines, "list engines, or `mlr engines add NAME`", (["action"], {"nargs": "?", "choices": ["add", "rm"]}), (["names"], {"nargs": "*"}))
    add("bench", cmd_bench, "benchmark a model: mlr bench MODEL [--engine all]", (["model"], {}), eng, (["--quick"], {"action": "store_true", "help": "a few minutes instead of the full run"}),
        (["--no-wait"], {"action": "store_true"}))
    add("results", cmd_results, "benchmark results so far", (["--json"], {"action": "store_true"}))
    add("report", cmd_report, "write the results as a web page", (["--out"], {}))
    add("share", cmd_share, "file your results as issues on the mlr repo (needs `gh`)")
    add("auto", cmd_auto, "benchmark by itself when the Mac is idle: mlr auto on|off", (["action"], {"nargs": "?", "choices": ["on", "off"]}))
    add("config", cmd_config, "show or change settings: mlr config max_disk_gb 200", (["key"], {"nargs": "?"}), (["value"], {"nargs": "?"}))
    add("status", cmd_status, "what is being served, queued and stored")
    a = p.parse_args(argv)
    (a.fn if a.cmd else cmd_status)(a)


if __name__ == "__main__":
    main()

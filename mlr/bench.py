"""Benchmark one model on one engine: how fast alone, how fast in a batch, and whether its answers are right."""
import json
import re
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import checks, config, engines, models, server
from .config import HOME

RESULTS = HOME / "results"
TOPICS = ["tidal power", "the history of glassmaking", "how bees navigate", "container shipping", "the Roman grain supply", "volcanic soils",
          "early telegraph networks", "desert irrigation", "the physics of sailing", "medieval bookbinding", "urban heat islands",
          "deep sea cables", "alpine glaciers", "the invention of concrete", "bird migration routes", "salt trade routes"]


def result_path(name, engine):
    return RESULTS / f"{name.replace('/', '--').replace(':', '--')}__{engine}.json"


def _text(out):
    s = out["choices"][0]["message"].get("content") or ""
    s = re.sub(r"<think>.*?</think>", "", s, flags=re.S)
    return s.split("</think>")[-1].strip()


def _batch(n, max_tokens=384):
    """n requests at once; returns total new tokens per second."""
    got, errs = [], []

    def one(i):
        try:
            out = server.chat({"max_tokens": max_tokens, "temperature": 0.7, "messages": [{"role": "user", "content":
                               f"Request {i}. Write a long, detailed, continuous essay of at least 900 words about {TOPICS[i % len(TOPICS)]}. "
                               "Do not stop early and do not use bullet points."}]})
            got.append(out["usage"]["completion_tokens"])
        except Exception as e:
            errs.append(str(e)[:150])

    t = time.time()
    threads = [threading.Thread(target=one, args=(i,)) for i in range(n)]
    [x.start() for x in threads]
    [x.join() for x in threads]
    wall = time.time() - t
    return {"streams": n, "ok": len(got), "tokens": sum(got), "seconds": round(wall, 1), "tok_s": round(sum(got) / wall, 1), "errors": errs[:1]}


def _run_code(code, test):
    blocks = re.findall(r"```(?:python|py)?\s*\n(.*?)```", code, re.S)
    code = max(blocks, key=len) if blocks else code
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "sol.py"
        f.write_text(code + "\n#TESTS\n" + test + "\n")
        try:
            return subprocess.run([sys.executable, "-I", str(f)], capture_output=True, timeout=30, cwd=d).returncode == 0
        except subprocess.TimeoutExpired:
            return False


def _coding(problems, max_tokens, workers):
    def one(p):
        name, task, test = p
        try:
            out = server.chat({"max_tokens": max_tokens, "temperature": 0.0, "messages": [{"role": "user", "content":
                               "Write Python 3 code for the following. Use only the standard library. Reply with the complete "
                               f"solution in one ```python code block.\n\n{task}"}]})
            return name, _run_code(_text(out), test)
        except Exception:
            return name, False
    with ThreadPoolExecutor(workers) as ex:
        rows = list(ex.map(one, problems))
    return {"passed": sum(ok for _, ok in rows), "total": len(rows), "failed": [n for n, ok in rows if not ok]}


def _json_check():
    def one(item):
        text, want = item
        try:
            out = server.chat({"max_tokens": 400, "temperature": 0.0, "messages": [{"role": "system", "content": checks.JSON_SYSTEM},
                                                                                  {"role": "user", "content": text}]})
            got = json.loads(re.search(r"\{.*\}", _text(out), re.S).group(0))
            return sum((abs(float(got.get(k)) - v) < 0.01) if isinstance(v, (int, float)) else str(got.get(k)).strip() == v for k, v in want.items())
        except Exception:
            return 0
    with ThreadPoolExecutor(6) as ex:
        ok = sum(ex.map(one, checks.JSON))
    return {"fields_ok": ok, "fields": sum(len(w) for _, w in checks.JSON)}


def _prompt_speed():
    para = " ".join(f"Record {i}: station {i * 37 % 911} logged {i * 13 % 97} mm of rain and a wind of {i * 7 % 53} knots on day {i % 365}." for i in range(1, 420))
    t = time.time()
    out = server.chat({"max_tokens": 16, "temperature": 0.0, "messages": [{"role": "user", "content": para + "\n\nWhich station is in record 7? Answer with the number only."}]})
    return round(out["usage"]["prompt_tokens"] / (time.time() - t))


def run(name, engine=None, quick=False, say=print, priority=None):
    """Runs the whole benchmark and writes the result file. Stops any other model first."""
    import mrm
    cfg = config.load()
    engine = engine or cfg["engine"]
    steps = [1, 8] if quick else [1, 4, 16, 64]
    was = server.state()
    server.stop()
    out = {"model": name, "engine": engine, "machine": config.machine(), "mlr": __import__("mlr").__version__, "quick": quick, "when": time.strftime("%Y-%m-%d")}
    try:
        s = server.start(name, engine, streams=max(steps), pinned=False, quiet=True, priority=cfg["priority_bench"] if priority is None else priority)
        out.update(engine_version=engines.version(engine), disk_gb=round(models.folder_gb(s["dir"]), 1), load_seconds=s.get("load_s"),
                   memory_gb_loaded=server.footprint_gb(s["engine_pid"]))
        _batch(1, 32)  # warm up
        cap, sweep = mrm.capacity()["ram_gb"], []
        for n in steps:
            r = _batch(n)
            r["memory_gb"] = server.footprint_gb(s["engine_pid"])
            sweep.append(r)
            say(f"  {n:>3} at once: {r['tok_s']:>8.1f} tokens/s   {r['memory_gb']:.0f} GB" + ("" if r["ok"] == n else f"   ({n - r['ok']} failed)"))
            if r["ok"] < n * 0.9 or (len(sweep) > 1 and r["tok_s"] < sweep[-2]["tok_s"] * 0.9) or r["memory_gb"] > cap * 0.9:
                break
        good = [r for r in sweep if r["ok"] >= r["streams"] * 0.9]
        out.update(sweep=sweep, tok_s_single=sweep[0]["tok_s"], tok_s_peak=max(r["tok_s"] for r in good) if good else None,
                   peak_streams=max(good, key=lambda r: r["tok_s"])["streams"] if good else None)
        if server.state() is None:  # the engine fell over under load; bring it back for the checks
            s = server.start(name, engine, streams=8, pinned=False, quiet=True)
        out["prompt_tok_s"] = _prompt_speed()
        say(f"  reading a long prompt: {out['prompt_tok_s']} tokens/s")
        out["json"] = _json_check()
        out["coding"] = _coding(checks.CODING, 3000, 8)
        say(f"  JSON fields {out['json']['fields_ok']}/{out['json']['fields']}, coding {out['coding']['passed']}/{out['coding']['total']}")
        if not quick:
            out["hard"] = _coding(checks.HARD, 4000, 8)
            say(f"  hard coding {out['hard']['passed']}/{out['hard']['total']}")
    except (Exception, SystemExit) as e:
        out["error"] = str(e)[:400]
        say(f"  failed: {out['error']}")
    finally:
        server.stop()
    RESULTS.mkdir(parents=True, exist_ok=True)
    result_path(name, engine).write_text(json.dumps(out, indent=1))
    if was and was["pinned"]:
        server.start(was["model"], was["engine"], was["streams"], quiet=True)
    if cfg["share_results"] and "error" not in out:
        share(out, say)
    return out


def load_all():
    return [json.loads(f.read_text()) for f in sorted(RESULTS.glob("*.json"))] if RESULTS.exists() else []


def table(rows):
    lines = [f"{'model':<46} {'engine':<10} {'1 stream':>9} {'peak':>8} {'at':>4} {'GB':>5} {'coding':>7} {'hard':>6} {'json':>6}"]
    for r in sorted(rows, key=lambda r: -(r.get("tok_s_peak") or 0)):
        if "error" in r and "sweep" not in r:
            lines.append(f"{r['model'][:46]:<46} {r['engine']:<10} failed: {r['error'][:60]}")
            continue
        f = lambda k: f"{r[k]['passed']}/{r[k]['total']}" if k in r else "-"
        peak = max((x for x in r["sweep"] if x["tok_s"] == r.get("tok_s_peak")), key=lambda x: x["tok_s"], default={})
        j = f"{r['json']['fields_ok']}/{r['json']['fields']}" if "json" in r else "-"
        lines.append(f"{r['model'][:46]:<46} {r['engine']:<10} {r.get('tok_s_single') or 0:>9.0f} {r.get('tok_s_peak') or 0:>8.0f} {r.get('peak_streams') or 0:>4} "
                     f"{peak.get('memory_gb', 0):>5.0f} {f('coding'):>7} {f('hard'):>6} {j:>6}")
    return "\n".join(lines)


def share(result, say=print):
    """File one result as an issue on the mlr repo, through the user's own `gh` login."""
    m = result["machine"]
    title = f"bench: {result['model']} on {result['engine']} ({m['chip']}, {m['ram_gb']} GB)"
    body = "Shared by `mlr bench`. No names, paths or prompts are included.\n\n```json\n" + json.dumps(result, indent=1) + "\n```\n"
    try:
        r = subprocess.run(["gh", "issue", "create", "--repo", config.REPO, "--title", title, "--body", body, "--label", "benchmark"],
                           capture_output=True, text=True, timeout=60)
    except FileNotFoundError:
        return say("  not shared: the GitHub command `gh` is not installed.")
    say("  shared: " + r.stdout.strip() if r.returncode == 0 else "  not shared: " + (r.stderr.strip().splitlines() or ["gh failed"])[-1])

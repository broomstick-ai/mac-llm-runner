"""Models on disk: pull, list, remove, and the disk limit. A model is a Hugging Face repo name.

A model's folder is ~/.mlr/models/<org>--<repo>. GGUF repos hold many files, so name the one you want:
org/repo:file.gguf
"""
import json
import os
import re
import shutil
import time
import urllib.parse
import urllib.request
from pathlib import Path

from . import config
from .config import HOME

MODELS = HOME / "models"
UNCENSORED = re.compile(r"uncensor|abliterat|heretic|obliterat|nsfw|crack|dealign", re.I)
SKIP = (".md", ".gitattributes", ".png", ".jpg", ".bin", ".onnx", ".msgpack", ".h5")


def resolve(name):
    """A short alias, an org/repo name, or a path on disk -> (repo or None, local folder)."""
    name = config.load()["aliases"].get(name, name)
    if os.path.exists(name) and "/" in name and os.path.isabs(os.path.expanduser(name)):
        return None, Path(name).expanduser()
    if "/" not in name:
        hits = [d for d in (MODELS.iterdir() if MODELS.exists() else []) if d.name.lower().endswith("--" + name.lower())]
        if len(hits) == 1:
            return hits[0].name.replace("--", "/", 1), hits[0]
        raise SystemExit(f"mlr: '{name}' is not a model here. Use a Hugging Face name like org/repo, or set a short name: mlr config alias.{name} org/repo")
    repo = name.split(":")[0]
    return name, MODELS / repo.replace("/", "--")


def folder_gb(d):
    return sum(f.stat().st_size for f in Path(d).rglob("*") if f.is_file() and not f.is_symlink()) / 1e9


def used_gb():
    return folder_gb(MODELS) if MODELS.exists() else 0.0


def ram_gb(d):
    """Memory a model needs to load: its weights plus working room."""
    return round(folder_gb(d) * 1.08 + 2, 1)


def touch(d):
    (Path(d) / ".used").write_text(str(time.time()))


def last_used(d):
    f = Path(d) / ".used"
    return float(f.read_text()) if f.exists() else Path(d).stat().st_mtime


def local():
    out = []
    for d in sorted(MODELS.iterdir()) if MODELS.exists() else []:
        if d.is_dir() and (d / ".done").exists():
            out.append({"name": d.name.replace("--", "/", 1), "dir": d, "gb": round(folder_gb(d), 1), "used": last_used(d),
                        "pinned": (d / ".pinned").exists(), "format": "gguf" if any(d.rglob("*.gguf")) else "mlx"})
    return out


def _api(path):
    req = urllib.request.Request("https://huggingface.co/api/" + path, headers={"User-Agent": "mlr"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def files(name):
    repo, _, only = name.partition(":")
    info = _api(f"models/{repo}?blobs=true")
    out = [(s["rfilename"], s.get("size") or 0) for s in info["siblings"]]
    if only:
        out = [f for f in out if f[0] == only or not f[0].endswith(".gguf")]
        if not any(f[0] == only for f in out):
            raise SystemExit(f"mlr: {repo} has no file called {only}")
    elif sum(1 for f in out if f[0].endswith(".gguf")) > 1:
        ggufs = [f[0] for f in out if f[0].endswith(".gguf")]
        raise SystemExit(f"mlr: {repo} holds {len(ggufs)} GGUF files. Name one, for example:\n  mlr pull {repo}:{ggufs[0]}")
    return [f for f in out if not f[0].endswith(SKIP)]


def make_room(need_gb, cfg, keep=None):
    """Stay under max_disk_gb. Deletes least-recently-used models only if auto_delete is on."""
    import mrm
    limit = cfg["max_disk_gb"]
    try:
        mrm.budget("mlr", "disk_gb", limit)  # tell the machine-wide ledger what mlr may use
    except ValueError as e:
        raise SystemExit(f"mlr: {e}. Lower it with: mlr config max_disk_gb N")
    if need_gb > limit:
        raise SystemExit(f"mlr: this needs {need_gb:.1f} GB but max_disk_gb is {limit}. Raise it with: mlr config max_disk_gb {int(need_gb * 1.5)}")
    while used_gb() + need_gb > limit:
        victims = sorted((m for m in local() if not m["pinned"] and m["dir"] != keep), key=lambda m: m["used"])
        if not cfg["auto_delete"] or not victims:
            raise SystemExit(f"mlr: not enough room. {used_gb():.1f} GB used of {limit} GB and this needs {need_gb:.1f} GB.\n"
                             "Free some with `mlr rm MODEL`, raise the limit with `mlr config max_disk_gb N`, "
                             "or let mlr delete the least recently used: `mlr config auto_delete on`.")
        print(f"Deleting {victims[0]['name']} ({victims[0]['gb']} GB, least recently used) to make room.")
        shutil.rmtree(victims[0]["dir"])


def _download(url, dest, size, limit_mbps, progress):
    part = Path(str(dest) + ".part")
    have = part.stat().st_size if part.exists() else 0
    if have < size or size == 0:
        req = urllib.request.Request(url, headers={"User-Agent": "mlr", **({"Range": f"bytes={have}-"} if have else {})})
        with urllib.request.urlopen(req, timeout=60) as r, open(part, "ab" if have and r.status == 206 else "wb") as f:
            t0, sent = time.time(), 0
            while True:
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                f.write(chunk)
                sent += len(chunk)
                progress(len(chunk))
                if limit_mbps:  # sleep just enough to stay under the limit
                    ahead = sent / (limit_mbps * 1e6) - (time.time() - t0)
                    if ahead > 0:
                        time.sleep(ahead)
    part.rename(dest)


def pull(name, quiet=False, automatic=False):
    """Download a model. Resumes where it stopped. Honours the disk, network and memory limits."""
    import mrm
    cfg = config.load()
    repo, d = resolve(name)
    if repo is None or (d / ".done").exists():
        return d
    if not cfg["allow_metered"] and config.metered():
        raise SystemExit("mlr: this network is metered (a hotspot or Low Data Mode), so nothing was downloaded.\n"
                         "To download anyway: mlr config allow_metered on")
    fs = files(repo)
    total = sum(s for _, s in fs) / 1e9
    ram = mrm.capacity()["ram_gb"]
    if total * 1.08 + 2 > ram:
        raise SystemExit(f"mlr: {repo} is {total:.1f} GB and would need about {total * 1.08 + 2:.0f} GB of memory. This Mac offers {ram:g} GB.")
    done = folder_gb(d) if d.exists() else 0
    make_room(max(0.0, total - done), cfg, keep=d)
    d.mkdir(parents=True, exist_ok=True)
    state = {"got": done * 1e9, "last": 0.0}

    def progress(n):
        state["got"] += n
        if not quiet and time.time() - state["last"] > 2:
            state["last"] = time.time()
            print(f"\r  {state['got'] / 1e9:6.1f} / {total:.1f} GB", end="", flush=True)

    if not quiet:
        print(f"Downloading {repo} ({total:.1f} GB) ...")
    cap = cfg["max_download_mbps"]
    with mrm.lease(net_mbps=cap or 1, name=f"mlr pull {repo}", priority=cfg["priority_auto" if automatic else "priority_ask"]):
        base = f"https://huggingface.co/{repo.split(':')[0]}/resolve/main/"
        for fname, size in fs:
            dest = d / fname
            if dest.exists() and (size == 0 or dest.stat().st_size == size):
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            for attempt in range(30):
                try:
                    _download(base + urllib.parse.quote(fname), dest, size, cap, progress)
                    break
                except Exception as e:
                    if attempt == 29:
                        raise SystemExit(f"\nmlr: download kept failing ({e}). Run the same command again to resume.")
                    time.sleep(10)
    (d / ".done").write_text(str(time.time()))
    touch(d)
    if not quiet:
        print(f"\r  done: {folder_gb(d):.1f} GB in {d}")
    return d


def remove(name):
    _, d = resolve(name)
    if not str(d).startswith(str(MODELS)):
        raise SystemExit("mlr: that model lives outside ~/.mlr, so mlr will not delete it.")
    shutil.rmtree(d, ignore_errors=True)


def search(words, limit=15):
    """Popular MLX builds on Hugging Face that fit this Mac's memory."""
    import mrm
    cfg = config.load()
    ram = mrm.capacity()["ram_gb"]
    q = urllib.parse.urlencode({"search": " ".join(words), "filter": "mlx", "sort": "downloads", "direction": -1, "limit": 60, "full": "false"})
    out = []
    for m in _api("models?" + q):
        if m.get("pipeline_tag") not in (None, "text-generation", "image-text-to-text"):
            continue
        if UNCENSORED.search(m["id"]) and not cfg["show_uncensored"]:
            continue
        out.append({"name": m["id"], "downloads": m.get("downloads", 0)})
        if len(out) >= limit:
            break
    return out, ram

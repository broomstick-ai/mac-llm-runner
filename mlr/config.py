"""Settings live in one JSON file, ~/.mlr/config.json. Every key has a default here."""
import json
import os
import subprocess
from pathlib import Path

HOME = Path(os.environ.get("MLR_HOME", Path.home() / ".mlr"))
REPO = "broomstick-ai/mac-llm-runner"

DEFAULTS = {
    "port": 8800,                # where `mlr serve` listens; always the same, whatever the engine
    "engine": "mlx-lm",          # engine used when you do not name one
    "streams": 8,                # how many requests a server decodes together
    "max_disk_gb": 100,          # mlr never lets ~/.mlr/models grow past this
    "max_download_mbps": 0,      # download speed limit in MB/s; 0 means no limit
    "allow_metered": False,      # download on a hotspot or a Low Data Mode network
    "auto_bench": False,         # benchmark models on disk when the machine is idle
    "auto_download": False,      # ...and fetch popular new models to benchmark
    "auto_delete": False,        # ...and delete the least recently used model when the disk limit is hit
    "idle_minutes": 10,          # how long the keyboard and mouse must be quiet before automatic work starts
    "share_results": False,      # file each benchmark result as an issue on the mlr repo
    "show_uncensored": False,
    "priority_serve": 10,
    "priority_ask": 5,
    "priority_bench": 1,
    "priority_auto": 0,
    "aliases": {},               # short names you choose: {"qwen4": "mlx-community/Qwen4-35B-A3B-4bit"}
}
HIDDEN = ("show_uncensored",)    # work, but are not listed by `mlr config`


def load():
    cfg = dict(DEFAULTS)
    f = HOME / "config.json"
    if f.exists():
        cfg.update(json.loads(f.read_text()))
    return cfg


def save(cfg):
    HOME.mkdir(parents=True, exist_ok=True)
    (HOME / "config.json").write_text(json.dumps({k: v for k, v in cfg.items() if DEFAULTS.get(k) != v}, indent=2) + "\n")


def set_value(key, value):
    if key.startswith("alias."):
        cfg = load()
        cfg["aliases"] = dict(cfg["aliases"])
        if value in ("", "none"):
            cfg["aliases"].pop(key[6:], None)
        else:
            cfg["aliases"][key[6:]] = value
        return save(cfg)
    if key not in DEFAULTS or key == "aliases":
        raise SystemExit(f"mlr: no setting called '{key}'. Run `mlr config` to see them all.")
    kind = type(DEFAULTS[key])
    if kind is bool:
        if value.lower() not in ("on", "off", "true", "false", "yes", "no"):
            raise SystemExit(f"mlr: {key} is on or off.")
        value = value.lower() in ("on", "true", "yes")
    elif kind in (int, float):
        try:
            value = float(value) if "." in value else int(value)
        except ValueError:
            raise SystemExit(f"mlr: {key} needs a number.")
    cfg = load()
    cfg[key] = value
    save(cfg)


def machine():
    """What a benchmark result records about the computer. Nothing that identifies the owner."""
    def sh(*a):
        return subprocess.run(a, capture_output=True, text=True).stdout.strip()
    return {"chip": sh("sysctl", "-n", "machdep.cpu.brand_string"), "ram_gb": round(int(sh("sysctl", "-n", "hw.memsize") or 0) / 2**30),
            "cores": int(sh("sysctl", "-n", "hw.ncpu") or 0), "macos": sh("sw_vers", "-productVersion")}


def idle_seconds():
    out = subprocess.run(["ioreg", "-c", "IOHIDSystem"], capture_output=True, text=True).stdout
    for line in out.splitlines():
        if "HIDIdleTime" in line:
            return int(line.split("=")[1]) / 1e9
    return 0.0


_SWIFT = ('import Network; import Foundation; let m = NWPathMonitor(); let s = DispatchSemaphore(value: 0); '
          'm.pathUpdateHandler = { p in print(p.isExpensive || p.isConstrained ? "metered" : "open"); s.signal() }; '
          'm.start(queue: DispatchQueue.global()); _ = s.wait(timeout: .now() + 5)')


def metered():
    """True on a hotspot or Low Data Mode network, False on a normal one, None if macOS would not say."""
    try:
        out = subprocess.run(["swift", "-e", _SWIFT], capture_output=True, text=True, timeout=60).stdout.strip()
    except Exception:
        return None
    return {"metered": True, "open": False}.get(out)

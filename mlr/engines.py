"""Inference engines. Each one is a small recipe: how to install it, how to start it, how to talk to it.

mlr owns its engines: each is installed into its own folder under ~/.mlr/engines and never touches
anything else on the machine. To add an engine, add an entry to ENGINES.
"""
import json
import os
import shutil
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path

from .config import HOME

NOTHINK = {"chat_template_kwargs": {"enable_thinking": False}}


def _dir(name):
    return HOME / "engines" / name


def _uv(*args):
    """uv ships as a Python package, so it is always next to us."""
    subprocess.run([sys.executable, "-m", "uv", *args], check=True)


def _pip_engine(name, package, python="3.12"):
    d = _dir(name)
    _uv("venv", "--quiet", "--python", python, str(d / "venv"))
    _uv("pip", "install", "--quiet", "--python", str(d / "venv/bin/python"), package)


def _release_asset(repo, wanted):
    """Download-URL of the newest stable release asset whose name contains every word in `wanted`."""
    with urllib.request.urlopen(f"https://api.github.com/repos/{repo}/releases?per_page=15", timeout=30) as r:
        for rel in json.load(r):
            if rel.get("prerelease") or rel.get("draft"):
                continue   # stable releases only
            for a in rel["assets"]:
                if all(w in a["name"] for w in wanted) and a["name"].endswith((".tar.gz", ".tgz", ".whl")):
                    return a["browser_download_url"], a["name"], rel["tag_name"]
    raise SystemExit(f"mlr: no release of {repo} has a file matching {wanted}")


def _tar_engine(name, repo, wanted):
    d = _dir(name)
    d.mkdir(parents=True, exist_ok=True)
    url, fname, tag = _release_asset(repo, wanted)
    urllib.request.urlretrieve(url, d / fname)
    with tarfile.open(d / fname) as t:
        t.extractall(d)
    (d / fname).unlink()
    (d / "VERSION").write_text(tag)


def _find(name, binary):
    hits = sorted(_dir(name).rglob(binary))
    hits = [h for h in hits if h.is_file() and os.access(h, os.X_OK)]
    if not hits:
        raise SystemExit(f"mlr: engine '{name}' is not installed. Run: mlr engines add {name}")
    return str(hits[0])


# --- install -------------------------------------------------------------------------------------

def _install_mlx_lm():
    _pip_engine("mlx-lm", "mlx-lm")


def _install_mlx_vlm():
    _pip_engine("mlx-vlm", "mlx-vlm")


def _install_vllm_mlx():
    _pip_engine("vllm-mlx", "vllm-mlx", python="3.13")


def _install_omlx():
    url, _, tag = _release_asset("jundot/omlx", ["cp313", "macosx"])
    d = _dir("omlx")
    _uv("venv", "--quiet", "--python", "3.13", str(d / "venv"))
    _uv("pip", "install", "--quiet", "--python", str(d / "venv/bin/python"), url)
    (d / "VERSION").write_text(tag)


def _install_mlx_serve():
    _tar_engine("mlx-serve", "ddalcu/mlx-serve", ["bin", "macos", "arm64"])


def _install_llama_cpp():
    _tar_engine("llama.cpp", "ggml-org/llama.cpp", ["bin-macos-arm64"])


# --- launch --------------------------------------------------------------------------------------
# Each returns (argv, name to send as "model", extra request fields that switch thinking off).

def _launch_mlx_lm(model, port, streams):
    return ([str(_dir("mlx-lm") / "venv/bin/python"), "-m", "mlx_lm", "server", "--model", model, "--port", str(port),
             "--decode-concurrency", str(streams), "--prompt-concurrency", str(streams), "--log-level", "WARNING"], model, NOTHINK)


def _launch_mlx_vlm(model, port, streams):
    return ([str(_dir("mlx-vlm") / "venv/bin/python"), "-m", "mlx_vlm.server", "--model", model, "--host", "127.0.0.1", "--port", str(port)], model, NOTHINK)


def _launch_vllm_mlx(model, port, streams):
    return ([str(_dir("vllm-mlx") / "venv/bin/vllm-mlx"), "serve", model, "--served-model-name", "mlr", "--host", "127.0.0.1", "--port", str(port),
             "--continuous-batching", "--max-num-seqs", str(streams), "--completion-batch-size", str(streams), "--offline"], "mlr", NOTHINK)


def _launch_omlx(model, port, streams):
    d = _dir("omlx") / "models"
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    name = Path(model).name
    (d / name).symlink_to(model)
    return ([str(_dir("omlx") / "venv/bin/omlx"), "serve", "--model-dir", str(d), "--base-path", str(_dir("omlx") / "data"), "--host", "127.0.0.1",
             "--port", str(port), "--max-concurrent-requests", str(streams), "--no-cache", "--no-hf-cache", "--headless"], name, NOTHINK)


def _launch_mlx_serve(model, port, streams):
    return ([_find("mlx-serve", "mlx-serve"), "--model", model, "--serve", "--host", "127.0.0.1", "--port", str(port),
             "--max-concurrent", str(streams), "--log-file", str(HOME / "logs/mlx-serve.log")], "mlx-serve", {"enable_thinking": False})


def _launch_llama_cpp(model, port, streams):
    gguf = model if model.endswith(".gguf") else next((str(p) for p in sorted(Path(model).rglob("*.gguf"))), None)
    if not gguf:
        raise SystemExit("mlr: llama.cpp needs a GGUF file. Pull one like this: mlr pull unsloth/Qwen3.5-4B-GGUF:Qwen3.5-4B-Q4_K_M.gguf")
    return ([_find("llama.cpp", "llama-server"), "-m", gguf, "--host", "127.0.0.1", "--port", str(port), "-np", str(streams),
             "-c", str(4096 * streams), "--alias", "mlr", "--no-webui", "-ngl", "999"], "mlr", NOTHINK)


ENGINES = {
    "mlx-lm": {"about": "Apple's reference MLX server. Best batching in our tests.", "format": "mlx",
               "install": _install_mlx_lm, "launch": _launch_mlx_lm},
    "mlx-vlm": {"about": "For models that read pictures as well as text.", "format": "mlx",
                "install": _install_mlx_vlm, "launch": _launch_mlx_vlm},
    "omlx": {"about": "oMLX: MLX with its own native kernels. Fastest single stream on some models.", "format": "mlx",
             "install": _install_omlx, "launch": _launch_omlx},
    "vllm-mlx": {"about": "vLLM-style continuous batching on MLX.", "format": "mlx",
                 "install": _install_vllm_mlx, "launch": _launch_vllm_mlx},
    "mlx-serve": {"about": "Native server with no Python. Fast alone, weak past ~16 streams.", "format": "mlx",
                  "install": _install_mlx_serve, "launch": _launch_mlx_serve},
    "llama.cpp": {"about": "The GGUF engine. Runs GGUF files instead of MLX folders.", "format": "gguf",
                  "install": _install_llama_cpp, "launch": _launch_llama_cpp},
}


def installed():
    return [n for n in ENGINES if _dir(n).exists() and any(_dir(n).iterdir())]


def version(name):
    f = _dir(name) / "VERSION"
    if f.exists():
        return f.read_text().strip()
    py = _dir(name) / "venv/bin/python"
    if py.exists():
        out = subprocess.run([sys.executable, "-m", "uv", "pip", "show", "--python", str(py), name], capture_output=True, text=True).stdout
        for line in out.splitlines():
            if line.startswith("Version:"):
                return line.split()[1]
    return "?"


def add(name):
    if name not in ENGINES:
        raise SystemExit(f"mlr: no engine called '{name}'. Choose from: {', '.join(ENGINES)}")
    print(f"Installing {name} into {_dir(name)} ...", flush=True)
    shutil.rmtree(_dir(name), ignore_errors=True)
    try:
        ENGINES[name]["install"]()
    except BaseException:
        shutil.rmtree(_dir(name), ignore_errors=True)
        raise
    print(f"{name} {version(name)} installed.")


def remove(name):
    shutil.rmtree(_dir(name), ignore_errors=True)


def ensure(name):
    if name not in ENGINES:
        raise SystemExit(f"mlr: no engine called '{name}'. Choose from: {', '.join(ENGINES)}")
    if name not in installed():
        add(name)


def launch(name, model, port, streams):
    return ENGINES[name]["launch"](model, port, streams)

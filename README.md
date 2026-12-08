# mlr: mac-llm-runner

Run local language models on a Mac, through any engine, with one interface. Then measure them.

There are many ways to run a model on Apple silicon, and each has its own install, its own flags and its own quirks. `mlr` hides that. You name a model, and it is served at the same address every time, whichever engine is underneath. `mlr bench` then tells you how fast it really is on your machine, alone and in a batch.

It is one command, `mlr`, a small plugin for Claude Code, and a folder, `~/.mlr`.

## Install

```sh
curl -fsSL https://raw.githubusercontent.com/broomstick-ai/mac-llm-runner/main/install.sh | sh
```

You need an Apple-silicon Mac and Python 3.9 or newer, which Macs already have. This installs once for the whole computer, into `~/.mlr`, and adds the Claude Code plugin if Claude Code is installed. Run it again to upgrade.

Then:

```sh
mlr search qwen                              # find a model
mlr serve mlx-community/Qwen3.5-4B-4bit      # download it, install an engine, serve it
```

```
mlx-community/Qwen3.5-4B-4bit is ready on mlx-lm.
  http://127.0.0.1:8800/v1   (OpenAI-compatible; any model name works)
```

Point any OpenAI-compatible program at that address. Or, in Claude Code, say:

> set up mlr and find me the fastest coding model this Mac can run

## How it works

**Models.** A model is a Hugging Face repo name. `mlr pull` downloads it into `~/.mlr/models`, resumes if interrupted, and refuses a model that will not fit in memory. `mlr config alias.qwen mlx-community/Qwen3.5-4B-4bit` gives one a short name.

**Engines.** An engine is the program that actually runs the model. `mlr` installs each one into its own folder under `~/.mlr/engines` the first time you use it, and never touches anything else on your machine.

| Engine | What it is |
|---|---|
| `mlx-lm` | Apple's reference MLX server. The default. Best at batching in our tests. |
| `mlx-vlm` | For models that read pictures as well as text. |
| `omlx` | MLX with its own native kernels. Fastest single stream on some models. |
| `vllm-mlx` | vLLM-style continuous batching on MLX. |
| `mlx-serve` | A native server with no Python. Fast alone, weak past about 16 streams. |
| `llama.cpp` | Runs GGUF files instead of MLX folders. |

**One address.** `mlr serve` always listens on port 8800. A thin layer in front of the engine accepts any `model` name and turns thinking off unless a request says `"think": true`, so a program written against one engine works against all of them.

**One model at a time.** A Mac has one GPU. `mlr` asks [mrm](https://github.com/broomstick-ai/mac-resource-manager) for the GPU and the memory before loading a model, so it waits its turn with anything else heavy on the machine, and gives both back on `mlr stop`.

**The queue.** `mlr ask` puts a question in a queue instead of needing a server already running. Highest priority goes first. Within a priority, everything for the model that is already loaded runs before `mlr` switches to another, because loading is the slow part. Questions for the same model are decoded together as one batch.

**Benchmarks.** `mlr bench MODEL` measures tokens per second for one request and for batches of 4, 16 and 64, the memory each takes, how fast a long prompt is read, and whether the answers are right on a fixed set of JSON and coding problems. `--engine all` repeats it on every engine. Results are plain JSON files in `~/.mlr/results`.

**Limits.** `mlr` never stores more than `max_disk_gb` (100 by default), can cap its download speed, and does not download on a hotspot or Low Data Mode network unless you allow it.

## Commands

| | |
|---|---|
| `mlr serve MODEL [--engine E] [--streams N]` | serve a model at `http://127.0.0.1:8800/v1` |
| `mlr stop` | stop serving, free the GPU and memory |
| `mlr ask -m MODEL "question"` | one answer through the queue (`--priority N`, `--no-wait`, `--think`) |
| `mlr queue` | what is waiting, running and finished (`--cancel ID`) |
| `mlr search WORDS` | MLX models on Hugging Face, by downloads |
| `mlr pull MODEL`, `mlr ls`, `mlr rm MODEL` | download, list, delete |
| `mlr pin MODEL` | never delete this one to make room |
| `mlr engines`, `mlr engines add NAME` | list and install engines |
| `mlr bench MODEL [--engine all] [--quick]` | benchmark |
| `mlr results`, `mlr report` | results as a table, or as a web page |
| `mlr auto on` / `off` | benchmark by itself when the Mac is idle |
| `mlr config [KEY VALUE]` | settings |
| `mlr status` | what is served, queued and stored |

For GGUF repos, which hold many files, name the one you want: `mlr pull unsloth/Qwen3.5-4B-GGUF:Qwen3.5-4B-Q4_K_M.gguf`.

## Settings

`mlr config` shows them all; `mlr config KEY VALUE` changes one.

| Setting | Default | |
|---|---|---|
| `engine` | `mlx-lm` | engine used when you do not name one |
| `streams` | 8 | requests a server decodes together |
| `port` | 8800 | where `mlr serve` listens |
| `max_disk_gb` | 100 | `mlr` never stores more models than this |
| `max_download_mbps` | 0 | download speed limit in MB/s; 0 is no limit |
| `allow_metered` | off | download on a hotspot or Low Data Mode network |
| `auto_bench` | off | set by `mlr auto on` |
| `auto_download` | off | when idle, also fetch popular models to benchmark |
| `auto_delete` | off | delete the least recently used model when the disk limit is hit |
| `idle_minutes` | 10 | quiet time before automatic work starts |
| `share_results` | off | file each benchmark result as an issue on this repo |

## Benchmarking by itself

```sh
mlr auto on
```

When the keyboard and mouse have been quiet for `idle_minutes` and nothing holds the GPU, `mlr` benchmarks the models on disk that have no result yet. It runs at the lowest priority and is never started while something else is using the GPU. With `auto_download` on it also fetches popular models that fit this Mac, and with `auto_delete` on it removes the least recently used model when it needs room. Both are off unless you turn them on, and nothing is downloaded on a metered network.

## Sharing results

Speeds differ a lot between Macs, so shared numbers are useful to everyone. If you turn on `share_results`, each finished benchmark is filed as an issue on this repo through your own `gh` login. It contains your Mac's chip, memory size and macOS version, the model, the engine and its version, and the measurements. It does not contain your name, your computer's name, any file paths or any prompts. `mlr share` sends the results you already have.

## What we measured

One Mac Studio (M5 Max, 128 GB), `mlx-lm`, 4-bit models, new tokens per second:

(The [full results page](https://claude.ai/artifact/BsMt6QLHXwGb22qAfZ6crC) has all 17 models, with coding and JSON scores.)

| Model | Alone | Best batch | at streams | Memory at best |
|---|---|---|---|---|
| LFM 2.5 1.2B | 463 | 7,712 | 256 | 11 GB |
| Qwen 3.5 4B | 157 | 1,760 | 64 | 19 GB |
| gpt-oss 20B | 131 | 2,326 | 256 | 38 GB |
| Qwen4 35B-A3B | 73 | 727 | 64 | 52 GB |
| Qwen3-Coder-Next 80B | 96 | 640 | 64 | 77 GB |
| Qwen 3.8 27B | 32 | 530 | 128 | 98 GB |

Three things held across every model:

- **Batch, do not duplicate.** One loaded model answering 64 requests at once was faster, and used less memory, than two copies sharing them.
- **The engine matters most in a batch.** At 64 requests the best engine was several times faster than the worst, on every model. For one request at a time the engines were within about 15% of each other on most models, with one exception: on Qwen4 35B-A3B, `omlx` (172 tokens/s) and `mlx-serve` (142) were about twice as fast as `mlx-lm` (82).
- **Memory per request adds up.** Each extra request in a batch costs memory, and that, not the size of the model, is usually what sets the largest batch.

## Good to know

- `mlr bench` stops whatever is being served, runs, and puts it back.
- Engines move fast. `mlr engines add NAME` again fetches the newest release.
- Everything lives in `~/.mlr`. Set `MLR_HOME` to move it.
- Apple-silicon Macs only. For image and video models there will be a separate tool.

---
name: mlr
description: Run, query and benchmark local language models on this Mac (the `mlr` command). Use it when the user wants to run a model locally, asks which local model or engine is fastest or best for a job, wants to benchmark a model, or asks to set up mlr.
---

# mlr: local language models on this Mac

`mlr` is a command you run in Bash. It downloads models, installs inference engines, serves one model at a time on a fixed port, and benchmarks. It takes the GPU and memory through `mrm`, so it waits its turn with everything else on the machine.

## Setting up (the first time the user asks for mlr)

1. Run `mlr status`. If the command is missing, give the user the install line from the README; do not improvise an install.
2. Ask the user ONE question, in plain words, and wait for the answer:
   "When you benchmark a model, do you want the result shared publicly as an issue on the mlr GitHub repo? It contains your Mac's chip, memory and macOS version, the model and engine, and the numbers. No names, paths or prompts."
   - Yes: `mlr config share_results on` (sharing needs the `gh` command, logged in).
   - No or no answer: leave it off. Do not ask again.
3. Do not change any other setting unless the user asks. In particular, never turn on `auto_download`, `auto_delete` or `allow_metered` on your own.

## Everyday use

```
mlr search qwen coder          # find MLX builds on Hugging Face
mlr pull org/repo              # download (resumes; refuses what will not fit in memory or on disk)
mlr serve org/repo             # http://127.0.0.1:8800/v1, OpenAI-compatible, same port for every engine
mlr ask -m org/repo "question" # one answer through the queue; loads the model if needed
mlr stop                       # free the GPU and memory
mlr status                     # what is served, queued and stored
```

- A model is a Hugging Face repo name. `mlr config alias.NAME org/repo` gives it a short name.
- The server accepts any `model` value and has thinking switched off unless the request has `"think": true`.
- Only one model is loaded at a time. `mlr serve` holds it until `mlr stop`. Tasks for other models wait meanwhile and `mlr queue` says so.
- To run many prompts, queue them all with `mlr ask --no-wait` and the same `-m`: they are decoded together as one batch, which is far faster than one at a time. Read answers with `mlr queue`.
- Higher `--priority` runs first. Within a priority, everything for the loaded model runs before mlr switches models.

## Engines

```
mlr engines                    # what exists and what is installed
mlr engines add omlx
mlr serve org/repo --engine omlx
```

An engine is installed by itself the first time it is used. `llama.cpp` runs GGUF files (`mlr pull org/repo:file.gguf`); the others run MLX folders.

## Benchmarking

```
mlr bench org/repo                 # speed alone, speed in a batch, memory, JSON and coding checks
mlr bench org/repo --engine all    # the same on every engine that can run it
mlr bench org/repo --quick         # a few minutes
mlr results                        # table of everything measured
mlr report                         # the same as a web page, ~/.mlr/report.html
```

A benchmark stops whatever is being served, runs, and puts it back. Read the results before recommending a model or engine; do not guess from memory, since speeds differ a lot by engine and batch size.

## Settings the user may ask for

```
mlr config                         # show all
mlr config max_disk_gb 200         # mlr never stores more than this
mlr config max_download_mbps 4     # download speed limit
mlr auto on                        # benchmark by itself when the Mac is idle
```

If a command says there is no room or the network is metered, tell the user what it said and which setting changes it. Do not change the setting yourself.

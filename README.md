# AFA Hot-Cache — running a 428B model like a game rental shop

**AFA (Autonomous Factory Agent)** is a solo research project: run **MiniMax-M3** (428B-parameter Mixture-of-Experts, ~23B active per token) on compute I don't own, rent or borrow it for a session, and lose nothing when the machine goes away.

It treats compute the way a PlayStation rental shop treats consoles.

| Rental shop | AFA |
|---|---|
| **Console** — rented per hour, any one will do | **Compute** — Kaggle, Azure, AWS, a laptop. Disposable. |
| **Game disc** — the same everywhere | **Model weights + agent code** — Hugging Face (weights), GitHub (code) |
| **Disc rack near the consoles** — no waiting for delivery | **Hot cache** — weights staged close to compute *before* they are needed |
| **Memory card** — your save goes with you | **State** — events, evidence, checkpoints, handoff |

The core idea is *download earlier and cache closer*, not *download faster*.

---

## Results

### 1. Kaggle (free tier, CPU inference) — works

MiniMax-M3 **IQ2_M** (`bartowski/MiniMax-M3-GGUF`), 4 GGUF shards, **145.6 GB**, served by `llama.cpp` (`-t 32`, CPU only) on a Kaggle **TPU v5e-8 VM**: 224 vCPU, ~377 GiB RAM, 164 GB `/dev/shm`. Run record: [`kaggle/results/`](kaggle/results/hotcache_run_20260906T044814Z.json), produced by [`kaggle/hotcache_runner.py`](kaggle/hotcache_runner.py).

| Stage | Measured |
|---|---|
| **Cold:** Hugging Face → `/dev/shm` hot cache | **1,599.8 s (26.7 min)**, 86–100 MB/s per shard |
| **Warm:** model already in `/dev/shm`, `llama-server` ready | **18.1 s** (4K context); **8 s** (32K context, q8 KV cache) |
| First request | **TTFT 6.17 s, 6.52 tokens/s** |
| Repeat request (prompt cache) | **TTFT 0.94 s, 6.37 tokens/s** |
| Model published once as a **Kaggle Dataset** (the "disc rack") | upload 100–138 MB/s |
| **Fresh kernel**, model read from the Dataset with mmap | **~10.6 min** to ready (18.2 min without mmap) |

Honest reading of these numbers:

- The Dataset cut a fresh-kernel start from ~27 minutes to ~11 minutes, with no re-download from Hugging Face.
- Inside a live session, restarting the server takes seconds.
- The original target (ready in 2–5 minutes from a fresh kernel) is **not met yet**. One committed run that used a larger context did not reach ready within 15 minutes, and its retry failed because the first server still held the port. That is a known bug in the notebook flow.

### 2. Azure (paid VM, CPU inference) — works, too expensive

MiniMax-M3 **Q4_K_S**, 7 shards, **234.1 GiB** on a durable managed disk that survives VM deallocation.

| Gate | Result |
|---|---|
| Durable model + checksum | PASS |
| Model load / real inference | PASS |
| `M3_ALIVE` | PASS |
| Native tool calling | PASS |
| UNKNOWN (refuse-to-invent) gate | INVALID_TRUNCATED — the harness cut the answer at 96 tokens (`finish_reason=length`); the content itself behaved correctly |
| Phase P2B | **PARTIAL** — one final run outstanding |

Lesson: a large-RAM VM left running cost more than USD 100 in two days. Every run since then is one bounded lifecycle: start → verify → test → **deallocate**.

### 3. Kaggle (2× T4 GPU) + Google Drive — blocked by the platform

Goal: keep the 234 GiB model on Google Drive and stream it into Kaggle.

- Working: rclone OAuth, reading Drive from Kaggle, `llama.cpp` built with CUDA (sm_75), both T4s detected.
- Blocked: the Kaggle container has **no `/dev/fuse`**, so `rclone mount` is impossible. `rclone cat` reads sequentially, but inference needs random access.
- The box also has 31 GiB RAM and a 20 GB disk, far below the model size.

### 4. AWS — not launched

A new account's EC2 / Spot quota increase requests were declined. The guardrail scripts (cost guard, hard stop, secret sweep) were written and reviewed, but no M3 run happened.

---

## Design principles

### The golden rule

> **GitHub defines it. Hugging Face supplies it. The State Vault remembers it. The cache accelerates it. Compute runs it.**

Five layers, five jobs. Code, model, state, cache and compute are never mixed. That separation is what lets the system die, switch machines, switch GPUs or switch clouds, and come back without losing itself.

| Layer | Architectural name | Answers | Rental-shop analogy |
|---|---|---|---|
| GitHub | **Factory Blueprint** | *How* — code, schemas, manifests, tests. Never weights or secrets | The game engine |
| Hugging Face | **Model Origin** | *What AI assets* — weights pinned by revision and hash | The game library |
| Google Drive (the largest one, 400 GB) | **Canonical State Vault** | *Who, what is true, what happened, where did I stop* — task IDs, checkpoints, events, evidence, artifacts | The memory card: save game + player identity |
| A second, smaller Drive / Kaggle Dataset / cloud disk | **Cross-Compute Cache** | *Make it fast* — a ready copy of the weights near compute. **Cache ≠ truth** | The disc rack beside the consoles |
| Kaggle, Azure, AWS, RunPod, a local PC | **Compute Body** | *Where it runs today* | The console you rent by the hour |

### Five architecture principles

```text
Compute is disposable.
Models are replaceable.
Memory is durable.
Evidence is mandatory.
User authority is final.
```

- **Anywhere, anytime, as long as it is cheap.** Plug into whatever compute is cheapest today, then move. The factory ID, task IDs, memory, event history and checkpoints stay the same; only the compute node changes.
- **It can stop without warning, and it does not forget.** RAM, VRAM, KV cache, `/dev/shm` and temp files are not save-game state; they die with the console. Everything needed to resume is checkpointed to the State Vault.
- **Models are replaceable.** MiniMax-M3 is the first model, not the only one. Qwen, GLM or any other open-weight model can take its place through the same manifest (repo, revision, hash, shards) and the same OpenAI-compatible serving contract. Each model keeps its own license.
- **No Frankenstein.** A new machine never guesses what the old machine was doing. It reads the canonical state, verifies it, then resumes. No half-remembered state stitched together from different sessions.

The recovery path from the proposal (§28, §30):

```text
provider dies / cheaper one appears → verify checkpoint → start new provider
→ bootstrap code from GitHub → restore state from the State Vault
→ cache router finds the nearest weights → verify hash → load → continue the task
```

**Status:** the building blocks exist (`afa.memory.checkpoint`, `afa.memory.events`, `afa.handoff`, provider adapters, `afa.compute.compatibility`), and the project has moved between providers by hand (Azure → Kaggle). The proposal's recovery experiment, which kills provider A mid-task and measures `T_recovery` and `StateLoss` on provider B, **has not been run yet**. Swapping in a second model family has not been tested yet either.

## Where the idea comes from

The original AFA Hot-Cache proposal (v1.0) took its design from three places. They come from noticing the same two problems in video and in large models: latency and buffering.

1. **The PlayStation rental shop** (my own analogy). Consoles are interchangeable and can break; the game and the save file must survive. Compute is the console, the model is the game, state is the memory card, the cache is the external drive.
2. **YouTube, from both ends.**
   - *Network side:* YouTube does not stream every view from the origin. Popular content is cached close to viewers, including Google-supplied cache servers inside ISP networks ([Google Global Cache](https://support.google.com/interconnect/answer/9058809), [Google network infrastructure](https://cloud.google.com/blog/products/infrastructure/google-network-infrastructure-investments/)). AFA uses the same hierarchy for weights: origin → distributed cache → provider hot cache → RAM → inference. That is where the *download earlier, cache closer* rule comes from.
   - *Player side:* a video starts playing before the whole file has arrived. The player fetches the video as small segments, plays the first ones, and keeps a buffer of the next ones filling in the background ([adaptive bitrate streaming](https://en.wikipedia.org/wiki/Adaptive_bitrate_streaming), [DASH overview, AWS](https://docs.aws.amazon.com/whitepapers/latest/amazon-cloudfront-media/streaming-techniques-for-media.html)). In AFA, GGUF shards play the role of segments: each shard is fetched and verified on its own, a missing shard is resumed instead of restarting the whole model, and `llama.cpp` memory-maps the weights so serving can begin before every page is in RAM.
   - *Quality side:* when the connection drops, YouTube steps down to a lower resolution instead of freezing, then steps back up when it can ([adaptive bitrate streaming](https://en.wikipedia.org/wiki/Adaptive_bitrate_streaming)). AFA applies the same rule to quantization. On a slow link or a smaller machine it runs a lighter quant; on a stronger machine it runs a heavier one. Both were used in practice: **IQ2_M (145.6 GB)** on free Kaggle and **Q4_K_S (234 GiB)** on a large-RAM Azure VM. `afa.compute.compatibility` already grades a machine against a model's minimum and preferred requirements. Picking the quant **automatically** from measured bandwidth and hardware is not implemented yet. For now it is a manual choice, guided by the project rule `OPTIMIZE > REUSE > CACHE > QUANTIZE > OFFLOAD > SCALE`.
3. **Hugging Face as the model origin.** The Hub client already keeps a local cache so the same file is not downloaded twice ([cache guide](https://huggingface.co/docs/huggingface_hub/main/en/guides/manage-cache)), and Xet storage adds chunk-level deduplication ([Xet docs](https://huggingface.co/docs/hub/xet/deduplication)). AFA does not reinvent this. It builds a multi-provider cache hierarchy on top of it, with an explicit hit ratio `H = D_cached / D_required` per shard.

## Related work

AFA is a solo, free-tier experiment. Larger teams have studied the same problems, and these projects are worth reading next to it:

| Project | What it does | How AFA differs |
|---|---|---|
| [SkyPilot](https://github.com/skypilot-org/skypilot) / SkyServe (UC Berkeley) | Runs AI jobs on the cheapest available cloud, with spot-instance auto-recovery | AFA has no paid multi-cloud account pool. It targets free notebooks plus consumer storage (Drive, Kaggle Datasets) |
| [SpotServe](https://github.com/Hsword/SpotServe) (ASPLOS '24) | Distributed LLM serving on preemptible GPU instances, with migration on preemption | AFA is single-node, CPU-only, GGUF |
| [ServerlessLLM](https://arxiv.org/abs/2401.14351) (OSDI '24) | Multi-tier checkpoint loading, live migration, locality-aware scheduling to cut cold starts | Same cold-start problem; AFA works at shard level with `llama.cpp` instead of a custom checkpoint format |
| [NVIDIA Run:ai Model Streamer](https://github.com/run-ai/runai-model-streamer) | Streams safetensors weights from object storage straight into GPU memory | AFA stages GGUF shards into a cache first, because its storage (Drive) cannot be mounted on Kaggle |
| [Petals](https://github.com/bigscience-workshop/petals) | Runs 100B+ models across volunteers' GPUs, BitTorrent-style | AFA keeps the whole model on one machine and moves that machine instead |

## Built with

- [MiniMax-M3](https://huggingface.co/MiniMaxAI/MiniMax-M3) by MiniMax — MiniMax Community License (non-commercial)
- [bartowski/MiniMax-M3-GGUF](https://huggingface.co/bartowski/MiniMax-M3-GGUF) — the IQ2_M quantization used on Kaggle
- [llama.cpp](https://github.com/ggml-org/llama.cpp) — CPU/CUDA inference, mmap loading, OpenAI-compatible server
- [rclone](https://rclone.org/) — Google Drive as durable storage
- Kaggle (TPU v5e-8 and 2× T4 notebooks, Datasets), Microsoft Azure, AWS

## What is in this repository

```text
afa/              Python package — deterministic control plane (no runtime deps)
  src/afa/
    providers/    one interface per "console": azure, kaggle, local_windows, generic_linux
    compute/      requirements, compatibility, migration plan — "can this console play this disc?"
    storage/      local + rclone stores, secret redaction
    memory/       SQLite schema, append-only events, evidence graph, atomic checkpoints
    budget/       spend guard and policy — the "rental meter"
    handoff/      structured handoff between agents and sessions
    p2b/          closeout rules (e.g. truncated output = INVALID, not FAIL)
kaggle/           single-file hot-cache runner (HF manifest → cache hit ratio → resume-safe fetch → serve → TTFT) + run record
tests/            73 tests (afa + runner cache logic), no network or cloud calls
scripts/afa/      Azure one-shot lifecycle, rclone bootstrap, AWS guardrails, report generators
docs/afa/         engineering notes (mostly Bahasa Indonesia)
```

Run the tests (Python 3.11+, pytest):

```bash
python -m pytest tests -q
```

## How the work was done

I run this project with several AI agents in fixed roles: one executes, another reviews, an independent verifier reruns the tests, and nothing that costs money or touches the cloud runs without my explicit approval. Each phase has written gates (`PASS / PARTIAL / INVALID / FAIL`) backed by evidence files. That is why the tables above report a truncated test as *INVALID* rather than quietly calling it a pass or a failure.

## Not included

- A license for model weights. The MIT license covers this repository's code only; every model keeps its own license.
- Model weights. Get them from Hugging Face, or use the pre-fetched [Kaggle Dataset](https://www.kaggle.com/datasets/nascool/afa-m3-iq2m-golden-20260906). MiniMax-M3 and its quantizations fall under the **MiniMax Community License (non-commercial)**.
- Credentials, `rclone.conf`, cloud account identifiers. Scripts read them from environment variables such as `AZURE_SUBSCRIPTION_ID`.

## License

Code: [MIT](LICENSE). Model weights are not part of this repository and stay under their own licenses (MiniMax-M3: MiniMax Community License, non-commercial).

## Status

Research prototype. The Kaggle path is the one that works today. Next steps:
1. Bring fresh-kernel ready time under 5 minutes, for example by prefetching the Dataset into page cache in parallel with the llama.cpp build.
2. Automate quant selection ("adaptive quality"): measure bandwidth and hardware, then start on the lightest quant that fits and step up once a heavier one is cached.
3. Close Azure P2B with one final run.
4. Move the durable model to Drive so any provider can boot it.

---

### Ringkasan (Bahasa Indonesia)

Proyek ini menjalankan MiniMax-M3 (428B MoE) dengan prinsip **rental PS**. Compute adalah konsol sewaan yang bisa dibuang kapan saja. Model adalah kaset. Cache adalah rak kaset yang diletakkan dekat konsol. State adalah memory card yang selalu dibawa. Di Kaggle gratis (TPU v5e-8, CPU saja), unduhan cold memakan 26,7 menit. Kernel baru yang membaca model dari Kaggle Dataset siap dalam sekitar 10,6 menit. Di dalam sesi yang sudah berjalan, server siap dalam 8–18 detik dengan kecepatan sekitar 6,5 token/detik. Target 2–5 menit dari kernel baru belum tercapai. Di Azure, model bisa berjalan dan memakai tool, tetapi biayanya terlalu mahal. Kegagalan di Kaggle GPU (tidak ada FUSE) dan AWS (kuota ditolak) juga dicatat apa adanya.

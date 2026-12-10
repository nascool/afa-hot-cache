# AFA — Accelerated Strategy

## Mission

Build AFA as a portable AI Factory. MiniMax M3 is the first Chief AI / Orchestrator. Azure is only a temporary compute provider, not the source of persistent state.

Target shape:

```text
M3 Chief
  ├─ Qwen Worker
  ├─ GLM Visual Worker
  ├─ Qwen Flash Fast Worker
  ├─ Scout / Refuter / QC
  ├─ Memory / Evidence / Artifacts
  └─ Provider Router: Azure / Kaggle / Local / Other
```

## Authoritative Baseline

Do not change this baseline without new evidence:

```text
VM                         = deallocated
Compute billing            = STOPPED
Durable M3 251 GB          = SAFE
Checksum                   = PASS
M3 inference               = PROVEN
M3_ALIVE                   = PASS
Native tool calling        = PASS
UNKNOWN semantic behavior  = PASS
UNKNOWN harness            = INVALID_TRUNCATED
UNKNOWN formal gate        = NOT_YET_VALIDATED
Memory smoke local         = PASS
Memory smoke Azure         = NOT_RUN / do not retest unnecessarily
P2B                        = PARTIAL
```

`UNKNOWN_GATE_FAIL` is a retired label for this baseline. The correct classification is `INVALID_TRUNCATED`, not `M3_FAILURE`, because the prior run ended with `finish_reason=length` and visible content `NOT`.

## Acceleration Principle

Prefer:

```text
LOCAL TEST > FREE COMPUTE > TEMPORARY CLOUD > PAID CLOUD
OPTIMIZE > REUSE > CACHE > QUANTIZE > OFFLOAD > SCALE
```

Do not spend cloud compute merely to repeat evidence that is already valid.

## Immediate Execution Order

```text
1. Keep Azure VM deallocated / stop billing
2. Repair UNKNOWN evaluator locally
3. Run regression tests
4. Validate P2B local reports and handoff consistency
5. Prepare MODELSTORE Drive storage plan/manifest
6. Prepare GitHub source/manifests plan
7. Only after local prep: one Azure final UNKNOWN validation
8. P2B FINAL / CLOSED if UNKNOWN formal PASS
9. Deallocate Azure
10. Enter P2C: M3 Durable Takeover
```

## Storage Strategy

Persistent state must not depend on Azure.

- GitHub: source of truth for code, schemas, configs, scripts, docs, tests, handoff, provider manifests.
- Google Drive MODELSTORE: durable AI Factory storage for memory, reports, sessions, evidence, artifacts, datasets, checkpoints, manifests, and the M3 model after verified Azure-to-Drive copy/readability.
- Azure managed disk: current durable M3 cache while it exists; costs money monthly and should not become the only long-term plan.
- `/mnt`: disposable scratch only.

## Final Azure Policy

The final Azure run must be one controlled runtime validation:

```text
start existing VM
→ mount durable model disk
→ disable/guard stale controllers
→ reuse existing M3 model and llama.cpp
→ load llama-server
→ wait health PASS
→ run UNKNOWN formal gate once with max_tokens=512
→ write immutable evidence
→ aggregate prior valid evidence
→ deallocate
```

Do not redownload. Do not re-checksum 251 GB as discovery. Do not rerun M3_ALIVE/native tool/memory just to rediscover known evidence.

## P2C Direction

After P2B closes, M3 becomes the first real AFA Chief. M3 should create and verify Qwen, GLM, and Qwen Flash agents through evidence-backed contracts, not by hand-coded architecture guesses.

The initial Chat UI should show safe reasoning summaries, not hidden raw chain-of-thought:

```text
current action
files inspected
tools used
evidence found
decision
blocker
next action
verification status
```

## Portability Prep Implementation

The concrete local portability prep artifact is `docs/afa/AFA_PORTABILITY_PREP.md` with machine-readable plans in `reports/afa/AFA_PORTABILITY_PREP.json`, `MODELSTORE_DRIVE_STORAGE_PLAN.json`, `BUSINESS_DRIVE_BOUNDARY.json`, and `GITHUB_SOURCE_MANIFEST_PLAN.json`.

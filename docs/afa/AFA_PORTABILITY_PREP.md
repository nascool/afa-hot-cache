# AFA-PORTABILITY-PREP-001 — Portable AI Factory Storage Plan

## Purpose

Lock the local portability plan before spending another Azure minute. Azure remains compute only. Durable project state must be portable across providers and recoverable without relying on one VM session.

## Authoritative State

```text
canonical_project          = <repo-root>
legacy_archive             = <legacy-project>
azure_vm                   = afa-m3-chief-01
required_vm_state_now      = PowerState/deallocated
durable_model_current      = Azure managed disk afa-m3-modelstore-01
canonical_model_path_vm    = /afa/modelstore/MiniMax-M3
model_bytes_laptop         = 0
p2b_state                  = PARTIAL
```

## Baseline to Preserve

```text
Durable M3 251 GB          PASS
Checksum                   PASS
llama.cpp                  PASS
Real inference             PROVEN
M3_ALIVE                   PASS
Native tool calling        PASS
UNKNOWN semantic behavior  PASS
UNKNOWN formal gate        NOT_YET_VALIDATED
UNKNOWN old harness        INVALID_TRUNCATED
Memory smoke local         PASS
```

The retired label `UNKNOWN_GATE_FAIL` must not be used for the current baseline. The old result was a harness truncation false negative.

## Corrected Drive Boundary

This is the canonical split:

```text
MODELSTORE Drive
└── 400 GB
    └── AFA / M3 / model / artifact / memory durable

BusinessDrive Drive
└── 100 GB
    └── data dan proyek BusinessDrive
```

These are two separate Drive targets. They are not one combined 500 GB storage pool.

| Storage | Capacity | Function |
| --- | ---: | --- |
| MODELSTORE | 400 GB | AFA, M3, model, artifacts, memory, EventStore/EvidenceGraph, handoff, AI work output |
| BusinessDrive | 100 GB | BusinessDrive business data and related projects |
| GitHub | n/a | Source code, tests, schemas, manifests, docs; not the 251 GB model or secrets |
| Azure | temporary | Compute/provider/cache only; not permanent home of the system |

## Storage Roles

### MODELSTORE Google Drive — AFA durable artifact store

Capacity: 400 GB. Intended remote alias: `modelstore` or explicit `gdrive:modelstore`, proven later by rclone dry-run and small-file round trip.

Use for:

- AFA portable state
- M3 model/artifact manifests
- memory exports
- EvidenceGraph/EventStore exports
- small and medium artifacts
- reports
- session summaries
- migration manifests
- verified MiniMax M3 model copy to MODELSTORE Drive after Azure-to-Drive auth proof and small-file round trip

Do not claim the 251 GB model is on Drive until an actual upload + remote byte/file verification has completed.

### BusinessDrive Google Drive — business/project boundary

Capacity: 100 GB. Intended for BusinessDrive project/business data only. It must not become the canonical AFA model store and must not receive MODELSTORE/AFA private state unless a future task explicitly authorizes it.

### GitHub — source and architecture truth

Use for:

- code
- schemas
- non-secret configuration
- tests
- docs
- architecture diagrams/manifests
- reproducible scripts
- handoff summaries

Never put these in GitHub:

- MiniMax M3 251 GB model files
- `.gguf`, `.safetensors`, `.bin`, model shards
- tokens, rclone config, cloud credentials
- private business/customer data
- raw chat logs containing secrets

## Local Prep Definition of Done

`AFA-PORTABILITY-PREP-001` is complete when:

1. MODELSTORE 400 GB storage plan exists as JSON.
2. BusinessDrive 100 GB boundary exists as JSON.
3. Both plans explicitly say the Drives are separate and not combined capacity.
4. GitHub source manifest policy exists as JSON.
5. A local portability bundle manifest can be produced without copying large model files or secrets.
6. Regression tests prove the denylist and storage boundaries.
7. `HANDOFF/current.json` references this task as local-prep PASS.

## What This Task Does Not Do

- No Azure VM start.
- No Drive upload.
- No rclone auth modification.
- No model download/checksum/rebuild.
- No deletion of Azure managed disk.

## Next Paid Run After This

Only after this prep is green:

```text
AFA-P2B-FINAL-001 / v3+
start VM
→ mount existing managed disk
→ load durable M3
→ UNKNOWN formal gate with max_tokens=512
→ aggregate evidence
→ write final P2B result
→ deallocate
```

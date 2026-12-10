# Autonomous Factory Agent

P0 implements the local deterministic control plane only: stable identifiers,
compute observation, SQLite state, append-only events, evidence provenance,
artifact metadata, local durable storage, atomic checkpoints, and handoff state.

P1/P2 add provider, Azure evidence, budget, durable storage, and P2B closeout policy helpers. Paths below are relative to the repository root.

## Current P2B Baseline

```text
VM                    = PowerState/deallocated
Compute billing        = STOPPED
Durable M3 251 GB      = SAFE
Checksum               = PASS
llama.cpp              = PASS
M3 inference           = PROVEN
M3_ALIVE               = PASS
Native tool calling    = PASS
UNKNOWN semantic       = PASS
UNKNOWN harness        = INVALID_TRUNCATED
UNKNOWN formal gate    = NOT_YET_VALIDATED
Memory smoke           = PASS_LOCAL_REAL_AFA_STACK
P2B                    = PARTIAL
```

The label `UNKNOWN_GATE_FAIL` must not be used for this baseline. The prior UNKNOWN gate is a harness truncation false negative: `finish_reason=length`, `completion_tokens=96`, visible content `NOT`, and reasoning content indicated correct missing-artifact behavior.

## Local Closeout Helpers

`afa.p2b.closeout` provides deterministic local policy for:

- UNKNOWN gate evaluation with `max_tokens=512` expected for the final run.
- `finish_reason == "length"` => `INVALID_TRUNCATED`, not `FAIL`.
- Effective deallocation policy: `PARTIAL + healthy server` does not automatically require deallocation.
- Real AFA memory smoke using `SQLiteStore`, `EventStore`, and `EvidenceGraph`; no dummy SQLite PASS is allowed.

Run the focused P2B closeout tests from the repository root:

```powershell
python -B -m pytest tests/afa/test_p2b_closeout.py -q
```

Run the broader AFA tests:

```powershell
python -B -m pytest tests/afa -q
```

No model runtime, Azure start, download, or cloud mutation is performed by these local tests.

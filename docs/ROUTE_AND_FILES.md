# Active Route and File Ownership

## Single Source of Truth

The active expansion package is:

```text
scripts/current_method/restart_n5_spell/
simple_append_memorax_v1_memory_event_continuation_probe_v1/
```

No QA module is part of this repository. No code imports the historical
`simple_append_memorax_v1/prompts.py` wrapper that also exposed an old
Planner/Realizer.

## Runtime Files

| File | Responsibility |
| --- | --- |
| `live.py` | CLI, preflight, frozen run root, API budgets, artifact/report writing |
| `workflow.py` | Ordered orchestration from Memory discovery through promotion and Child Add |
| `single_event_line.py` | One selected Memory event -> exactly three ordered scene plans |
| `prompts.py` | Active Planner, Realizer, semantic gate, and outline-audit prompts |
| `contracts.py` | Planner/Gate/Realizer deterministic schemas, validation, selection, materialization |
| `realizer_adherence.py` | Whole-round semantic realization audit contract and materialization |
| `scene_continuation.py` | One bounded continuation for an incomplete scene |
| `scene_replacement.py` | One bounded replacement for a failed scene |
| `promotion.py` | Promote only accepted scenes and build promotable expanded dialogue |
| `memory_context.py` | Normalize Memorax buckets and build event/person state views |
| `payloads.py` | Parent/Child Add and Bucket Search payloads |
| `client.py` | Memorax HTTP transport, `Token` auth, `X-Platform: memory` |
| `async_write.py` / `write_state.py` | Durable async Add state and visibility handling |
| `incremental_round.py` | Validate and load prior promoted dialogue for R2+ |
| `cumulative_parent.py` | Optional utility for materializing a promoted dialogue as a fresh root |
| `live_runtime.py` | Strict JSON parsing, request ledger integration, token budgets |

## Shared Files

| File | Responsibility |
| --- | --- |
| `simple_append_v1/assembly.py` | Append-only Parent+Child and multi-round assembly only |
| `core.py` | Hashing and atomic file writes |
| `ledger.py` | Crash-safe no-silent-retry request accounting |
| `live_backends.py` / `backends.py` | OpenAI-compatible Qwen transport contracts |
| `unified_dialogue_root.py` / `input_adapter.py` | Authoritative input validation and content hashing |

The published `simple_append_v1/__init__.py` exposes assembly only. It does not
include the old Simple Append Planner, Realizer, or QA Writer.

## Explicitly Excluded

The publication excludes:

```text
simple_append_memorax_v1/                 historical mixed wrapper + QA
simple_append_v1/prompts.py               historical Planner/Realizer/QA prompt file
all QA Writer / Solver / admission code
world_memory_slim_v1
diagnostic and shadow-replay probes
run roots and raw API responses
model/tokenizer weights
config.json and all API credentials
```

This exclusion is deliberate. It prevents static scans and future edits from
mistaking an old Realizer for the active expansion Realizer.

## Current Realizer Context

`workflow.py::_build_realizer_style_context` inspects recent local turns and
emits only text-free shape information:

```text
speaker
character/word/sentence counts
question/statement/exclamation ending
turn alternation and length statistics
```

`prompts.py::build_realizer_prompt` combines that shape with only the selected
materialized scene plan. Previous dialogue wording is omitted.

## Safety Boundaries

- A run root must not already exist.
- Fresh and reused Memorax namespaces are explicit CLI modes.
- Request ledger entries prevent silent response reuse and uncontrolled retry.
- Planner references and speaker identities are materialized by local code.
- Only selected candidates enter the Realizer input.
- Child is provisional until the whole-round Adherence audit passes.
- Memory Add receives actual promoted dialogue, never Planner intent.

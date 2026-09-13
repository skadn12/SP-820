# Single-Event Ordered Expansion: Zero-API Preflight

Date: 2026-08-19

## Scope

This preflight adds an opt-in contract for a round that expands one frozen
Memory event through an ordered three-scene chain. The existing global
candidate-pool workflow remains the default and no live runner was invoked.

The new contract is:

```text
one target Memory event
  -> S01 (root)
  -> S02 depends on S01
  -> S03 depends on S02
```

The program creates scene references and dependency edges. The Planner only
supplies the semantic step content. The Realizer input is therefore a clean
three-scene plan, not a pool containing unrelated events.

## Changed Files

- `single_event_line.py`: prompt, exact three-step validation, deterministic
  materialization, dependency-chain validation, and Gate adapter.
- `test_single_event_line.py`: seven zero-API contract tests.

`execute_round()` now accepts `single_event_line_mode=False` and
`single_event_target_rank=1`. The mode is opt-in and is not exposed by the
existing CLI, so existing live commands cannot silently switch modes.

No existing Planner, Gate, Realizer, Memorax, QA, or historical run was
modified or called by this preflight.

## Checks

Passed:

- one target event is present in the Planner prompt;
- exactly three steps are required;
- all three scenes retain one Memory event identity;
- scene dependencies are exactly `S01 -> S02 -> S03`;
- each later scene receives the preceding scene's `after_state` as its
  compiler-owned `before_state`;
- unknown speakers are rejected;
- repeated required transitions are rejected;
- parallel/missing dependency edges are rejected;
- canonical Parent speaker names are used instead of Memorax `user`/`assistant`
  labels;
- the existing promotion dependency-closure tests still pass.
- Gate-compatible internal step refs are unique while the real
  `memory_event_ref` remains identical across all three scenes;
- a failed first scene blocks its dependent successors in promotion;
- cross-event scene replacement is disabled in this mode.

Test command:

```text
python -m unittest \
  scripts.current_method.restart_n5_spell.simple_append_memorax_v1_memory_event_continuation_probe_v1.test_single_event_line \
  scripts.current_method.restart_n5_spell.simple_append_memorax_v1_memory_event_continuation_probe_v1.test_promotion \
  scripts.current_method.restart_n5_spell.simple_append_memorax_v1_memory_event_continuation_probe_v1.test_scene_continuation -v
```

Result: **165 related tests passed**, including the single-event chain fixture.

`compileall` and `git diff --check` also passed. The earlier package-discovery
failure from invoking `unittest discover` directly on relative-import tests
was a test invocation issue; package-qualified execution is the supported
command and passed.

## API and Data Safety

```text
Planner API calls: 0
Realizer API calls: 0
Gate API calls: 0
Memorax calls: 0
QA/Solver: 0
Historical runs modified: 0
```

## Status

The deterministic contract is integrated into `execute_round()` as an
explicitly opt-in mode. It has not replaced the current global candidate-pool
mode. The CLI still does not expose the switch; a dedicated CLI/preflight
change and one Fresh R1 approval are required before any live run.

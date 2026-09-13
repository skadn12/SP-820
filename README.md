# SP-820: Memorax-Driven Dialogue Expansion

This repository is a clean snapshot of the expansion route that has completed
an append-only round with Planner, one-call Round Realizer, whole-round
Adherence auditing, promotion, and Memorax Child write visibility.

It intentionally contains **only the active expansion route**. It does not
contain the historical `simple_append_memorax_v1` Planner/Realizer wrappers,
QA Writer, Solver, training code, old probes, run directories, model weights,
or credentials.

## Active Route

```text
Memorax Bucket Search
-> concrete person-bucket event candidates
-> deterministic single-event target selection
-> single-event-line Planner (3 ordered steps)
-> speaker/materialization/isolation checks
-> one Round Realizer
-> structural validation
-> whole-round Realizer Adherence Auditor
-> optional bounded failed-scene continuation/replacement
-> promotion
-> Child Add
-> post-write Bucket Search and visibility audit
```

The current low-cost Realizer context is:

```text
selected materialized plan
+ text-free recent turn shape
+ text-free style profile
```

It does not send the previous dialogue wording to the Realizer. The Planner's
single-event route receives the selected Memory track and canonical speaker
registry, not the full Parent transcript.

## Verified Baseline

The frozen server run used to validate this snapshot was:

```text
conversation_chronicles_episode_178392_required_participant_contract_switch_r7c_live_1
```

Observed result:

```text
status                         completed
Planner calls                  1
Round Realizer calls           1
Adherence Auditor calls        1
retries                        0
scenes                         3
new turns                      42 (14 per scene)
Adherence pass                 3/3
promoted scenes                3/3
Child Add                      verified
post-write Memory visibility   verified
```

This is evidence for the route and contract, not a claim that every future
episode or unlimited multi-round batch is already stable.

## Setup

Python 3.10 or newer is recommended.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp configs/config.example.json config.json
cp configs/memorax.credentials.example.env memorax.credentials.env
chmod 600 memorax.credentials.env
```

Fill the two local files with the remote Qwen-compatible API and Memorax
credentials. Neither file is tracked by Git.

A local tokenizer directory is required only for deterministic prompt token
accounting. Remote Qwen and Memorax calls do not require local model weights.

## Fresh R1 Preflight

Use an authoritative `unified_dialogue_root_v1` input and a fresh run root and
Memorax namespace:

```bash
python -m scripts.current_method.restart_n5_spell.simple_append_memorax_v1_memory_event_continuation_probe_v1.live \
  --input /path/to/unified_root.json \
  --run-root /path/to/new-run-root \
  --config ./config.json \
  --tokenizer /path/to/qwen-tokenizer \
  --memorax-credentials ./memorax.credentials.env \
  --memorax-user-namespace my-fresh-namespace \
  --assume-new-namespace-empty \
  --allow-insecure-memorax-http \
  --single-event-line \
  --skip-planner-semantic-gate \
  --preflight-only
```

After the zero-API preflight passes, replace `--preflight-only` with `--live`.
Do not reuse a run root. Reuse a Memorax namespace only for an explicit next
round where the prior Parent/Child writes are already verified.

## Incremental Round

For `R2+`, `--input` is the prior promoted expanded-dialogue JSON,
`--source-run-root` is the prior verified run, and the existing namespace must
be reused:

```bash
python -m scripts.current_method.restart_n5_spell.simple_append_memorax_v1_memory_event_continuation_probe_v1.live \
  --input /path/to/prior-run/promotion/promotable_expanded_dialogue.json \
  --source-run-root /path/to/prior-run \
  --run-root /path/to/new-round-run \
  --round-index 2 \
  --reuse-existing-namespace \
  --memorax-user-namespace the-same-verified-namespace \
  --config ./config.json \
  --tokenizer /path/to/qwen-tokenizer \
  --memorax-credentials ./memorax.credentials.env \
  --allow-insecure-memorax-http \
  --single-event-line \
  --skip-planner-semantic-gate \
  --preflight-only
```

Run the live command only after inspecting the preflight result.

## Tests

```bash
python -m unittest \
  scripts.current_method.restart_n5_spell.simple_append_memorax_v1_memory_event_continuation_probe_v1.test_memory_event_continuation \
  scripts.current_method.restart_n5_spell.simple_append_memorax_v1_memory_event_continuation_probe_v1.test_single_event_line \
  scripts.current_method.restart_n5_spell.simple_append_memorax_v1_memory_event_continuation_probe_v1.test_realizer_adherence \
  scripts.current_method.restart_n5_spell.simple_append_memorax_v1_memory_event_continuation_probe_v1.test_promotion \
  scripts.current_method.restart_n5_spell.simple_append_memorax_v1_memory_event_continuation_probe_v1.test_scene_continuation \
  scripts.current_method.restart_n5_spell.simple_append_memorax_v1_memory_event_continuation_probe_v1.test_scene_replacement \
  scripts.current_method.restart_n5_spell.simple_append_memorax_v1_memory_event_continuation_probe_v1.test_cumulative_parent

python -m compileall -q scripts
git diff --check
```

See [`docs/ROUTE_AND_FILES.md`](docs/ROUTE_AND_FILES.md) for file ownership and
the explicit exclusions that prevent the active route from being confused
with QA or historical expansion code.

## First B0 Training Pipeline

The branch `h4-first-training-pipeline-v1` adds
[`first_training_pipeline/`](first_training_pipeline/), a snapshot of the
first pre-training route: plan and expansion, QA generation, filtering and
difficulty, matched training data, B0 training reports, and evaluation results.
The snapshot intentionally excludes model/checkpoint weights because GitHub's
100 MB per-file limit prevents tracking them; their paths and identities remain
in the included training and evaluation reports.

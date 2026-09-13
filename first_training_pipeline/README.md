# H4 first B0 training pipeline snapshot

This directory is the reproducibility snapshot for the first training data
route, from planning and dialogue expansion through QA generation, filtering,
training-set matching, B0 training, and evaluation.

## Lineage

```text
h4_unexpanded122_memory_event_k3_v1
  -> h4_unexpanded122_qa_generation_only_v1
  -> h4_round0_b0_k3_difficulty_v1_live_1
  -> h4_round0_b0_matched_training_v1_live_2
  -> h4_round0_b0_formal_training_v1_live_1
  -> common dev/test evaluation and trained-solver re-evaluation
```

The QA generation run contains 102 roots and 3,286 candidates. The matched
training snapshot contains 386 candidates per policy (309 shared clean and 77
inclusive replacements). Training used two epochs and 193 optimizer steps per
policy. Evaluation artifacts include common dev/test results and the trained
solver re-evaluation reports.

## Contents

- `code/`: the route modules and shared trainer dependencies.
- `data/qa_generation_only/`: original QA prompts, responses, dialogue
  snapshots, and candidate records.
- `data/matched_training/`: the exact JSONL training inputs and manifests.
- `data/eval_common_test/`, `data/eval_common_dev/`, and
  `data/eval_trained_reeval/`: evaluation results and reports.
- `data/archives/`: compressed plan/expansion and difficulty runs split into
  GitHub-compatible parts. Reassemble with `cat part-* > run.tar.gz` and then
  extract with `tar -xzf`.
- `data/selection_manifest_h4_unexpanded122.json`: the selected expansion
  source manifest.

Model checkpoints and merged model weights are deliberately not included:
GitHub rejects individual files over 100 MB. Their exact source paths, hashes,
and training configuration remain in `data/training_formal/` and the evaluation
model identity reports.

All copied artifacts are historical snapshots. No live API, Solver, training,
or Memory call is performed by publishing this branch.

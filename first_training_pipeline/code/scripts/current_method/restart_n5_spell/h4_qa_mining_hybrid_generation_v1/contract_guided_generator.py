from __future__ import annotations

import json
from typing import Any, Mapping

from ..core import sha256_bytes
from .hybrid_contract import ROLES, contract_summary, expected_counts


def _dialogue(expanded: Mapping[str, Any]) -> str:
    return "\n".join(f"{x.get('turn_ref')} | {x.get('speaker')} | {x.get('text')}" for x in expanded.get("turns") or [])


def build_prompt(expanded: Mapping[str, Any], contract: Mapping[str, Any]) -> dict[str, Any]:
    summary = contract_summary(contract)
    schema = {"candidates": [{"question_type": "single_choice", "question": "...", "options": {"A": "...", "B": "...", "C": "...", "D": "..."}, "correct_option": "A", "gold": ["A"], "evidence_refs": [], "evidence_groups": {}, "reasoning_groups_used": ["before_state", "trigger"], "intent_reference": summary["intent_id"], "discriminative_variable": summary["discriminative_variable"], "hypothesized_reasoning_type": "causal", "distractor_strategy": "same_topic_wrong_relation"}]}
    prompt = "\n".join([
        "ROLE: H4 hybrid QA mining contract-guided explorer.",
        "Generate exactly 2 single_choice, 1 multi_select, and 1 ordering candidate for this intent.",
        "Use the contract as guidance, not as a hard semantic filter: you may explore subsets or alternative evidence groups.",
        "Every candidate must be structurally grounded: evidence_refs must be real turn refs and evidence_groups must be a subset of them.",
        "Do not claim semantic validation. Record reasoning_groups_used and hypothesized_reasoning_type as metadata.",
        "Single options are A-D; multi-select options A-E with list gold; ordering items I1-I4 with a permutation gold.",
        "Return JSON only with one top-level key candidates.",
        "CONTRACT GUIDANCE:", json.dumps(summary, ensure_ascii=False, indent=2),
        "OUTPUT SHAPE:", json.dumps(schema, ensure_ascii=False),
        "DIALOGUE:", _dialogue(expanded),
    ])
    return {"prompt_version": "h4_hybrid_contract_guided_v1", "prompt": prompt,
            "prompt_sha256": sha256_bytes(prompt.encode()), "expected_counts": expected_counts("contract_guided")}


def build_repair_prompt(expanded: Mapping[str, Any], contract: Mapping[str, Any], raw: Any, source: str) -> dict[str, Any]:
    base = build_prompt(expanded, contract)
    prompt = "\n".join([base["prompt"], "REPAIR THE FOLLOWING BATCH TO THE EXACT COUNTS AND STRUCTURAL SCHEMA. Preserve content where possible. SOURCE=contract_guided.", json.dumps(raw or {}, ensure_ascii=False)])
    return {**base, "prompt_version": "h4_hybrid_contract_guided_repair_v1", "prompt": prompt, "prompt_sha256": sha256_bytes(prompt.encode())}


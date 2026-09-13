"""Fresh root-specific intent, contract, and QA candidate generation."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any, Mapping

from ..core import atomic_json, atomic_text, canonical_json, sha256_bytes
from ..h4_qa_mining_hybrid_generation_v1.candidate_contract import normalize_batch
from ..h4_qa_mining_hybrid_generation_v1.contract_guided_generator import (
    build_prompt as build_guided_prompt,
    build_repair_prompt as build_guided_repair,
)
from ..h4_qa_mining_hybrid_generation_v1.free_exploration_generator import (
    build_prompt as build_free_prompt,
    build_repair_prompt as build_free_repair,
)
from ..h4_qa_mining_probe_v1.intent_contract import canonicalize_intents
from ..h4_qa_mining_probe_v1.intent_miner import build_intent_prompt
from ..h4_qa_mining_probe_v1.reasoning_contract import (
    build_reasoning_contract,
    contract_has_three_disjoint_groups,
)
from ..ledger import RequestLedger
from ..live_backends import OpenAICompatibleChallengerClient, load_challenger_config
from ..simple_append_v1.live_runtime import load_json_object_strict

from .permutation import audit_gold_rebinding, position_variants
from .validator import validate_batch


GENERATOR_TEMPERATURE = 0.1
GENERATOR_VERSION = "h4_qa_multiroot_k3_t08_fresh_generation_v1"

MINIMUM_COUNTS = {
    "single_choice": 2,
    "multi_select": 1,
    "ordering": 1,
}


def _append_feedback_context(
        prompt_spec: Mapping[str, Any], suffix: str | None,
) -> dict[str, Any]:
    """Append an isolated curriculum section while preserving prompt hashes."""
    if not suffix:
        return dict(prompt_spec)
    prompt = "\n".join((str(prompt_spec["prompt"]), str(suffix)))
    return {
        **dict(prompt_spec),
        "prompt": prompt,
        "prompt_sha256": sha256_bytes(prompt.encode()),
    }


def _call_json(*, client: OpenAICompatibleChallengerClient, ledger: RequestLedger,
               run_root: Path, request_id: str, prompt: str, max_tokens: int,
               intent: str) -> tuple[Any, str, str | None]:
    prompt_sha = sha256_bytes(prompt.encode())
    atomic_text(run_root / "raw" / "prompts" / f"{request_id}.txt", prompt)
    try:
        response = ledger.invoke(
            request_id=request_id,
            intent=intent,
            attempt=1,
            prompt_sha256=prompt_sha,
            call=lambda: client.complete(prompt=prompt, max_tokens=max_tokens, json_object=True),
            budget_class="fresh_qa_generation",
            budget_limit=10_000,
            total_budget_limit=10_000,
            request_metadata={
                "probe_version": GENERATOR_VERSION,
                "request_id": request_id,
                "temperature": GENERATOR_TEMPERATURE,
                "max_tokens": max_tokens,
            },
            backend_identity={
                "transport": "openai_compatible_challenger",
                "model": client.config.model,
                "base_url": client.config.base_url,
                "temperature": GENERATOR_TEMPERATURE,
            },
        )
    except Exception as error:
        return None, "", f"{type(error).__name__}:{error}"
    raw_text = response.raw_text
    atomic_text(run_root / "raw" / "responses" / f"{request_id}.json.txt", raw_text)
    try:
        return load_json_object_strict(raw_text), raw_text, None
    except (json.JSONDecodeError, ValueError) as error:
        return None, raw_text, f"{type(error).__name__}:{error}"


def _prefix_candidate(row: Mapping[str, Any], *, root_id: str,
                      generation_source: str) -> dict[str, Any]:
    item = dict(row)
    old_id = str(item.get("candidate_id") or "")
    item["source_candidate_id"] = old_id
    item["candidate_id"] = f"{root_id}:{old_id}"
    item["root_id"] = root_id
    item["candidate_source"] = "fresh_generated"
    item["generation_source"] = generation_source
    return item


def _accepted_candidates(normalized: Mapping[str, Any], source: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Apply the isolated probe's minimum-count rule after structural checks.

    The upstream hybrid normalizer uses exact quotas and therefore quarantines
    an entire batch when a model emits an extra row or one malformed row.  This
    probe intentionally treats those quotas as minima: structurally valid rows
    are retained, invalid rows are reported, and a repair is requested only if
    a type falls below its minimum.
    """
    rows = [dict(row) for row in normalized.get("candidates") or []
            if isinstance(row, Mapping)]
    valid_rows = [row for row in rows if row.get("schema_valid")]
    counts: dict[str, int] = {}
    for row in valid_rows:
        qtype = str(row.get("question_type") or "")
        counts[qtype] = counts.get(qtype, 0) + 1
    missing = {
        qtype: minimum - counts.get(qtype, 0)
        for qtype, minimum in MINIMUM_COUNTS.items()
        if counts.get(qtype, 0) < minimum
    }
    audit = {
        "source": source,
        "minimum_counts": dict(MINIMUM_COUNTS),
        "valid_counts": dict(sorted(counts.items())),
        "valid_candidate_count": len(valid_rows),
        "invalid_candidate_count": len(rows) - len(valid_rows),
        "missing_minimums": missing,
        "accepted": not missing,
        "policy": "minimum_per_question_type_after_structural_validation",
    }
    return valid_rows, audit


def generate_root_qa(*, expanded: Mapping[str, Any], root_dir: Path,
                     root_id: str, api_config: Path, ledger: RequestLedger,
                     client: OpenAICompatibleChallengerClient | None = None,
                     feedback_context: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Run the fixed H4 mining route once for one frozen root.

    No candidate from a historical run is read.  The optional client is only a
    test seam; live callers pass the configured Challenger client.
    """
    if client is None:
        config = load_challenger_config(api_config)
        client = OpenAICompatibleChallengerClient(replace(
            config, temperature=GENERATOR_TEMPERATURE, enable_thinking=False,
            timeout_seconds=max(180, int(config.timeout_seconds))))
    valid_refs = {str(row.get("turn_ref")) for row in expanded.get("turns") or []}
    intent_spec = build_intent_prompt(expanded)
    intent_suffix = (
        str(feedback_context.get("intent_suffix") or "")
        if isinstance(feedback_context, Mapping) else ""
    )
    intent_spec = _append_feedback_context(intent_spec, intent_suffix)
    raw_intents, intent_text, intent_error = _call_json(
        client=client, ledger=ledger, run_root=root_dir,
        request_id=f"{root_id}-intent-miner", prompt=intent_spec["prompt"],
        max_tokens=4096, intent="h4_k3_intent_miner",
    )
    atomic_text(root_dir / "raw" / "responses" / f"{root_id}-intent-miner.json.txt", intent_text)
    intent_result = canonicalize_intents(raw_intents, expanded_dialogue=expanded)
    if intent_error:
        intent_result["errors"] = sorted(set(list(intent_result.get("errors") or []) + [intent_error]))
        intent_result["valid"] = False
    atomic_json(root_dir / "intents.json", {
        "prompt": intent_spec,
        "validation": intent_result,
    })

    contracts: list[dict[str, Any]] = []
    for intent in intent_result.get("intents") or []:
        if not intent.get("valid"):
            continue
        contract = build_reasoning_contract(intent)
        contract["contract_valid"] = contract_has_three_disjoint_groups(contract)
        if contract["contract_valid"]:
            contracts.append(contract)
    atomic_json(root_dir / "reasoning_contracts.json", contracts)

    all_candidates: list[dict[str, Any]] = []
    generation_records: list[dict[str, Any]] = []
    for contract_index, contract in enumerate(contracts):
        intent_id = str(contract["intent_id"])
        slot_suffixes = (
            feedback_context.get("slot_suffixes")
            if isinstance(feedback_context, Mapping) else None
        )
        slot_suffix = ""
        if isinstance(slot_suffixes, list) and contract_index < len(slot_suffixes):
            slot_suffix = str(slot_suffixes[contract_index] or "")
        for source in ("contract_guided", "free_exploration"):
            is_guided = source == "contract_guided"
            prompt_spec = (build_guided_prompt(expanded, contract)
                           if is_guided else build_free_prompt(expanded, contract))
            prompt_spec = _append_feedback_context(prompt_spec, slot_suffix)
            request_id = f"{root_id}-{source}-generator-{intent_id}"
            raw, raw_text, parse_error = _call_json(
                client=client, ledger=ledger, run_root=root_dir,
                request_id=request_id, prompt=prompt_spec["prompt"],
                max_tokens=8192, intent="h4_k3_candidate_generator",
            )
            normalized = normalize_batch(
                raw, intent_id=intent_id, source=source,
                contract=contract, expanded=expanded,
            )
            if parse_error:
                normalized["errors"] = sorted(set(list(normalized.get("errors") or []) + [parse_error]))
                normalized["valid"] = False
            accepted_rows, acceptance = _accepted_candidates(normalized, source)
            normalized = {**normalized, "minimum_acceptance": acceptance}
            record: dict[str, Any] = {
                "intent_id": intent_id,
                "generation_source": source,
                "request_id": request_id,
                "prompt": prompt_spec,
                "validation": normalized,
            }
            generation_records.append(record)
            if not acceptance["accepted"]:
                repair_spec = (build_guided_repair(expanded, contract, raw, source)
                               if is_guided else build_free_repair(expanded, contract, raw))
                repair_spec = _append_feedback_context(repair_spec, slot_suffix)
                repair_id = f"{root_id}-{source}-repair-{intent_id}"
                repaired_raw, repaired_text, repair_error = _call_json(
                    client=client, ledger=ledger, run_root=root_dir,
                    request_id=repair_id, prompt=repair_spec["prompt"],
                    max_tokens=8192, intent="h4_k3_candidate_schema_repair",
                )
                repaired = normalize_batch(
                    repaired_raw, intent_id=intent_id, source=source,
                    contract=contract, expanded=expanded,
                )
                if repair_error:
                    repaired["errors"] = sorted(set(list(repaired.get("errors") or []) + [repair_error]))
                    repaired["valid"] = False
                repaired_rows, repaired_acceptance = _accepted_candidates(repaired, source)
                repaired = {**repaired, "minimum_acceptance": repaired_acceptance}
                generation_records.append({
                    "intent_id": intent_id,
                    "generation_source": source,
                    "request_id": repair_id,
                    "repair_of": request_id,
                    "prompt": repair_spec,
                    "validation": repaired,
                    "repair_raw_sha256": sha256_bytes(repaired_text.encode()),
                })
                normalized = repaired
                accepted_rows = repaired_rows
            if accepted_rows and (normalized.get("minimum_acceptance") or {}).get("accepted"):
                all_candidates.extend(
                    _prefix_candidate(row, root_id=root_id, generation_source=source)
                    for row in accepted_rows
                )

    atomic_json(root_dir / "candidate_generation.json", generation_records)
    atomic_json(root_dir / "candidate_pool.json", all_candidates)
    validity = validate_batch(all_candidates, valid_turn_refs=valid_refs)
    atomic_json(root_dir / "validity_audit.json", validity)
    valid_candidates = [
        candidate for candidate, audit in zip(all_candidates, validity["rows"])
        if audit["decision"] == "pass"
    ]
    atomic_json(root_dir / "candidates_valid.json", valid_candidates)

    permutation_rows: list[dict[str, Any]] = []
    permutation_errors: list[str] = []
    for candidate in valid_candidates:
        try:
            variants = position_variants(candidate)
            audit = audit_gold_rebinding(candidate, variants)
            permutation_rows.append({
                "candidate_id": candidate["candidate_id"],
                "question_type": candidate["question_type"],
                "variants": variants,
                "gold_rebinding_audit": audit,
            })
            if not audit.get("pass"):
                permutation_errors.extend(str(x) for x in audit.get("errors") or [])
        except Exception as error:
            permutation_errors.append(f"{candidate.get('candidate_id')}:{type(error).__name__}:{error}")
    atomic_json(root_dir / "permutations.json", {
        "candidate_count": len(permutation_rows),
        "gold_rebinding_errors": len(permutation_errors),
        "errors": permutation_errors,
        "rows": permutation_rows,
    })
    return {
        "status": "ready" if valid_candidates and not permutation_errors else "incomplete",
        "root_id": root_id,
        "intent_count": len(intent_result.get("intents") or []),
        "valid_contract_count": len(contracts),
        "candidate_count": len(all_candidates),
        "valid_candidate_count": len(valid_candidates),
        "generation_source": "fresh_generated",
        "candidate_generation_calls": len(generation_records),
        "gold_rebinding_errors": len(permutation_errors),
        "intent_errors": list(intent_result.get("errors") or []),
        "permutation_errors": permutation_errors,
    }

"""Memory-event continuation orchestration; no QA or state ledger."""

from __future__ import annotations

import time
from copy import deepcopy
import re
from typing import Any, Callable, Mapping, Protocol, Sequence

from ..simple_append_v1.assembly import (
    append_expansion_round,
    assemble_expanded_dialogue,
    validate_appended_round,
    validate_expanded_dialogue,
)
from .async_write import DEFAULT_POLL_DELAYS_SECONDS, MemoraxAsyncWriteError, submit_add_and_wait
from .client import MemoraxContractError, MemoraxTransportError
from .context import build_fresh_r1_context
from .incremental_round import build_incremental_context
from .contracts import (
    build_event_candidates,
    build_person_event_candidates,
    build_speaker_registry,
    build_semantic_gate_context,
    compile_planner_output,
    materialize_planner_output,
    materialize_planner_speaker_refs,
    materialize_verified_tracks,
    materialize_memory_only_tracks,
    normalize_realizer_output,
    validate_planner_outline_distinctness,
    validate_planner_outline_semantic_output,
    select_ranked_legal_candidate_set,
    validate_realizer_plan_isolation,
    validate_event_verifier_output,
    validate_planner_output,
    validate_planner_repair_output,
    validate_semantic_gate_output,
)
from .realizer_adherence import (
    build_adherence_auditor_input,
    build_adherence_auditor_prompt,
    validate_and_materialize_adherence_audit,
)
from .scene_continuation import (
    build_scene_continuation_prompt,
    build_scene_continuation_request,
    materialize_scene_continuation_output,
    merge_scene_continuations,
)
from .scene_replacement import (
    build_scene_replacement_prompt,
    build_scene_replacement_request,
    materialize_replacement_plan,
    materialize_scene_replacement_output,
    merge_scene_replacement,
)
from .promotion import build_promotable_child, validate_promotable_child
from .memory_context import (
    audit_bucket_delta_visibility,
    compile_memory_overview,
    compile_global_memory_state_view,
    normalize_bucket_snapshot,
)
from .payloads import build_add_intent, build_bucket_search_payload
from .prompts import (
    build_planner_prompt,
    build_planner_candidate_repair_prompt,
    build_event_verifier_prompt,
    build_realizer_prompt,
    build_planner_outline_semantic_prompt,
    build_semantic_continuation_gate_prompt,
)
from .write_state import apply_visibility_result
from .single_event_line import (
    build_gate_compatible_plan,
    build_single_event_line_prompt,
    materialize_single_event_line_plan,
    validate_materialized_single_event_line,
    validate_single_event_gate_plan,
    validate_single_event_line_plan,
)

class Gateway(Protocol):
    calls: list[dict[str, Any]]
    def add(self, payload: Mapping[str, Any], *, request_id: str) -> dict[str, Any]: ...
    def search_buckets(self, payload: Mapping[str, Any], *, request_id: str) -> dict[str, Any]: ...
    def add_status(self, task_id: str, *, request_id: str) -> dict[str, Any]: ...

class WorkflowError(RuntimeError):
    def __init__(self, stage: str, errors: Sequence[str] = ()):
        self.stage, self.errors = str(stage), list(errors)
        super().__init__(f"memory_event_continuation_failed:{self.stage}:{','.join(self.errors)}")

def _emit(sink, name, value):
    if sink: sink(name, value)


# These are cases where retrying the same candidate is not useful: the event
# identity/current state is not trustworthy, or the candidate has no usable
# continuation. The repair call receives a fresh slot instead of retrying it.
_NON_RETRYABLE_REPAIR_MARKERS = (
    "ambiguous", "unclear", "mixed", "closed", "no natural",
    "cannot identify", "cannot verify", "identity", "unknown event",
    "unbound", "wrong actor", "unsupported", "insufficient evidence",
)
_RETRYABLE_REPAIR_MARKERS = (
    "duplicate", "already realized", "already happened", "repeat",
    "restat", "weak transition", "future-only", "over-scoped",
    "too broad", "generic", "not concrete", "not scene-completable",
)


def _candidate_repair_targets(
        *, plan: Mapping[str, Any], gate_validation: Mapping[str, Any],
        required_count: int) -> list[dict[str, Any]]:
    """Build a bounded ordered repair plan without retrying dead event lines."""
    reviews = {
        str(row.get("candidate_ref") or ""): row
        for row in gate_validation.get("normalized_candidate_reviews") or []
        if isinstance(row, Mapping)
    }
    scenes_by_ref: dict[str, Mapping[str, Any]] = {}
    for scene in plan.get("candidate_pool") or plan.get("scenes") or []:
        if not isinstance(scene, Mapping):
            continue
        event_id = str(scene.get("memory_event_id") or "")
        for index, _candidate in enumerate(
                scene.get("next_step_candidates") or [], 1):
            scenes_by_ref[f"{event_id}:C{index:02d}"] = scene

    targets: list[dict[str, Any]] = []
    rejected_refs = [str(ref) for ref in
                     gate_validation.get("rejected_candidate_refs") or []]
    for ref in rejected_refs:
        if len(targets) >= int(required_count):
            break
        review = reviews.get(ref) or {}
        reason = str(review.get("reason") or "").strip()
        reason_lc = reason.casefold()
        scene = scenes_by_ref.get(ref) or {}
        development_mode = str(scene.get("development_mode") or "")
        non_retryable = any(marker in reason_lc
                            for marker in _NON_RETRYABLE_REPAIR_MARKERS)
        retryable = (
            str(review.get("parent_relation") or "") == "REALIZED"
            or any(marker in reason_lc
                   for marker in _RETRYABLE_REPAIR_MARKERS)
        )
        if non_retryable or not retryable:
            continue
        targets.append({
            "target_ref": ref,
            "target_kind": (
                "retry_same_memory_event"
                if development_mode == "continuation"
                else "replace_new_development"),
            "reason": reason or "candidate rejected by Semantic Gate",
        })

    # A same-event retry gets a same-call fallback. If the retry is rejected,
    # the fallback can fill the slot without a second Planner request. A
    # replacement/new-development target is already a fallback and does not
    # get another retry target.
    expanded_targets: list[dict[str, Any]] = []
    for target in targets:
        expanded_targets.append(target)
        if target.get("target_kind") in {
                "retry_same_memory_event", "replace_new_development"}:
            expanded_targets.append({
                "target_ref": f"{target.get('target_ref')}:fallback",
                "target_kind": "new_development_slot",
                "reason": "fallback_if_targeted_retry_is_rejected",
            })
    targets = expanded_targets

    # If there are not enough retryable event lines, explicitly request fresh
    # developments for the remaining scene slots. These are not retries of a
    # rejected candidate and are still ordered after retryable targets.
    while len(targets) < int(required_count):
        targets.append({
            "target_ref": f"NEW_SLOT_{len(targets) + 1:02d}",
            "target_kind": "new_development_slot",
            "reason": "fill_missing_scene_slot_after_non_retryable_rejection",
        })
    return targets

def _recent(rows):
    return "\n".join(str(row.get("text") or "") for row in rows)


_REALIZER_CONTINUITY_TAIL_MAX_TURNS = 4
_REALIZER_CONTINUITY_TAIL_MAX_CHARS = 800


def _median_int(values: Sequence[int]) -> int:
    """Return a deterministic integer median without adding a statistics dependency."""
    ordered = sorted(int(value) for value in values)
    if not ordered:
        return 0
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) // 2


def _build_realizer_style_context(
        turns: Sequence[Mapping[str, Any]], *,
        max_turns: int = _REALIZER_CONTINUITY_TAIL_MAX_TURNS,
        max_chars: int = _REALIZER_CONTINUITY_TAIL_MAX_CHARS,
) -> dict[str, Any]:
    """Represent the recent tail as text-free continuity and style statistics.

    Recent text is inspected locally but never exposed to Realizer. This keeps
    speaker/turn rhythm without creating a second source for copied dialogue.
    """
    if int(max_turns) < 1 or int(max_chars) < 1:
        raise ValueError("realizer_style_context_limit_invalid")
    selected: list[Mapping[str, Any]] = []
    used_chars = 0
    for row in reversed(list(turns)):
        text = str(row.get("text") or "")
        candidate_chars = len(text)
        if selected and used_chars + candidate_chars > int(max_chars):
            break
        selected.insert(0, row)
        used_chars += candidate_chars
        if len(selected) >= int(max_turns):
            break

    recent_turns = list(turns[-24:])
    text_lengths = [len(str(row.get("text") or "")) for row in recent_turns]
    sentence_counts = [
        max(1, len([part for part in re.split(r"[.!?]+", str(
            row.get("text") or "")) if part.strip()]))
        for row in recent_turns
        if str(row.get("text") or "").strip()
    ]
    speakers = [str(row.get("speaker") or "") for row in recent_turns]
    adjacent_repeats = sum(
        left == right for left, right in zip(speakers, speakers[1:])
        if left and right)
    tail_shapes = []
    for row in selected:
        text = str(row.get("text") or "")
        sentences = [part for part in re.split(r"[.!?]+", text) if part.strip()]
        tail_shapes.append({
            "turn_ref": str(row.get("turn_id") or ""),
            "speaker": str(row.get("speaker") or ""),
            "character_count": len(text),
            "word_count": len(text.split()),
            "sentence_count": max(1, len(sentences)) if text.strip() else 0,
            "ending": ("question" if text.rstrip().endswith("?") else
                       "exclamation" if text.rstrip().endswith("!") else
                       "statement"),
        })
    return {
        "style_context_version": "realizer_continuity_shape_profile_v1",
        "selection_rule": "last_complete_turn_shapes_max_4_max_800_characters",
        "continuity_tail": {
            "turn_count": len(tail_shapes),
            "char_count": used_chars,
            "turn_shapes": tail_shapes,
            "last_speaker": tail_shapes[-1]["speaker"] if tail_shapes else "",
        },
        # These objects deliberately contain no dialogue text or story facts.
        "style_profile": {
            "source_turn_count": len(recent_turns),
            "register": "natural_informal_dialogue",
            "speaker_turn_pattern": (
                "alternating" if len(speakers) > 1 and not adjacent_repeats
                else "mixed"),
            "turn_length_characters": {
                "median": _median_int(text_lengths),
                "minimum": min(text_lengths, default=0),
                "maximum": max(text_lengths, default=0),
            },
            "sentences_per_turn_median": _median_int(sentence_counts),
        },
    }

def execute_round(*, parent: Mapping[str, Any], memorax: Gateway,
                  verifier_call: Callable, planner_call: Callable,
                  planner_repair_call: Callable | None = None,
                  semantic_gate_call: Callable,
                  realizer_call: Callable, adherence_call: Callable,
                  scene_continuation_call: Callable | None = None,
                  scene_replacement_call: Callable | None = None,
                  adherence_reaudit_call: Callable | None = None,
                  replacement_adherence_call: Callable | None = None,
                  artifact_sink=None, before_memory_request=None,
                  token_counter=None, wait_for_memory_completion=True,
                  reuse_existing_namespace: bool = False,
                  memorax_user_namespace: str | None = None,
                  assume_new_namespace_empty: bool = False,
                  memory_only_fast: bool = False,
                  event_bucket_only: bool = False,
                  round_index: int = 1,
                  prior_expanded: Mapping[str, Any] | None = None,
                  expose_complete_memory_to_planner: bool = False,
                  skip_planner_semantic_gate: bool = False,
                  realizer_style_tail_only: bool = False,
                  single_event_line_mode: bool = False,
                  single_event_target_rank: int = 1,
                  outline_semantic_call: Callable | None = None,
                  poll_delays_seconds=DEFAULT_POLL_DELAYS_SECONDS,
                  sleep_fn=time.sleep) -> dict[str, Any]:
    token_counter = token_counter or (lambda text: max(0, (len(text.encode())+3)//4))
    root_id = str(parent["root_id"])
    if int(round_index) < 1:
        raise ValueError("memory_event_round_index_invalid")
    if int(round_index) > 1 and not isinstance(prior_expanded, Mapping):
        raise ValueError("memory_event_prior_expanded_required")
    if single_event_line_mode and not memory_only_fast:
        raise ValueError("single_event_line_requires_memory_only_fast")
    tail = (build_fresh_r1_context(
        parent, token_counter=token_counter, budget_tokens=10000)
        if int(round_index) == 1 else build_incremental_context(
            parent, token_counter=token_counter, budget_tokens=10000))
    _emit(artifact_sink, "parent_context", tail)
    query = build_bucket_search_payload(
        root_id=root_id, user_namespace=memorax_user_namespace)

    def search(*, artifact_name, logical_role, request_id):
        # Artifact labels are filenames; logical roles are the frozen request
        # contract names checked immediately before an outbound call.
        if before_memory_request:
            before_memory_request(logical_role, request_id)
        value = memorax.search_buckets(query["payload"], request_id=request_id)
        snapshot = normalize_bucket_snapshot(value, root_id=root_id, user_id=query["payload"]["user_id"])
        _emit(artifact_sink, f"memory/{artifact_name}_bucket_query", query)
        _emit(artifact_sink, f"memory/{artifact_name}_bucket_snapshot", snapshot)
        return snapshot

    parent_turns = list(parent["dialogue"]["turns"])
    parent_completion = None
    parent_state: dict[str, Any] = {}
    parent_visibility_audit: dict[str, Any] | None = None
    isolation_snapshot: dict[str, Any] | None = None
    if reuse_existing_namespace:
        # Recovery is explicitly read-first: the already written Parent is
        # reused and must never be submitted a second time.
        pre_snapshot = search(
            artifact_name="recovery_pre_generation",
            logical_role="pre_generation_search",
            request_id=f"memory-event-r{int(round_index):02d}-pre-{root_id}")
        _emit(artifact_sink, "memory/parent_add_skipped", {
            "reason": "existing_namespace_reused",
            "parent_add_calls": 0,
        })
    else:
        if not assume_new_namespace_empty:
            isolation_snapshot = search(
                artifact_name="isolation", logical_role="isolation_search",
                request_id=f"memory-event-isolation-{root_id}")
            if sum(isolation_snapshot["bucket_counts"].values()):
                raise WorkflowError("memory_isolation", ["namespace_not_empty"])

        parent_sha = str(parent["dialogue"]["dialogue_hash"])
        parent_intent = build_add_intent(root_id=root_id, round_index=0,
                                         source_dialogue_sha256=parent_sha,
                                         turns=parent_turns, async_mode=True,
                                         user_namespace=memorax_user_namespace)
        _emit(artifact_sink, "memory/parent_add_intent", parent_intent)
        if before_memory_request:
            before_memory_request("parent_add", parent_intent["request_id"])
        def on_parent(state):
            parent_state.update(state)
            _emit(artifact_sink, "memory/parent_add_write_state", state)
        try:
            parent_completion = submit_add_and_wait(
                gateway=memorax, intent=parent_intent,
                before_status_request=before_memory_request,
                poll_delays_seconds=poll_delays_seconds,
                sleep_fn=sleep_fn, stage="parent_memory_add",
                on_state_change=on_parent)
        except (MemoraxAsyncWriteError, MemoraxContractError,
                MemoraxTransportError) as e:
            raise WorkflowError("parent_memory_add", [str(e)])
        _emit(artifact_sink, "memory/parent_add_completion", parent_completion)
        pre_snapshot = search(
            artifact_name="pre_generation", logical_role="pre_generation_search",
            request_id=f"memory-event-pre-{root_id}")
        if isolation_snapshot is not None:
            parent_visibility_audit = audit_bucket_delta_visibility(
                isolation_snapshot, pre_snapshot)
            parent_state = apply_visibility_result(
                parent_state,
                visible=bool(parent_visibility_audit["bucket_visibility_verified"]),
            )
            _emit(artifact_sink, "memory/parent_visibility_audit",
                  parent_visibility_audit)
            _emit(artifact_sink, "memory/parent_add_write_state", parent_state)
    pre_overview=compile_memory_overview(pre_snapshot, recent_dialogue_text=_recent(parent_turns))
    _emit(artifact_sink,"memory/pre_generation_overview",pre_overview)
    global_memory_state_view = compile_global_memory_state_view(pre_snapshot)
    _emit(artifact_sink, "memory/global_state_view", global_memory_state_view)
    memory_source_mode = "verified_tracks" if not memory_only_fast else "person_bucket"
    if memory_only_fast and event_bucket_only:
        candidates = build_event_candidates(
            pre_overview, person_events_only=True)
        memory_source_mode = "event_bucket_only"
    elif memory_only_fast:
        candidates = build_person_event_candidates(pre_overview)
        if not candidates:
            # A broad person [event @recent] roll-up is not a selectable event.
            # Use concrete event-bucket keys as a deterministic fallback rather
            # than inventing a person-to-event binding from that roll-up.
            candidates = build_event_candidates(
                pre_overview, person_events_only=True)
            memory_source_mode = "event_bucket_fallback"
    else:
        candidates = build_event_candidates(pre_overview)
    _emit(artifact_sink, "memory/event_candidates", {
        "candidates": candidates, "source_mode": memory_source_mode})

    verifier_raw = None
    if memory_only_fast:
        verifier_validation = {
            "valid": True, "mode": "memory_only_fast",
            "verified_track_count": 0, "errors": [],
        }
        verified_tracks = materialize_memory_only_tracks(
            candidates, event_bucket_only=event_bucket_only)
        _emit(artifact_sink, "event_verifier/skipped", {
            "reason": "memory_only_fast", "calls": 0,
        })
    else:
        verifier_prompt = build_event_verifier_prompt(parent=parent, candidates=candidates)
        _emit(artifact_sink, "event_verifier/prompt", verifier_prompt)
        verifier_raw = verifier_call(verifier_prompt)
        _emit(artifact_sink, "event_verifier/output", verifier_raw)
        verifier_validation = validate_event_verifier_output(
            verifier_raw, candidates=candidates, parent=parent)
        _emit(artifact_sink, "event_verifier/validation", verifier_validation)
        if not verifier_validation["valid"]:
            raise WorkflowError("event_verifier_contract", verifier_validation["errors"])
        verified_tracks = materialize_verified_tracks(
            verifier_raw, candidates=candidates, parent=parent)
    _emit(artifact_sink, "event_verifier/materialized_tracks", {
        "verified_tracks": verified_tracks,
        "event_bucket_only": bool(event_bucket_only)})
    if not verified_tracks:
        _emit(artifact_sink, "memory/event_discovery_validation", {
            "valid": False,
            "errors": ["no_concrete_memory_candidates"],
            "source_mode": memory_source_mode,
            "candidate_count": len(candidates),
        })
        raise WorkflowError("memory_event_discovery",
                            ["no_concrete_memory_candidates"])
    _emit(artifact_sink, "memory/event_discovery_validation", {
        "valid": True,
        "errors": [],
        "source_mode": memory_source_mode,
        "candidate_count": len(candidates),
        "verified_track_count": len(verified_tracks),
    })

    speaker_registry = build_speaker_registry(parent)
    _emit(artifact_sink, "planner/speaker_registry", speaker_registry)
    single_event_target = None
    if single_event_line_mode:
        target_index = int(single_event_target_rank) - 1
        if target_index < 0 or target_index >= len(verified_tracks):
            raise WorkflowError("single_event_target_selection", [
                f"target_rank_out_of_range:{single_event_target_rank}/"
                f"{len(verified_tracks)}"])
        single_event_target = deepcopy(verified_tracks[target_index])
        _emit(artifact_sink, "planner/single_event_target", {
            "selection_policy": "deterministic_verified_track_rank",
            "target_rank": int(single_event_target_rank),
            "target": single_event_target,
        })
        planner_prompt = build_single_event_line_prompt(
            target_track=single_event_target,
            speaker_registry=speaker_registry)
    else:
        planner_prompt=build_planner_prompt(
            parent=parent, memory_overview=pre_overview, candidates=candidates,
            verified_tracks=verified_tracks, memory_only_fast=memory_only_fast,
            event_bucket_only=event_bucket_only,
            memory_source_mode=memory_source_mode,
            speaker_registry=speaker_registry, strict_speaker_refs=memory_only_fast,
            expose_complete_memory=expose_complete_memory_to_planner)
    _emit(artifact_sink,"planner/prompt",planner_prompt)
    planner_raw=planner_call(planner_prompt)
    _emit(artifact_sink,"planner/output",planner_raw)
    # Every Planner route uses the shared canonical speaker materializer.  The
    # ordered single-event route is only a different scene compiler; it is not
    # allowed to bypass speaker_ref/new_people validation.
    speaker_materialization = (
        materialize_planner_speaker_refs(
            planner_raw, parent=parent, speaker_registry=speaker_registry)
        if (memory_only_fast or single_event_line_mode) else
        {"valid": True, "errors": [], "value": planner_raw,
         "speaker_registry": speaker_registry})
    # New-development candidates are a ranked pool. Quarantine a malformed
    # candidate so the local quota compiler can consider the next one; errors
    # in selected continuations remain fatal.
    if (not single_event_line_mode and
            not speaker_materialization["valid"] and memory_only_fast):
        candidate_errors = [str(error) for error in
                            speaker_materialization.get("errors") or []
                            if str(error).startswith(
                                "new_development_candidates_")]
        fatal_errors = [str(error) for error in
                        speaker_materialization.get("errors") or []
                        if not str(error).startswith(
                            "new_development_candidates_")]
        bad_indices = sorted({int(match.group(1)) - 1 for error in
                              candidate_errors
                              if (match := re.match(
                                  r"new_development_candidates_(\d+)_",
                                  error))})
        raw_candidates = list((planner_raw.get(
            "new_development_candidates") or [])
                              if isinstance(planner_raw, Mapping) else [])
        if candidate_errors and not fatal_errors and bad_indices:
            filtered_raw = deepcopy(dict(planner_raw))
            filtered_raw["new_development_candidates"] = [
                item for index, item in enumerate(raw_candidates)
                if index not in bad_indices]
            rerun = materialize_planner_speaker_refs(
                filtered_raw, parent=parent, speaker_registry=speaker_registry)
            if rerun["valid"]:
                rerun["quarantined_new_candidate_indices"] = [
                    index + 1 for index in bad_indices]
                rerun["quarantined_new_candidate_errors"] = candidate_errors
                speaker_materialization = rerun

    _emit(artifact_sink, "planner/speaker_materialization", speaker_materialization)
    if not speaker_materialization["valid"]:
        raise WorkflowError("planner_speaker_contract", speaker_materialization["errors"])
    planner_contract = speaker_materialization["value"]
    if single_event_line_mode:
        for step in planner_contract.get("steps") or []:
            if not isinstance(step, Mapping):
                continue
            # The shared materializer historically emits `participants`.
            # For the ordered-chain route the semantic contract is explicitly
            # required coverage; rename it before the route-specific validator.
            if "participants" in step and "required_participants" not in step:
                step["required_participants"] = step.pop("participants")
    validation = (validate_single_event_line_plan(
        planner_contract, target_track=single_event_target or {},
        parent_speakers=[str(row.get("speaker") or "") for row in parent_turns])
        if single_event_line_mode else validate_planner_output(
            planner_contract, candidates=candidates, parent=parent,
            verified_tracks=verified_tracks))
    _emit(artifact_sink,"planner/validation",validation)
    if not validation["valid"]: raise WorkflowError("planner_continuation",validation["errors"])
    if single_event_line_mode:
        ordered_plan = materialize_single_event_line_plan(
            planner_contract, target_track=single_event_target or {},
            round_index=round_index,
            parent_speakers=[str(row.get("speaker") or "")
                             for row in parent_turns])
        ordered_validation = validate_materialized_single_event_line(
            ordered_plan, round_index=round_index)
        _emit(artifact_sink, "planner/single_event_ordered_plan", ordered_plan)
        _emit(artifact_sink, "planner/single_event_ordered_validation",
              ordered_validation)
        if not ordered_validation["valid"]:
            raise WorkflowError("single_event_ordered_compile",
                                ordered_validation["errors"])
        planner_compiled = build_gate_compatible_plan(ordered_plan)
        gate_plan_validation = validate_single_event_gate_plan(
            planner_compiled, round_index=round_index)
        _emit(artifact_sink, "planner/single_event_gate_plan_validation",
              gate_plan_validation)
        if not gate_plan_validation["valid"]:
            raise WorkflowError("single_event_gate_compile",
                                gate_plan_validation["errors"])
    else:
        planner_compiled = compile_planner_output(
            planner_contract, candidates=candidates,
            verified_tracks=verified_tracks,
            selected_new_candidate_indices=validation.get(
                "selected_new_candidate_indices"),
            valid_new_candidate_indices=validation.get(
                "valid_new_candidate_indices"))
    _emit(artifact_sink, "planner/compiled_plan", planner_compiled)
    quota_audit = dict(planner_compiled.get("scene_quota_audit") or {})
    _emit(artifact_sink, "planner/scene_quota_audit", quota_audit)
    outline_audit = validate_planner_outline_distinctness(planner_compiled)
    _emit(artifact_sink, "planner/outline_duplicate_audit", outline_audit)
    if not outline_audit["valid"]:
        raise WorkflowError("planner_outline_duplicate", outline_audit["errors"])

    # Exact normalized duplicates are handled locally.  Lexical similarity is
    # retained only as diagnostic data; the semantic decision is delegated to
    # one compact model call after any bounded Planner repair is complete.
    outline_semantic_prompt = None
    outline_semantic_raw = None
    outline_semantic_audit = None

    gate_context = build_semantic_gate_context(
        parent=parent, candidates=candidates, plan=planner_compiled,
        memory_only_fast=memory_only_fast,
        global_memory_state_view=global_memory_state_view)
    gate_prompt = build_semantic_continuation_gate_prompt(
        gate_context=gate_context)
    _emit(artifact_sink, "semantic_gate/context", gate_context)
    _emit(artifact_sink, "semantic_gate/prompt", gate_prompt)
    if skip_planner_semantic_gate:
        # Experimental fast path: preserve the Gate implementation and its
        # artifacts, but do not make an LLM request before Realizer. The
        # deterministic materializer still chooses the first candidate per
        # scene, and the post-Realizer adherence/promotion audit remains the
        # write protection layer.
        all_candidate_refs = [
            f"{scene.get('memory_event_id')}:C{candidate_index:02d}"
            for scene in (planner_compiled.get("candidate_pool") or
                          planner_compiled.get("scenes") or [])
            if isinstance(scene, Mapping)
            for candidate_index, candidate in enumerate(
                scene.get("next_step_candidates") or [], 1)
            if isinstance(candidate, Mapping)]
        synthetic_reviews = [{
            "candidate_ref": ref,
            "decision": "pass",
            "parent_relation": "SKIPPED",
            "reason": "planner_pre_gate_skipped",
            "evidence_turn_refs": [],
        } for ref in all_candidate_refs]
        gate_output = {
            "gate_skipped": True,
            "skip_reason": "planner_pre_gate_experiment",
            "candidate_reviews": synthetic_reviews,
            "overall_decision": "accept",
        }
        gate_validation = {
            "valid": True,
            "errors": [],
            "overall_decision": "accept",
            "passed_candidate_refs": all_candidate_refs,
            "passed_candidate_count": len(all_candidate_refs),
            "minimum_pass_candidates": 3,
            "normalized_candidate_reviews": synthetic_reviews,
            "gate_skipped": True,
        }
        _emit(artifact_sink, "semantic_gate/skipped", {
            "skipped": True,
            "reason": "planner_pre_gate_experiment",
            "candidate_ref_count": len(all_candidate_refs),
        })
    else:
        gate_output = semantic_gate_call(gate_prompt)
        _emit(artifact_sink, "semantic_gate/output", gate_output)
        gate_validation = validate_semantic_gate_output(
            gate_output, plan=planner_compiled, parent=parent,
            memory_only_fast=memory_only_fast,
            global_memory_state_view=global_memory_state_view)
        _emit(artifact_sink, "semantic_gate/validation", gate_validation)
        if not gate_validation["valid"]:
            raise WorkflowError("semantic_continuation_gate_contract",
                                gate_validation["errors"])

    # A rejected candidate is never rewritten in place.  When the memory-only
    # route has too few passing candidates, one bounded Planner repair creates
    # ordered replacements. The unchanged Gate then evaluates the replacement
    # pool. Older callers without a repair callback retain the original
    # fail-fast behavior.
    # Gate-pass candidates are frozen before any repair. A replacement may
    # only fill missing scene slots; it can never displace an already passed
    # scene later in materialization.
    frozen_gate_passed_candidate_refs = list(
        gate_validation.get("passed_candidate_refs") or [])
    frozen_gate_reviews_by_ref = {
        str(row.get("candidate_ref") or ""): dict(row)
        for row in gate_validation.get("normalized_candidate_reviews") or []
        if isinstance(row, Mapping)
    }
    planner_repair_raw = None
    planner_repair_validation = None
    planner_repair_merged_validation = None
    planner_repair_prompt = None
    if (not single_event_line_mode and not skip_planner_semantic_gate and
            int(round_index) == 1 and memory_only_fast
            and planner_repair_call is not None
            and gate_validation.get("overall_decision") == "reject"
            and int(gate_validation.get("passed_candidate_count") or 0)
            < int(gate_validation.get("minimum_pass_candidates") or 3)):
        repair_needed = max(
            0,
            int(gate_validation.get("minimum_pass_candidates") or 3)
            - len(frozen_gate_passed_candidate_refs),
        )
        repair_targets = _candidate_repair_targets(
            plan=planner_compiled,
            gate_validation=gate_validation,
            required_count=repair_needed,
        )
        planner_repair_prompt = build_planner_candidate_repair_prompt(
            candidates=candidates, verified_tracks=verified_tracks,
            plan=planner_compiled, gate_validation=gate_validation,
            repair_targets=repair_targets,
            speaker_registry=speaker_registry)
        _emit(artifact_sink, "planner/repair_prompt", planner_repair_prompt)
        planner_repair_raw = planner_repair_call(planner_repair_prompt)
        _emit(artifact_sink, "planner/repair_output", planner_repair_raw)
        repair_materialization = materialize_planner_speaker_refs(
            planner_repair_raw, parent=parent,
            speaker_registry=speaker_registry)
        _emit(artifact_sink, "planner/repair_speaker_materialization",
              repair_materialization)
        if not repair_materialization["valid"]:
            raise WorkflowError("planner_candidate_repair",
                                repair_materialization["errors"])
        repair_contract = repair_materialization["value"]
        planner_repair_validation = validate_planner_repair_output(
            repair_contract, parent=parent,
            required_count=int(planner_repair_prompt.get(
                "needed_candidate_count") or 0))
        _emit(artifact_sink, "planner/repair_validation",
              planner_repair_validation)
        if not planner_repair_validation["valid"]:
            raise WorkflowError("planner_candidate_repair",
                                planner_repair_validation["errors"])
        merged_contract = deepcopy(dict(planner_contract))
        merged_candidates = list(
            merged_contract.get("new_development_candidates") or [])
        merged_candidates.extend(list(
            repair_contract.get("new_development_candidates") or []))
        merged_contract["new_development_candidates"] = merged_candidates
        merged_speaker_materialization = {
            "valid": True, "errors": [], "value": merged_contract,
            "speaker_registry": speaker_registry,
        }
        _emit(artifact_sink, "planner/repair_merged_speaker_materialization",
              merged_speaker_materialization)
        planner_repair_merged_validation = validate_planner_output(
            merged_contract, candidates=candidates, parent=parent,
            # The initial pool allows four new candidates. One bounded repair
            # may add a same-call fallback for each retryable continuation.
            verified_tracks=verified_tracks, max_new_candidates=10)
        _emit(artifact_sink, "planner/repair_merged_validation",
              planner_repair_merged_validation)
        if not planner_repair_merged_validation["valid"]:
            raise WorkflowError("planner_candidate_repair",
                                planner_repair_merged_validation["errors"])
        planner_contract = merged_contract
        validation = planner_repair_merged_validation
        planner_compiled = compile_planner_output(
            planner_contract, candidates=candidates,
            verified_tracks=verified_tracks,
            selected_new_candidate_indices=validation.get(
                "selected_new_candidate_indices"),
            valid_new_candidate_indices=validation.get(
                "valid_new_candidate_indices"))
        _emit(artifact_sink, "planner/compiled_plan_after_repair",
              planner_compiled)
        gate_context = build_semantic_gate_context(
            parent=parent, candidates=candidates, plan=planner_compiled,
            memory_only_fast=memory_only_fast,
            global_memory_state_view=global_memory_state_view)
        gate_prompt = build_semantic_continuation_gate_prompt(
            gate_context=gate_context)
        _emit(artifact_sink, "semantic_gate/repair_context", gate_context)
        _emit(artifact_sink, "semantic_gate/repair_prompt", gate_prompt)
        gate_output = semantic_gate_call(gate_prompt)
        _emit(artifact_sink, "semantic_gate/repair_output", gate_output)
        repaired_gate_validation = validate_semantic_gate_output(
            gate_output, plan=planner_compiled, parent=parent,
            memory_only_fast=memory_only_fast,
            global_memory_state_view=global_memory_state_view)
        _emit(artifact_sink, "semantic_gate/repair_validation",
              repaired_gate_validation)
        if not repaired_gate_validation["valid"]:
            raise WorkflowError("semantic_continuation_gate_contract",
                                repaired_gate_validation["errors"])

        # Preserve the initial Gate decisions. The second Gate call can audit
        # the merged pool, but it cannot revoke a previously passed scene or
        # make it lose its place to a replacement.
        repaired_refs = set(
            str(ref) for ref in
            repaired_gate_validation.get("passed_candidate_refs") or []) - set(
                frozen_gate_passed_candidate_refs)
        merged_passed = list(frozen_gate_passed_candidate_refs)
        merged_passed.extend(
            ref for ref in repaired_gate_validation.get(
                "passed_candidate_refs") or []
            if str(ref) in repaired_refs)
        gate_validation = dict(repaired_gate_validation)
        gate_validation["frozen_passed_candidate_refs"] = list(
            frozen_gate_passed_candidate_refs)
        gate_validation["passed_candidate_refs"] = merged_passed
        gate_validation["passed_candidate_count"] = len(merged_passed)
        gate_validation["overall_decision"] = (
            "pass" if len(merged_passed) >= int(
                gate_validation.get("minimum_pass_candidates") or 3)
            else "reject")
        gate_validation["realizer_allowed"] = (
            gate_validation["valid"] and
            gate_validation["overall_decision"] == "pass")
        merged_reviews = []
        for row in repaired_gate_validation.get(
                "normalized_candidate_reviews") or []:
            ref = str(row.get("candidate_ref") or "")
            merged_reviews.append(deepcopy(
                frozen_gate_reviews_by_ref.get(ref, row)))
        gate_validation["normalized_candidate_reviews"] = merged_reviews
        _emit(artifact_sink, "planner/targeted_repair_selection", {
            "attempt": 1,
            "repair_targets": repair_targets,
            "frozen_passed_candidate_refs": frozen_gate_passed_candidate_refs,
            "replacement_passed_candidate_refs": [
                str(ref) for ref in merged_passed
                if str(ref) not in set(frozen_gate_passed_candidate_refs)],
            "final_passed_candidate_refs": merged_passed,
            "retry_limit": 1,
        })

    # Review the final compiled scene set once, after any Planner repair has
    # been merged and re-gated. The prompt contains only these scene outlines.
    outline_filtered_candidate_refs: list[str] = []
    effective_passed_candidate_refs = list(
        gate_validation.get("passed_candidate_refs") or [])
    if outline_semantic_call is not None and not single_event_line_mode:
        outline_semantic_prompt = build_planner_outline_semantic_prompt(
            plan=planner_compiled)
        _emit(artifact_sink, "planner/outline_semantic_prompt",
              outline_semantic_prompt)
        if outline_semantic_prompt.get("pair_count", 0):
            outline_semantic_raw = outline_semantic_call(
                outline_semantic_prompt)
            _emit(artifact_sink, "planner/outline_semantic_output",
                  outline_semantic_raw)
            outline_semantic_audit = validate_planner_outline_semantic_output(
                outline_semantic_raw, plan=planner_compiled)
            _emit(artifact_sink, "planner/outline_semantic_validation",
                  outline_semantic_audit)
            if not outline_semantic_audit["valid"]:
                raise WorkflowError(
                    "planner_outline_semantic_contract",
                    outline_semantic_audit["errors"])
            # Duplicate/uncertain (including missing) pair reviews are
            # conflict edges, not instructions to rewrite the Planner.  Pick
            # the highest-ranked legal three-candidate set; an unreviewed
            # pair can therefore never silently pass as distinct.
            legal_selection = select_ranked_legal_candidate_set(
                effective_passed_candidate_refs,
                outline_audit=outline_semantic_audit,
                required_count=3)
            if planner_repair_raw is not None:
                missing_frozen = [
                    ref for ref in frozen_gate_passed_candidate_refs
                    if ref not in set(
                        legal_selection.get("selected_candidate_refs") or [])
                ]
                if missing_frozen:
                    raise WorkflowError(
                        "planner_outline_semantic",
                        ["frozen_pass_candidate_conflict:" + ref
                         for ref in missing_frozen])
            _emit(artifact_sink, "planner/outline_semantic_selection_audit",
                  legal_selection)
            outline_filtered_candidate_refs = list(
                legal_selection.get("blocked_candidate_refs") or [])
            effective_passed_candidate_refs = list(
                legal_selection.get("selected_candidate_refs") or [])
            if not legal_selection["valid"]:
                raise WorkflowError(
                    "planner_outline_semantic",
                    ["insufficient_legal_scene_set:" + str(
                        len(effective_passed_candidate_refs)) + "/3"] +
                    list(outline_semantic_audit.get("errors") or []))
            _emit(artifact_sink, "planner/outline_semantic_selection", {
                "blocked_candidate_refs": outline_filtered_candidate_refs,
                "gate_passed_candidate_refs": list(
                    gate_validation.get("passed_candidate_refs") or []),
                "effective_passed_candidate_refs":
                    effective_passed_candidate_refs,
            })
        else:
            outline_semantic_audit = {
                "valid": True, "overall_decision": "pass",
                "expected_pair_refs": [], "returned_pair_refs": [],
                "pair_reviews": [], "errors": [],
            }
            _emit(artifact_sink, "planner/outline_semantic_validation",
                  outline_semantic_audit)
    else:
        outline_semantic_audit = {
            "valid": True, "overall_decision": "skipped",
            "reason": ("ordered_single_event_chain"
                       if single_event_line_mode else
                       "outline_semantic_call_not_configured"),
            "expected_pair_refs": [], "returned_pair_refs": [],
            "pair_reviews": [], "errors": [],
        }
        _emit(artifact_sink, "planner/outline_semantic_validation",
              outline_semantic_audit)
    reviews_by_ref = {
        str(review.get("candidate_ref")): dict(review)
        for review in gate_validation.get("normalized_candidate_reviews") or []
        if isinstance(review, Mapping)}
    passed_refs = set(effective_passed_candidate_refs)
    selection_audit = {"events": []}
    for scene in (planner_compiled.get("candidate_pool") or
                  planner_compiled.get("scenes") or []):
        event_id = str(scene.get("memory_event_id") or "")
        candidate_rows = []
        selected_ref = None
        selected_candidate = None
        for index, candidate in enumerate(
                scene.get("next_step_candidates") or [], 1):
            candidate_ref = f"{event_id}:C{index:02d}"
            if selected_ref is None and candidate_ref in passed_refs:
                selected_ref = candidate_ref
                selected_candidate = candidate
            candidate_rows.append({
                "candidate_ref": candidate_ref,
                **dict(candidate),
                "gate_review": reviews_by_ref.get(candidate_ref),
            })
        selection_audit["events"].append({
            "memory_event_id": event_id,
            "memory_event_ref": scene.get("memory_event_ref"),
            "memory_event_key": scene.get("memory_event_key"),
            "development_mode": scene.get("development_mode"),
            "source_basis": scene.get("source_basis"),
            "new_people": scene.get("new_people"),
            "candidates": candidate_rows,
            "selected_candidate_ref": selected_ref,
            "before_state": (selected_candidate or {}).get("before_state"),
            "required_transition": (selected_candidate or {}).get(
                "required_transition"),
            "after_state": (selected_candidate or {}).get("after_state"),
            "new_development": (selected_candidate or {}).get(
                "required_transition"),
            "durable_outcome": (selected_candidate or {}).get("after_state"),
            "actor_bindings": (selected_candidate or {}).get("actor_bindings"),
            "interaction_beats": (selected_candidate or {}).get(
                "interaction_beats"),
        })
    _emit(artifact_sink, "semantic_gate/candidate_selection", selection_audit)
    if gate_validation["overall_decision"] == "reject":
        raise WorkflowError(
            "semantic_continuation_gate",
            ["insufficient_gate_pass_candidates:" + str(
                gate_validation.get("passed_candidate_count", 0)) + "/" +
             str(gate_validation.get("minimum_pass_candidates", 3))]
        )
    try:
        planned = materialize_planner_output(
            planner_compiled,
            passed_candidate_refs=effective_passed_candidate_refs)
    except (TypeError, ValueError) as error:
        raise WorkflowError("planner_materialization", [str(error)])
    _emit(artifact_sink, "planner/materialized_plan", planned)
    isolation = validate_realizer_plan_isolation(
        raw_plan=planner_compiled, materialized_plan=planned,
        passed_candidate_refs=effective_passed_candidate_refs)
    if single_event_line_mode:
        chain_validation = validate_materialized_single_event_line(
            planned, round_index=round_index)
        isolation = {
            **isolation,
            "valid": bool(isolation["valid"] and chain_validation["valid"]),
            "errors": list(isolation.get("errors") or []) + list(
                chain_validation.get("errors") or []),
            "single_event_chain_validation": chain_validation,
        }
    _emit(artifact_sink, "realizer/input_validation", isolation)
    _emit(artifact_sink, "realizer/input", planned)
    if not isolation["valid"]:
        raise WorkflowError("realizer_input_isolation", isolation["errors"])

    style_excerpt: list[Mapping[str, Any]] = []
    style_context: Mapping[str, Any] | None = None
    style_profile: Mapping[str, Any] | None = None
    if realizer_style_tail_only:
        style_context = _build_realizer_style_context(parent_turns)
        style_profile = dict(style_context["style_profile"])
        _emit(artifact_sink, "realizer/style_context", style_context)
    realizer_prompt=build_realizer_prompt(
        parent=parent, plan=planned, style_excerpt=style_excerpt,
        style_profile=style_profile,
        continuity_shape=(style_context or {}).get("continuity_tail")
        if realizer_style_tail_only else None,
        include_full_parent=not realizer_style_tail_only)
    _emit(artifact_sink,"realizer/prompt",realizer_prompt)
    realized=realizer_call(realizer_prompt)
    _emit(artifact_sink,"realizer/output",realized)
    normalized=normalize_realizer_output(
        realized, plan=planned, parent=parent, round_index=round_index)
    _emit(artifact_sink,"realizer/validation",normalized)
    if not normalized["valid"]: raise WorkflowError("realizer_adherence",normalized["errors"])
    child=normalized["child"]
    expanded = (assemble_expanded_dialogue(parent=parent, child=child)
                if int(round_index) == 1 else append_expansion_round(
                    prior_expanded=prior_expanded, child=child))
    expanded_validation = (validate_expanded_dialogue(
        expanded, parent=parent) if int(round_index) == 1 else
        validate_appended_round(expanded, prior_expanded=prior_expanded))
    _emit(artifact_sink,"child_dialogue",child); _emit(artifact_sink,"expanded_dialogue",expanded)
    _emit(artifact_sink,"expanded_dialogue_validation",expanded_validation)
    if not expanded_validation["valid"]: raise WorkflowError("child_assembly",expanded_validation["errors"])

    # The generated Child is provisional until one whole-round semantic audit
    # confirms every selected transition and durable outcome. No Memory write
    # is allowed before this gate passes.
    adherence_input = build_adherence_auditor_input(plan=planned, child=child)
    adherence_prompt = build_adherence_auditor_prompt(
        auditor_input=adherence_input)
    _emit(artifact_sink, "realizer_adherence/input", adherence_input)
    _emit(artifact_sink, "realizer_adherence/prompt", adherence_prompt)
    adherence_raw = adherence_call(adherence_prompt)
    _emit(artifact_sink, "realizer_adherence/output", adherence_raw)
    adherence_result = validate_and_materialize_adherence_audit(
        adherence_raw, plan=planned, child=child)
    _emit(artifact_sink, "realizer_adherence/audit",
          adherence_result.get("audit") or {})
    _emit(artifact_sink, "realizer_adherence/validation", adherence_result)
    if not adherence_result["valid"]:
        raise WorkflowError("realizer_adherence_audit_contract",
                            adherence_result["errors"])
    adherence_audit = adherence_result["audit"]
    initial_adherence_audit = deepcopy(adherence_audit)
    _emit(artifact_sink, "realizer_adherence/initial_audit",
          initial_adherence_audit)

    # A failed scene with correct participant bindings can be completed once
    # from its actual final turn.  Passing scenes are frozen; participant
    # drift remains quarantined because it cannot be repaired by appending
    # dialogue without changing the original actor contract.
    continuation_request = build_scene_continuation_request(
        plan=planned, child=child, adherence_audit=adherence_audit)
    _emit(artifact_sink, "scene_continuation/request", continuation_request)
    continuation_prompt = None
    continuation_raw = None
    continuation_materialization = None
    continuation_merged_child = None
    adherence_reaudit_prompt = None
    adherence_reaudit_raw = None
    adherence_reaudit_result = None
    replacement_request = None
    replacement_prompt = None
    replacement_raw = None
    replacement_materialization = None
    replacement_adherence_prompt = None
    replacement_adherence_raw = None
    replacement_adherence_result = None
    if (continuation_request["eligible_scene_count"] and
            scene_continuation_call is not None and
            adherence_reaudit_call is not None):
        _emit(artifact_sink, "scene_continuation/initial_child", child)
        _emit(artifact_sink, "scene_continuation/initial_expanded_dialogue",
              expanded)
        continuation_prompt = build_scene_continuation_prompt(
            continuation_request)
        _emit(artifact_sink, "scene_continuation/prompt", continuation_prompt)
        continuation_raw = scene_continuation_call(continuation_prompt)
        _emit(artifact_sink, "scene_continuation/output", continuation_raw)
        continuation_materialization = materialize_scene_continuation_output(
            continuation_raw, request=continuation_request, child=child)
        _emit(artifact_sink, "scene_continuation/validation",
              continuation_materialization)
        if not continuation_materialization["valid"]:
            raise WorkflowError(
                "scene_continuation_contract",
                continuation_materialization["errors"])
        continuation_merged_child = merge_scene_continuations(
            child, continuation_materialization)
        _emit(artifact_sink, "scene_continuation/merged_child",
              continuation_merged_child)
        child = continuation_merged_child
        expanded = (assemble_expanded_dialogue(
            parent=parent, child=child) if int(round_index) == 1 else
            append_expansion_round(
                prior_expanded=prior_expanded, child=child))
        expanded_validation = (validate_expanded_dialogue(
            expanded, parent=parent) if int(round_index) == 1 else
            validate_appended_round(
                expanded, prior_expanded=prior_expanded))
        _emit(artifact_sink, "scene_continuation/expanded_dialogue",
              expanded)
        _emit(artifact_sink, "scene_continuation/expanded_validation",
              expanded_validation)
        if not expanded_validation["valid"]:
            raise WorkflowError(
                "scene_continuation_assembly",
                expanded_validation["errors"])
        _emit(artifact_sink, "child_dialogue", child)
        _emit(artifact_sink, "expanded_dialogue", expanded)

        # Re-audit the merged Child once.  The second audit is the final audit
        # consumed by the unchanged promotion layer.
        adherence_reaudit_input = build_adherence_auditor_input(
            plan=planned, child=child)
        adherence_reaudit_prompt = build_adherence_auditor_prompt(
            auditor_input=adherence_reaudit_input)
        _emit(artifact_sink, "realizer_adherence/reaudit_input",
              adherence_reaudit_input)
        _emit(artifact_sink, "realizer_adherence/reaudit_prompt",
              adherence_reaudit_prompt)
        adherence_reaudit_raw = adherence_reaudit_call(
            adherence_reaudit_prompt)
        _emit(artifact_sink, "realizer_adherence/reaudit_output",
              adherence_reaudit_raw)
        adherence_reaudit_result = validate_and_materialize_adherence_audit(
            adherence_reaudit_raw, plan=planned, child=child)
        _emit(artifact_sink, "realizer_adherence/reaudit_validation",
              adherence_reaudit_result)
        if not adherence_reaudit_result["valid"]:
            raise WorkflowError(
                "realizer_adherence_reaudit_contract",
                adherence_reaudit_result["errors"])
        adherence_audit = adherence_reaudit_result["audit"]
        adherence_result = adherence_reaudit_result
        _emit(artifact_sink, "realizer_adherence/validation",
              adherence_reaudit_result)
        _emit(artifact_sink, "realizer_adherence/audit", adherence_audit)
        _emit(artifact_sink, "realizer_adherence/reaudit_audit",
              adherence_audit)
    elif continuation_request["eligible_scene_count"]:
        # Library callers that do not expose live recovery retain the previous
        # partial-promotion behavior. The live runner always supplies both
        # callbacks, so its bounded recovery path is active.
        _emit(artifact_sink, "scene_continuation/skipped", {
            "reason": "callbacks_not_configured",
            "eligible_scene_count": continuation_request["eligible_scene_count"],
        })

    # If the single continuation attempt still leaves a scene rejected, use
    # at most one unused Gate-approved candidate as a replacement.  This is a
    # different event/development, never a second retry of the failed event.
    replacement_request = ({
        "request_version": "scene_replacement_request_v1",
        "selected_replacement": None,
        "eligible_scene_count": 0,
        "reason": "single_event_line_forbids_cross_event_replacement",
    } if single_event_line_mode else build_scene_replacement_request(
        raw_plan=planner_compiled,
        materialized_plan=planned,
        child=child,
        adherence_audit=adherence_audit,
        passed_candidate_refs=gate_validation.get("passed_candidate_refs") or [],
        outline_conflict_edges=list(
            (outline_semantic_audit or {}).get("conflict_edges") or []),
    ))
    _emit(artifact_sink, "scene_replacement/request", replacement_request)
    if (replacement_request.get("selected_replacement") is not None and
            scene_replacement_call is not None and
            replacement_adherence_call is not None):
        replacement_prompt = build_scene_replacement_prompt(replacement_request)
        _emit(artifact_sink, "scene_replacement/prompt", replacement_prompt)
        replacement_raw = scene_replacement_call(replacement_prompt)
        _emit(artifact_sink, "scene_replacement/output", replacement_raw)
        replacement_materialization = materialize_scene_replacement_output(
            replacement_raw, request=replacement_request)
        _emit(artifact_sink, "scene_replacement/validation",
              replacement_materialization)
        if not replacement_materialization["valid"]:
            raise WorkflowError("scene_replacement_contract",
                                replacement_materialization["errors"])
        planned = materialize_replacement_plan(planned, replacement_request)
        _emit(artifact_sink, "planner/materialized_plan_after_replacement", planned)
        child = merge_scene_replacement(child, replacement_materialization)
        expanded = (assemble_expanded_dialogue(
            parent=parent, child=child) if int(round_index) == 1 else
            append_expansion_round(
                prior_expanded=prior_expanded, child=child))
        expanded_validation = (validate_expanded_dialogue(
            expanded, parent=parent) if int(round_index) == 1 else
            validate_appended_round(
                expanded, prior_expanded=prior_expanded))
        _emit(artifact_sink, "scene_replacement/child_dialogue", child)
        _emit(artifact_sink, "scene_replacement/expanded_dialogue", expanded)
        _emit(artifact_sink, "scene_replacement/expanded_validation",
              expanded_validation)
        if not expanded_validation["valid"]:
            raise WorkflowError("scene_replacement_assembly",
                                expanded_validation["errors"])

        # The replacement must receive its own final audit.  It is the only
        # audit after replacement; a failed replacement is quarantined with no
        # further retry.
        replacement_adherence_input = build_adherence_auditor_input(
            plan=planned, child=child)
        replacement_adherence_prompt = build_adherence_auditor_prompt(
            auditor_input=replacement_adherence_input)
        _emit(artifact_sink, "scene_replacement/adherence_input",
              replacement_adherence_input)
        _emit(artifact_sink, "scene_replacement/adherence_prompt",
              replacement_adherence_prompt)
        replacement_adherence_raw = replacement_adherence_call(
            replacement_adherence_prompt)
        _emit(artifact_sink, "scene_replacement/adherence_output",
              replacement_adherence_raw)
        replacement_adherence_result = validate_and_materialize_adherence_audit(
            replacement_adherence_raw, plan=planned, child=child)
        _emit(artifact_sink, "scene_replacement/adherence_validation",
              replacement_adherence_result)
        if not replacement_adherence_result["valid"]:
            raise WorkflowError(
                "scene_replacement_adherence_contract",
                replacement_adherence_result["errors"])
        adherence_audit = replacement_adherence_result["audit"]
        adherence_result = replacement_adherence_result
        _emit(artifact_sink, "realizer_adherence/audit", adherence_audit)
    elif replacement_request.get("selected_replacement") is not None:
        _emit(artifact_sink, "scene_replacement/skipped", {
            "reason": "replacement_callbacks_not_configured",
        })

    # A whole-round Auditor still judges every scene.  Promotion is a second,
    # deterministic layer: it keeps only passing scenes that can be appended
    # without explicit dependency or exact/normalised duplicate violations.
    promotion_result = build_promotable_child(
        parent=parent, plan=planned, child=child,
        adherence_audit=adherence_audit)
    _emit(artifact_sink, "promotion/audit",
          promotion_result.get("audit") or {})
    _emit(artifact_sink, "promotion/validation", promotion_result)
    if not promotion_result["valid"]:
        raise WorkflowError("promotion_contract", promotion_result["errors"])
    promotable_child = promotion_result["promotable_child"]
    promotable_child_validation = validate_promotable_child(
        promotable_child, source_child=child)
    _emit(artifact_sink, "promotion/promotable_child", promotable_child)
    _emit(artifact_sink, "promotion/promotable_child_validation",
          promotable_child_validation)
    if not promotable_child_validation["valid"]:
        raise WorkflowError("promotion_materialization",
                            promotable_child_validation["errors"])
    if not (promotion_result["audit"] or {}).get("promotable_child_ready"):
        raise WorkflowError("realizer_adherence_audit",
                            ["no_promotable_scene"])
    promotable_expanded = (assemble_expanded_dialogue(
        parent=parent, child=promotable_child) if int(round_index) == 1 else
        append_expansion_round(
            prior_expanded=prior_expanded, child=promotable_child))
    promotable_expanded_validation = (validate_expanded_dialogue(
        promotable_expanded, parent=parent) if int(round_index) == 1 else
        validate_appended_round(
            promotable_expanded, prior_expanded=prior_expanded))
    _emit(artifact_sink, "promotion/promotable_expanded_dialogue",
          promotable_expanded)
    _emit(artifact_sink, "promotion/promotable_expanded_dialogue_validation",
          promotable_expanded_validation)
    if not promotable_expanded_validation["valid"]:
        raise WorkflowError("promotion_assembly",
                            promotable_expanded_validation["errors"])
    child_turns=[{**row, "session_ref": scene["session_ref"]}
                 for scene in promotable_child["scenes"]
                 for row in scene["dialogue_turns"]]
    child_intent=build_add_intent(root_id=root_id,round_index=round_index,
        source_dialogue_sha256=promotable_expanded["complete_dialogue_sha256"],turns=child_turns,
        recent_context_turns=parent_turns[-20:],async_mode=True,
        user_namespace=memorax_user_namespace)
    _emit(artifact_sink,"memory/child_add_intent",child_intent)
    if before_memory_request: before_memory_request("child_add",child_intent["request_id"])
    child_state={}
    def on_child(state): child_state.update(state); _emit(artifact_sink,"memory/child_add_write_state",state)
    try:
        child_completion=submit_add_and_wait(gateway=memorax,intent=child_intent,
            before_status_request=before_memory_request,poll_delays_seconds=poll_delays_seconds,
            sleep_fn=sleep_fn,stage="child_memory_add",on_state_change=on_child)
    except (MemoraxAsyncWriteError, MemoraxContractError, MemoraxTransportError) as e:
        raise WorkflowError("child_memory_add",[str(e)])
    _emit(artifact_sink,"memory/child_add_completion",child_completion)
    post_snapshot=search(
        artifact_name="post_generation", logical_role="post_generation_search",
        request_id=f"memory-event-r{int(round_index):02d}-post-{root_id}")
    child_visibility_audit = audit_bucket_delta_visibility(
        pre_snapshot, post_snapshot)
    child_state = apply_visibility_result(
        child_state,
        visible=bool(child_visibility_audit["bucket_visibility_verified"]),
    )
    _emit(artifact_sink, "memory/child_visibility_audit", child_visibility_audit)
    _emit(artifact_sink, "memory/child_add_write_state", child_state)
    post_overview=compile_memory_overview(post_snapshot,recent_dialogue_text=_recent(child_turns))
    _emit(artifact_sink,"memory/post_generation_overview",post_overview)
    return {"workflow_version":"controlled_world_expansion_workflow_v1","root_id":root_id,
      "round_index":int(round_index),
      "parent_context":tail,"candidates":candidates,"pre_overview":pre_overview,
      "memory_source_mode": memory_source_mode,
      "global_memory_state_view": global_memory_state_view,
      "event_verifier_raw_output":verifier_raw,
      "event_verifier_validation":verifier_validation,
      "verified_tracks":verified_tracks,
      "planner_raw_output":planner_raw,"planner_compiled_output":planner_compiled,
      "planner_repair_raw_output":planner_repair_raw,
      "planner_repair_validation":planner_repair_validation,
      "planner_repair_merged_validation":planner_repair_merged_validation,
      "planner_repair_prompt":planner_repair_prompt,
      "scene_quota_audit":quota_audit,
      "planner_outline_audit": outline_audit,
      "planner_outline_semantic_prompt": outline_semantic_prompt,
      "planner_outline_semantic_raw_output": outline_semantic_raw,
      "planner_outline_semantic_audit": outline_semantic_audit,
      "planner_outline_filtered_candidate_refs":
          outline_filtered_candidate_refs,
      "effective_passed_candidate_refs": effective_passed_candidate_refs,
      "planner_output":planned,
      "planner_validation":validation,
      "semantic_gate_context":gate_context,"semantic_gate_output":gate_output,
      "semantic_gate_validation":gate_validation,
      "skip_planner_semantic_gate": bool(skip_planner_semantic_gate),
      "candidate_selection_audit":selection_audit,
      "realizer_input_isolation":isolation,"realizer_output":realized,
      "initial_adherence_audit": initial_adherence_audit,
      "scene_continuation_request": continuation_request,
      "scene_continuation_prompt": continuation_prompt,
      "scene_continuation_raw_output": continuation_raw,
      "scene_continuation_materialization": continuation_materialization,
      "scene_continuation_merged_child": continuation_merged_child,
      "scene_replacement_request": replacement_request,
      "scene_replacement_prompt": replacement_prompt,
      "scene_replacement_raw_output": replacement_raw,
      "scene_replacement_materialization": replacement_materialization,
      "scene_replacement_adherence_prompt": replacement_adherence_prompt,
      "scene_replacement_adherence_raw_output": replacement_adherence_raw,
      "scene_replacement_adherence_result": replacement_adherence_result,
      "adherence_reaudit_prompt": adherence_reaudit_prompt,
      "adherence_reaudit_raw_output": adherence_reaudit_raw,
      "adherence_reaudit_result": adherence_reaudit_result,
      "realizer_validation":normalized,"child_dialogue":child,"expanded_dialogue":expanded,
      "expanded_validation":expanded_validation,
      "promotable_child_dialogue":promotable_child,
      "promotable_expanded_dialogue":promotable_expanded,
      "promotable_expanded_validation":promotable_expanded_validation,
      "promotion_audit":promotion_result["audit"],
      "promotion_validation":promotion_result,
      "realizer_adherence_audit":adherence_audit,
      "realizer_adherence_validation":adherence_result,
      "post_overview":post_overview,
      "parent_add_completion":parent_completion,"parent_add_skipped":reuse_existing_namespace,
      "child_add_completion":child_completion,
      "parent_add_write_state":parent_state,
      "parent_visibility_audit":parent_visibility_audit,
      "child_add_write_state":child_state,
      "child_visibility_audit":child_visibility_audit,
      "memory_call_count":len(memorax.calls),
      "generation_ready":bool((promotion_result["audit"] or {}).get(
          "promotable_child_ready")),
      "full_round_ready":bool((promotion_result["audit"] or {}).get(
          "full_round_ready")),
      "partial_promotion":bool((promotion_result["audit"] or {}).get(
          "partial_promotion")),
      "memory_write_verified":bool((reuse_existing_namespace or parent_state.get("memory_write_verified")) and child_state.get("memory_write_verified")),
      "memory_visibility_verified":bool((reuse_existing_namespace or parent_state.get("bucket_visibility_verified")) and child_state.get("bucket_visibility_verified")),
      "event_bucket_only":bool(event_bucket_only)}

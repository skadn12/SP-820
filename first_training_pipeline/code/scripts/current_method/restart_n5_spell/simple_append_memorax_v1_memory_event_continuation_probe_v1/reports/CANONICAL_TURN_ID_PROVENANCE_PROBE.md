# Canonical Turn ID / Provenance Probe v1

## Result

- Decision: `pass`
- API calls: `0`
- Canonical Parent turn ID already exists: `YES`
- Recommendation: `REUSE EXISTING CANONICAL TURN REF`
- New parallel provenance ID system: `unnecessary`

## Parent Identity

- Root: `cc-train-episode-13836`
- Input SHA: `e1a6c932e0a7b558a455e21455150c80d0279d737e89d0bafa7f33bc2f7b56ce`
- Parent dialogue SHA: `9646dc68802f89c3147180093d32a3bbfdaeb36b9eee52ca33967384014c3e14`
- Turns: `66` across `5` sessions
- Format: `{root_id}:P{source_session_index:02d}:T{source_turn_index:03d}`
- Generator: `scripts/current_method/restart_n5_spell/conversation_chronicles_adapter.py:_turn_id`
- Formula matches: `66/66`
- Recommended provenance tuple:

```json
{
  "parent_dialogue_sha256": "9646dc68802f89c3147180093d32a3bbfdaeb36b9eee52ca33967384014c3e14",
  "source_turn_refs": [
    "cc-train-episode-13836:P03:T005"
  ]
}
```

The Parent SHA is required as a version boundary. The turn ref is stable
for the frozen source session/turn structure, but must not be interpreted
against a different Parent version after source turns are inserted/deleted.

## Stability Checks

- Repeated Parent loads preserve every ref: `PASS`
- Parent refs are unique: `PASS`
- Every ref follows the source-index formula: `PASS`
- Prompt/view position changes do not change refs: `PASS`
- Appending Child preserves the Parent prefix refs: `PASS`
- Session rematerialization preserves refs: `PASS`

## SHA Inventory

- Parent-level hashes already exist: `source_file_sha256`,
  `source_record_sha256`, and `dialogue_hash`.
- Turn-level hash fields: `[]`
- No turn-level hash is added by this probe.

## Memorax Boundary

- `user_id`: `gxy-selfplay:transcript-event-verifier-v3-fresh-r1-live-1:cc-train-episode-13836`
- Derived namespace: `gxy-selfplay:transcript-event-verifier-v3-fresh-r1-live-1`
- `session_id`: `cc-train-episode-13836:memorax:R00`
- Local Add intent turn refs: `66`
- Sent messages carrying a per-turn ref: `0`
- Bucket exact source-turn-ref paths: `[]`
- Bucket query `return_raw_text`: `False`

Therefore:

```text
canonical Parent identity          YES
canonical turn refs                YES
Parent SHA                         YES
Memorax per-message provenance     NO
bucket -> exact source_turn_refs   NO
```

The local Add intent knows all Parent refs, but each Memorax message only
contains `[Speaker: ...] text`. Bucket content is a generated memory summary,
not authoritative transcript evidence with canonical provenance.

## Fresh Isolation

For another Fresh expansion of the same Parent:

- Keep `root_id`, Parent dialogue SHA, and canonical Parent turn refs.
- Change the Memorax namespace, which changes `user_id`.
- Do not treat `session_id = {root_id}:memorax:R00` as the isolation key.
- Do not clear or reuse an already-written namespace and call it Fresh.

## Next Interface Gap

Associate a Memorax event with the existing canonical `source_turn_refs`
without inventing another ID system and without treating Memory summaries
as authoritative evidence.

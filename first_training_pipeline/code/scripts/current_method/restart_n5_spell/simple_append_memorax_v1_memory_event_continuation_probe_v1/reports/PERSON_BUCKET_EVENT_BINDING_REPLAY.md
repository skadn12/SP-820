# Person Bucket Event Binding Replay

Zero-API deterministic replay. The historical run and frozen bucket snapshot were read-only; no Memorax, Planner, Realizer, or Solver calls were made.

- Event-bucket candidates: `0`
- Person-only candidates: `5`
- Selectable candidates: `5`
- Duplicate candidate keys: `0`
- Bound named person event facts: `11`
- Planner prompt version: `memory_context_fusion_planner_prompt_v1_8_person_bucket_only`
- API calls: `0`

## Candidates

| Ref | Source | Memory key | Named person event facts | Supporting source types |
|---|---|---|---:|---|
| `ME01` | `person_bucket_event` | `person_event:classmates a:car ticket regret` | 2 | `person_bucket`, `person_recent_event` |
|  |  |  | `Classmates A` / `car ticket regret` | Classmates A received a ticket for having an unsafe vehicle due to neglecting to fix a broken window in their car. They regret putting off the repair, noting it now costs more due to the ticket, and view this as a wake-up call to be more responsible with car maintenance. |
|  |  |  | `Classmates B` / `car advice` | Classmates B advised Classmates A to fix their car's broken window immediately to ensure safety and avoid further tickets or accidents, emphasizing the importance of being a responsible adult. |
| `ME02` | `person_bucket_event` | `person_event:classmates a:publishing success` | 3 | `person_bucket`, `person_recent_event` |
|  |  |  | `Classmates A` / `publishing success` | Classmates A achieved their dream of becoming a published author, writing mostly fiction but also memoirs and personal essays. They find writing to be a fulfilling outlet for self-expression. |
|  |  |  | `Classmates B` / `writing encouragement` | Classmates B congratulated Classmates A on becoming a published author and encouraged them regarding their writing journey. Classmates B expressed inspiration from Classmates A's success and interest in starting to write themselves, offering advice to start with inspiring topics. |
|  |  |  | `Classmates B` / `writing inspiration` | Classmates B expressed inspiration from Classmates A's writing success and interest in starting to write themselves. |
| `ME03` | `person_bucket_event` | `person_event:classmates a:studying for test` | 2 | `person_bucket`, `person_recent_event` |
|  |  |  | `Classmates A` / `studying for test` | Classmates A studied for three hours for a test scheduled for the next day, reviewing material and practicing sample questions. They felt confident about their preparation and understanding of the concepts. |
|  |  |  | `Classmates B` / `test support` | Classmates B discussed Classmates A's upcoming test and offered encouragement, noting that the preparation would likely pay off. |
| `ME04` | `person_bucket_event` | `person_event:classmates a:watching tv` | 2 | `person_bucket`, `person_recent_event` |
|  |  |  | `Classmates A` / `watching TV` | Classmates A watched the sitcom Friends with Classmates B. Classmates B accidentally blocked Classmates A's view of the TV while watching, causing a brief interruption before being moved. |
|  |  |  | `Classmates B` / `TV blocking` | Classmates B accidentally blocked Classmates A's view of the TV while watching Friends, apologized, and moved their hand. |
| `ME05` | `person_bucket_event` | `person_event:classmates a:breaking things frustration` | 2 | `person_bucket`, `person_recent_event` |
|  |  |  | `Classmates A` / `breaking things frustration` | Classmates A expressed frustration over frequently breaking items in their house, stating they feel unable to control their movements despite trying to be careful or slow down. They acknowledged feeling irresponsible and considered therapy as a potential solution to help them be more mindful. |
|  |  |  | `Classmates B` / `advice on clumsiness` | Classmates B suggested that Classmates A try being more mindful and paying attention to their actions when handling items. When Classmates A mentioned struggling with control, Classmates B recommended considering therapy to address the issue. |

## Interpretation

Selectable continuation identities come only from person-bucket event facts. Facts from different people are conservatively merged when their concrete local event wording overlaps. Event buckets remain in the frozen snapshot for audit but are not materialized into Planner candidates. The binding does not infer a latest state or replace the Parent transcript.

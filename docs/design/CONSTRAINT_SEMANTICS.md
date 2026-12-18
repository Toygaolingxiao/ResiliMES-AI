# Fab constraint semantics

> **Retired (2026-12-18):** historical archive only, no longer the
> semantic baseline. The baseline moved to
> [`CONSTRAINT_MECHANISMS.md`](CONSTRAINT_MECHANISMS.md) (mechanisms +
> constraint table) and the scheduling spec addenda. The five
> salvageable items were extracted into the new documents in #232;
> read this file as development reference only.

Status (2026-12-15): design contract, merged in PR #208. This document
defines the detailed decision logic for 33 fab scheduling constraint classes
in generic terms. It is the contract layer only: the engine does not
implement the 33 classes one by one today, there is no per-class
implementation-status reconciliation against this document, and the §5
acceptance criteria (implementation status, validator rule, and boundary
tests for every class) are not yet met. Read every class below as a target
contract for future simulator, dispatch-mask, optimizer, RL, and validator
work, not as a description of current runtime behaviour. The v2 system spec
in [`docs/specs/scheduling/`](../specs/scheduling/) (PR #215) uses the same
C01–C33 numbering and titles; its 23 table sheets cover the 41 catalog
datasets under the single `scheduling.io/v2` contract.

The point of writing the logic down at this level is that constraint names are
not enough. Two implementations can both say "maintenance", "batch", or
"Q-time" and still disagree on equality boundaries, missing data, repeated
instances, and whether an absent event is a violation. Those details decide
whether a schedule is feasible.

## 1. Common contract

Every constraint class must be representable as:

```text
id
scope: lot | step | tool | batch | route | location | fab | global
enforcement: hard-mask | time-window | reservation | shield | soft
inputs: typed fields, never display strings parsed at decision time
candidate_mask(action, state) -> allowed | denied | unknown
transition(action, state) -> state delta
temporal semantics: start-only | interval | deadline | periodic | cumulative
missing-data policy: denied | unknown | explicitly allowed
violation evidence: constraint id, entities, time, expected, actual
```

Rules that apply to all 33 classes:

1. **Three-valued feasibility.** A candidate is `allowed`, `denied`, or
   `unknown`. Missing master data is never silently treated as allowed.
   Production dispatch treats `unknown` as denied; reports count it separately.
2. **Absent events are explicit.** Each class states whether it only checks
   scheduled events or also requires an event to exist before the horizon.
3. **Intervals are half-open.** Processing and reservations use `[start, end)`.
   An event ending at `t` and another starting at `t` do not overlap.
4. **Equality is specified per class.** Release, maintenance end, Q-time limit,
   batch capacity, and cumulative thresholds each define whether equality
   passes.
5. **Repeated instances are separate.** Branch, rework, Q-time zones, pilot
   segments, and maintenance cycles carry instance ids. Checking only the
   first occurrence is a bug.
6. **Rule conflicts are recorded.** If several designation rules apply, the
   resolver records which rule won, which were suppressed, and why. Silent
   first-match-wins is not allowed unless the constraint pack explicitly
   declares that precedence.
7. **One feasibility API.** Rule dispatch, heuristic search, CP-SAT model
   generation, RL action masks, and the independent validator must agree on
   the same action in the same state.

## 2. Candidate action and state

```python
CandidateAction:
    lot, step, tool, family, recipe, location
    earliest_start, process_sec
    batch_members, partner_lots, aux_resources, transfer_route

ConstraintState:
    lot: route pointer, flow stack, location, hold/release, remembered tool
    tool: previous recipe, free time, calendar, cumulative counters
    batch: members, wafer total, reservation interval
    aux: resource location, active flag, reservation intervals
    transfer: route occupancy intervals
    segment: pilot occupancy by flow and segment
    external: designation and priority instructions with validity windows
```

## 3. The 33 constraint classes

### C01 Batch size

- Scope/enforcement: batch, reservation.
- Inputs: tool batch lot limit, batch wafer limit, member lots, wafer counts,
  recipe, start, end.
- Logic: a batch action is atomic. `member_lot_count <= lot_limit` and
  `sum(wafer_count) <= wafer_limit`. Equality passes.
- Boundaries: overlapping batches with staggered start/end are still separate
  reservations; they are not merged by identical timestamps. A placeholder
  batch id does not exempt an event.
- State: batch reservation with members and wafer total.
- Unknown: missing limit or wafer count.
- Tests: lot limit, wafer limit, equality, staggered overlap, missing count.

### C02 Bonding synchronisation

- Scope/enforcement: lot pair + tool, reservation.
- Inputs: device lot, base lot, bonding step, eligible tools, partner rule.
- Logic: device lot, base lot, and tool are reserved atomically with the same
  start. Partner lots are consumed by lot id, not merely by product presence.
- Boundaries: same start is required; end synchronisation is configurable and
  must be declared. A bonding step on an ineligible tool is denied.
- State: paired-lot reservation and partner consumption.
- Unknown: missing partner definition or partner lot state.
- Tests: missing partner, reused base lot, wrong tool, quantity ratio.

### C03 Branch return

- Scope/enforcement: lot route, hard mask.
- Inputs: branch flow, entry step, return step, product flow.
- Logic: entering a branch pushes a flow-stack frame. Leaving the branch is
  allowed only at the declared return step in the product flow.
- Boundaries: branch completion and time order are checked. A lot still in the
  branch at horizon end is reported as incomplete, not passed silently.
- State: lot flow stack with entry reason and return target.
- Unknown: missing branch definition.
- Tests: correct return, wrong return, no return, nested branch.

### C04 Equipment memory / dedication

- Scope/enforcement: lot across linked steps, hard mask.
- Inputs: dedication group, linked steps, first eligible tool.
- Logic: the first linked step records `remembered_tool`. Later linked steps
  may use only that tool unless a declared re-pin rule fires, for example tool
  down beyond a threshold.
- Boundaries: one linked step alone is allowed. Re-pinning creates evidence
  and updates memory for the remaining steps.
- State: lot remembered tool by dedication group.
- Unknown: linked-step definition missing.
- Tests: same tool, different tool, re-pin on down, partial route.

### C05 Conditioning dummy

- Scope/enforcement: tool, reservation + periodic trigger.
- Inputs: tool max idle time, dummy lot/recipe, last product end, next start.
- Logic: if product-to-product idle gap is at least `max_idle`, dummy runs
  must split the gap so every sub-gap is below the threshold.
- Boundaries: equality triggers the requirement. Horizon-leading and
  horizon-trailing idle are checked when the tool state is known. A dummy must
  finish before the next product start.
- State: tool last product end and dummy due time.
- Unknown: max idle or dummy recipe missing.
- Tests: equality, long gap needing multiple dummies, leading idle, dummy
  overrun.

### C06 Manual recipe designation

- Scope/enforcement: lot + step, hard mask.
- Inputs: lot, step, product, designated recipe, validity window, source.
- Logic: a scheduled event for the designated lot-step must use the designated
  recipe. Recipe identity is a typed id, not parsed from a display string.
- Boundaries: if the step is required before horizon and absent, validator
  reports missing event. Expired designations do not apply.
- State: external instruction store.
- Unknown: malformed or unresolvable recipe id.
- Tests: match, mismatch, expired, absent required step, conflicting rules.

### C07 Manual equipment designation

- Scope/enforcement: lot + step, hard mask.
- Inputs: lot, step, product, allowed tool set, validity window, source.
- Logic: event tool must belong to the allowed set. Multiple hard designations
  intersect unless precedence is explicitly declared.
- Boundaries: absent required step is reported. Whitespace/case normalisation
  happens at ingest, not during checking.
- State: external instruction store.
- Unknown: designated tool not in master data.
- Tests: single tool, set, conflict, expired, absent step.

### C08 Cumulative maintenance

- Scope/enforcement: tool, cumulative state + reservation.
- Inputs: current counter, alarm threshold, per-recipe increment, maintenance
  duration, dummy-wafer counters where applicable.
- Logic: if `counter > threshold` before start, denied. Equality may start.
  If `counter <= threshold < counter + increment`, the job may finish and a
  maintenance reservation is forced immediately after it. Maintenance resets
  the counter.
- Boundaries: initial state already above threshold creates a maintenance
  requirement; it must not deadlock. Maintenance overlap with processing is
  denied. Overlapping jobs update counters by reservation order, not by start
  scan order alone.
- State: tool counter, threshold, maintenance-until, dummy counters.
- Unknown: missing increment, threshold, or initial counter.
- Tests: equality, crossing, initial over-threshold, maintenance overlap,
  missing increment.

### C09 Equipment capability

- Scope/enforcement: step + tool, static hard mask.
- Inputs: recipe/step qualified tool set.
- Logic: event tool must be qualified for the step recipe.
- Boundaries: empty qualification set means no feasible tool, not unrestricted.
- State: static bitset.
- Unknown: recipe absent from qualification master.
- Tests: qualified, unqualified, empty set, unknown recipe.

### C10 Excluded equipment

- Scope/enforcement: tool, static/time-window mask.
- Inputs: tool mode, port mode, schedule-available flag, validity window.
- Logic: a tool is schedulable only if its effective mode is available. If a
  tool has several ports, the aggregation rule is explicit: any-port,
  all-port, or highest-priority-port.
- Boundaries: unknown mode is unknown, not available.
- State: tool eligibility by time.
- Unknown: missing mode or aggregation rule.
- Tests: available, excluded, mixed ports, unknown mode.

### C11 Excluded lots

- Scope/enforcement: lot, hard mask.
- Inputs: lot lifecycle state, current step, flow.
- Logic: finished, shipped, banked-in, or otherwise terminal lots cannot be
  scheduled.
- Boundaries: lifecycle vocabulary is normalised at ingest. Flow mismatch does
  not exempt a terminal lot.
- State: lot lifecycle.
- Unknown: lot absent from lot master.
- Tests: terminal states, active lot, unknown lot, vocabulary alias.

### C12 Flow and fab location restriction

- Scope/enforcement: lot + step + location, precedence resolver + hard mask.
- Inputs: exceptional tool designation, remembered/MES designation, pilot
  return tool, dispatch reservation, in-transit destination, flow location
  allow-list, lot location allow/deny rule.
- Logic: sub-rules are evaluated in declared precedence order. The resolver
  returns the winning rule and records suppressed rules. Allow-lists and
  deny-lists are separate semantics.
- Boundaries: a violated high-precedence rule does not hide lower-rule
  conflicts from evidence. Unknown tool location is unknown.
- State: external instructions, lot location, transit destination.
- Unknown: missing location or rule target.
- Tests: each sub-rule, precedence conflict, allow vs deny, unknown location.

### C13 Hold and release

- Scope/enforcement: lot, time window.
- Inputs: hold status, release time.
- Logic: held lot with no release time cannot start. Held lot with release
  time may start at or after release.
- Boundaries: start equal to release passes. Invalid release time is unknown.
- State: lot earliest start.
- Unknown: malformed hold data.
- Tests: indefinite hold, before release, equality, malformed time.

### C14 Gas / consumable match

- Scope/enforcement: tool + recipe, hard mask + setup state.
- Inputs: tool installed gases/consumables, recipe requirement, switch time.
- Logic: required consumable must be installed, or a switch reservation must
  complete before start.
- Boundaries: requirement comes from typed recipe data, not string guessing.
  A coincidental token elsewhere in the recipe name does not satisfy it.
- State: tool consumable state and switch reservation.
- Unknown: recipe requirement missing.
- Tests: installed, switch needed, impossible, unknown requirement.

### C15 Multi-dimensional inhibit

- Scope/enforcement: combinations, static hard mask with exceptions.
- Inputs: rule keys over product, flow, step, tool, machine recipe, process
  definition; optional sub-lot type; lot-level exceptions.
- Logic: eight key shapes are supported: product; flow+step+product;
  flow+step+product+tool; tool; machine recipe; tool+machine recipe;
  process-definition+tool; flow+step. A candidate is denied if any applicable
  rule matches and is not covered by a lot exception for that exact rule.
- Boundaries: subtype lists are normalised at ingest. If a step maps to
  several machine recipes, only the selected recipe is judged.
- State: rule index and exception set.
- Unknown: unmapped rule key or selected recipe.
- Tests: each key shape, subtype, exception, multiple rules, unmapped key.

### C16 Setup and interval

- Scope/enforcement: tool sequence, reservation.
- Inputs: previous recipe, next recipe, setup matrix, interval by product,
  step, tool, recipe, quantity, dummy flag.
- Logic: `next_start >= prev_end + setup(prev,next) + interval(prev)`.
  Setup and interval are occupied time, not merely a start-to-start gap.
- Boundaries: first job initial setup/interval policy is explicit. Missing
  matrix entry is unknown unless the pack declares zero. Quantity lookup uses
  declared interpolation/clamping, never silent smallest-value fallback.
- State: tool previous recipe, previous lot, previous end.
- Unknown: missing setup or interval entry.
- Tests: overlap, exact gap, first job, quantity boundary, dummy matrix.

### C17 WIP freeze / designated occupancy

- Scope/enforcement: lot + tool, reservation.
- Inputs: in-process lot, bound tool, current step, actual start.
- Logic: an in-process lot remains on its bound tool and step with its actual
  start. The tool is reserved for that lot; other lots cannot take the frozen
  occupancy.
- Boundaries: absent frozen event is a violation. Later duplicate events for
  the same lot-step are checked, not ignored after the first.
- State: frozen reservation.
- Unknown: bound tool or actual start missing.
- Tests: correct freeze, moved tool, missing event, other lot occupancy.

### C18 Lot release time

- Scope/enforcement: lot, time window.
- Inputs: release timestamp with time-of-day preserved.
- Logic: no event for the lot may start before release. Equality passes.
- Boundaries: date-only release must declare its timezone and day-start rule.
- State: lot earliest start.
- Unknown: malformed release timestamp.
- Tests: before, equality, date-only policy, malformed value.

### C19 Planned maintenance window

- Scope/enforcement: tool, calendar mask.
- Inputs: maintenance windows, semantics flag.
- Logic: two semantics are distinct and must be declared:
  `no_start_in_window` forbids starts inside `[pm_start, pm_end)`;
  `no_overlap_window` forbids any processing overlap with the window.
- Boundaries: start at `pm_end` passes. Relative-minute windows are converted
  at ingest.
- State: tool calendar.
- Unknown: unparseable window.
- Tests: start inside, overlap from before, equality at end, relative time.

### C20 Upstream priority instruction

- Scope/enforcement: tool queue, soft objective.
- Inputs: desired lot order or rank, desired tool, confidence, validity.
- Logic: priority is a soft preference unless explicitly declared hard.
  Deviation is measured as rank displacement and tool mismatch, then reported
  or penalised. It is not converted into an absolute rank equality check.
- Boundaries: lots absent from the instruction do not invalidate the rank of
  instructed lots. Batch members are handled as one queue item when declared.
- State: external instruction store.
- Unknown: instruction target missing.
- Tests: exact order, displaced lot, uninstructed insertion, expired rule.

### C21 Non-working calendar

- Scope/enforcement: global/tool/fab calendar, time window.
- Inputs: working calendar by scope, event interval.
- Logic: processing may not overlap a non-working interval for its scope.
  Zero-length touching at the boundary is allowed.
- Boundaries: calendar scope is explicit; a global calendar does not silently
  apply to tools with their own calendar.
- State: calendar interval trees.
- Unknown: missing calendar for declared scope.
- Tests: inside, spanning, boundary touch, scoped calendar.

### C22 Online alarm prohibition

- Scope/enforcement: tool + lot pattern + recipe pattern, time-effective mask.
- Inputs: tool, lot pattern, recipe pattern, alarm effective time, optional
  clear time.
- Logic: matching candidates starting after effective time and before clear
  time are denied. Start exactly at effective time follows declared boundary
  policy; default is allowed only if the alarm is effective after that start.
- Boundaries: pattern language is explicit (`*` wildcard only unless declared).
  Processing already running when the alarm fires is not retroactively denied.
- State: time-effective deny rules.
- Unknown: malformed pattern or alarm time.
- Tests: before, equality, after, cleared, wildcard, running job.

### C23 Parallel processing capacity

- Scope/enforcement: tool, cumulative reservation.
- Inputs: max parallel batches, batch reservations.
- Logic: at every instant, active batch count on the tool is at most capacity.
  Intervals are `[start, end)`.
- Boundaries: in-process lots occupy capacity unless explicitly exempted.
  Batch identity is validated against members and interval.
- State: tool cumulative reservation profile.
- Unknown: missing capacity.
- Tests: capacity equality, overlap, boundary handoff, in-process occupancy.

### C24 Upstream location instruction

- Scope/enforcement: lot + step, hard location mask.
- Inputs: instructed facility/location, instruction validity, event tool
  location.
- Logic: event tool location must equal the instructed location. Tool choice
  inside the location remains free.
- Boundaries: instruction flag semantics come from the instruction record, not
  from schedule event flags. Missing instruction means unrestricted by this
  class; missing tool location is unknown.
- State: external instruction store.
- Unknown: tool location missing.
- Tests: match, mismatch, expired, unknown location, conflicting locations.

### C25 Pilot segment block

- Scope/enforcement: flow segment, reservation/state.
- Inputs: pilot lot, flow, segment steps, segment entry/exit events.
- Logic: once a pilot lot enters a declared segment, follower lots of the same
  flow may not start segment steps until the pilot exits the segment.
- Boundaries: segment membership comes from declared steps, not name patterns.
  An unclosed segment blocks until exit or horizon and is reported incomplete.
- State: segment occupancy by flow and segment id.
- Unknown: pilot identity or segment steps missing.
- Tests: follower blocked, release after exit, other flow allowed, unclosed.

### C26 Process order and skip

- Scope/enforcement: lot route, hard mask.
- Inputs: route sequence, pass count, sub-lot type, skip rules, recipe
  availability.
- Logic: next step start is at or after previous step end. Skipped steps are
  allowed only by explicit skip rule or declared no-recipe policy.
- Boundaries: route head/tail completeness is reported separately. Unmatched
  master data is unknown, not deleted. Duplicate step instances need instance
  ids.
- State: lot route pointer and pass count.
- Unknown: step absent from route master.
- Tests: order, equality, allowed skip, forbidden skip, unknown step.

### C27 Prohibited transfer route

- Scope/enforcement: lot movement, hard mask.
- Inputs: current location, destination location, route allow/deny table with
  explicit flag semantics.
- Logic: movement from source to destination is denied if the route is in the
  deny set, or absent from the allow set when allow-list mode is declared.
- Boundaries: same-location movement follows declared self-loop policy.
  Unknown destination is unknown.
- State: lot current location.
- Unknown: route table semantics or location missing.
- Tests: allowed, denied, self-loop, allow-list absence, unknown location.

### C28 Q-time zone

- Scope/enforcement: lot across steps, deadline + shield.
- Inputs: zone start step, zone end step, limit, instance id.
- Logic: `end_step_end - start_step_start <= limit`. Equality passes. The
  interval includes processing, waiting, setup, and transfer inside the zone.
- Boundaries: repeated entry creates a new instance. Start without end by
  horizon is incomplete/violation according to horizon policy, never silent
  pass. Negative elapsed time is invalid data.
- State: active Q-time windows with opened-at and deadline.
- Shield: before dispatch, estimate remaining minimum path time; deny or flag
  actions that make the deadline unreachable.
- Unknown: zone step mapping missing.
- Tests: equality, late, repeated entry, missing end, nested zones.

### C29 Reticle / auxiliary resource

- Scope/enforcement: aux resource + tool, reservation.
- Inputs: required resource group, resource active flag, resource location,
  setup/reservation interval, tool inventory capacity.
- Logic: a step requiring an auxiliary resource must reserve a specific active
  resource from the correct group for the full processing interval. Tool
  inventory occupancy must not exceed capacity.
- Boundaries: unassigned required resource is denied. Unknown resource is
  denied/unknown, never passed. One resource cannot serve two tools at once.
- State: aux resource location, active flag, reservations, tool inventory.
- Unknown: group or capacity missing.
- Tests: assigned, unassigned, wrong group, inactive, inventory overflow,
  cross-tool overlap.

### C30 Rework return

- Scope/enforcement: lot route, hard mask.
- Inputs: rework flow, entry step, return step, product flow.
- Logic: entering rework pushes a flow-stack frame. Leaving rework is allowed
  only at the declared return step after rework completion.
- Boundaries: entry and return are both checked. Still in rework at horizon is
  incomplete. Repeated rework creates separate frames.
- State: lot flow stack.
- Unknown: rework definition missing.
- Tests: correct return, wrong return, no return, repeated rework.

### C31 MES equipment candidate set

- Scope/enforcement: lot + step, hard mask.
- Inputs: candidate tool set, source, validity window.
- Logic: event tool must be in the candidate set. Several tools mean any one
  may be chosen.
- Boundaries: absent required step is reported. Empty candidate set means
  infeasible, not unrestricted.
- State: external instruction store.
- Unknown: candidate tool absent from master data.
- Tests: in set, out of set, empty set, expired, absent step.

### C32 Tact / process duration

- Scope/enforcement: event, deterministic duration function + validator.
- Inputs: product, step, tool, recipe, quantity, processing unit, dummy flag,
  cycle-time table, fallback average with provenance.
- Logic: scheduled duration must equal the duration function within declared
  tolerance. Batch duration rule is explicit; it is not assumed to be a fixed
  wafer count.
- Boundaries: quantity clamping/interpolation is declared. Missing cycle entry
  is unknown unless fallback is explicitly allowed and recorded.
- State: none, but duration determines all reservations.
- Unknown: missing cycle data or quantity.
- Tests: exact, tolerance boundary, batch quantity, dummy table, fallback.

### C33 Transfer capacity and completion

- Scope/enforcement: transfer route, cumulative reservation.
- Inputs: source, destination, transfer time, route capacity, departure policy.
- Logic: each transfer reserves route capacity over `[departure, arrival)`.
  Arrival must be at or before next step start. Delayed departure is allowed
  when declared.
- Boundaries: initial location to first tool is modelled. Capacity zero means
  no transfer unless the pack explicitly declares zero as unlimited. Unknown
  route is unknown, not zero-time.
- State: lot location, route occupancy profile.
- Unknown: missing route time or capacity.
- Tests: capacity equality, overflow, late arrival, delayed departure, initial
  transfer, unknown route.

## 4. Implementation order

1. **Phase 0, semantics and tests:** this document, typed ids, three-valued
   feasibility, golden boundary tests for C01-C33.
2. **Phase 1, static masks and time windows:** C07, C09-C11, C13, C15,
   C18-C19, C24, C31.
3. **Phase 2, state and reservations:** C01, C04-C05, C08, C16-C17, C23,
   C26, C28, C32.
4. **Phase 3, synchronisation and movement:** C02-C03, C12, C14, C21-C22,
   C25, C27, C29-C30, C33.
5. **Phase 4, optimisation and RL:** the same feasibility API supplies masks
   and shields; soft classes such as C20 enter the objective, not the mask.

## 5. Acceptance criteria

Status as of 2026-12-15: not met. No class-by-class implementation status,
validator rule set, or boundary-test suite has been reconciled against the
33 cards above yet; the list below is the bar for that future work, not a
record of it having been cleared.

- All 33 classes have a specification card, implementation status, validator
  rule, and boundary tests.
- Dispatch, optimizer, RL mask, and validator agree on sampled actions.
- Unknown rate is reported separately from pass rate.
- Constraint packs carry seed, parameter hash, density, activation rate, and
  provenance. Synthetic packs are labelled synthetic.
- Hard-constraint violations after masking are near zero and independently
  recounted by the validator.
- Q-time and other guardrails are reported before soft KPI gains.

# Claim ledger (claim/v1)

> Status (2026-12-15): unchanged in this update. The limits below still
> stand as written — in particular the ledger is not wired into
> `explain()` or any report/page consumer yet.

The fact-check gate (`resilimes/explain/factcheck.py`) rejects an explanation
whose numbers or ids are not in the evidence. The claim ledger is what the
gate leaves behind: one record per quoted value, so a later review can ask
"which number was claimed, in which sentence, and did it check out?" without
re-running the explainer. It answers that question only; it does not record
which run produced the explanation, which model said it, or what the registry
contained at check time (see Limits).

## Model

- `Claim`: one quoted value.
  - `claim_id`: deterministic (`claim-<sha256[:12]>` of kind + value +
    statement), so the same quotation always gets the same id. The id
    identifies a quotation, not one claim in one run: the same sentence in
    another lot or run gets the same id, and its result there can differ.
    Do not use it as a cross-ledger key.
  - `kind`: `number` or `id`.
  - `value`: normalised — numbers via `common.textfacts._norm` (`120.0` →
    `120`), ids upper-cased (`Lot-1` → `LOT-1`).
  - `statement`: the sentence the value was quoted in. One claim per
    quotation: the same number in two sentences is two claims; twice in one
    sentence is one claim.
  - `sources`: reported provenance labels for that value, first-seen
    order, then any ledger-wide labels the caller passed to
    `build_ledger` (a label already on the value is not repeated). A
    label is what the registering call site reported
    (`tool:lot_lateness`, `explainer:lot`), not a proof of which row
    inside a payload held the value. A value with no recorded
    provenance — including a digit that only occurred inside an id
    (`1` in `Lot-1`) — carries only the caller-wide labels, or `()`
    when the caller passed none. When the text yields no claims,
    `sources` has nowhere to be recorded.
  - `result`: `passed` | `failed` | `unchecked`. `unchecked` is only for
    claims recorded by hand when no registry was available at audit time;
    `build_ledger` never produces it, and an `unchecked` claim must carry a
    `reason`. A `failed` claim carries the gate's miss text as its `reason`
    (e.g. `unknown number 999`).
  - `checked_at`: ISO 8601 UTC timestamp of the check (validated on
    construction). A naive value, a date-only value, or a non-UTC offset
    is rejected; `Z` and `+00:00` are accepted.
  - `reason`: why unchecked, or the gate's miss text on a failure.
- `ClaimLedger`: `ledger_version` (`claim/v1`, `Literal["claim/v0",
  "claim/v1"]`; `claim/v0` ledgers still load and verify),
  `subject` (e.g. the lot id), `source` (what produced the text, e.g.
  `explainer`), `claims`, `content_hash` (`sha256:<hex>` over the canonical
  JSON without the hash and without `checked_at`, same pattern as Evidence
  Schema v0). `sealed()` / `verify()` mirror `EvidenceBundle`.

## Generation

- `build_ledger(text, registry, *, subject, source, sources, checked_at)`:
  extracts every claimed number and id from plain text and checks each one.
  The result of every claim is derived from the gate's own misses
  (`factcheck.check`), so the ledger can never disagree with the gate on the
  same text. Each claim's `sources` are `registry.sources(kind, value)`,
  then the caller's `sources` argument.
- `ledger_for_explanation(explanation, registry, *, sources, checked_at)`:
  builds a ledger for an `Explanation` (explanation text plus its claim
  sentence), with the lot id as subject and `explainer` as source. It
  reproduces the registry the gate actually used: `copy()` keeps
  provenance, then the expected saving is labelled
  `explainer:expected_saving_min` and the lot id `explainer:lot`
  (`explainer._explain` does the same before `check`). The caller's
  registry is not mutated. The saving itself is the model's own estimate
  and is never quoted as a claim unless the text says it; verifying it is
  `verify_counterfactual`'s job, and the re-run result is not part of this
  ledger. The caller's `sources` are extra labels on every claim, after
  that claim's own provenance.

Extraction follows the gate's own rule for what counts as a claim: an
id-shaped token only counts when it carries a digit (`Diffusion_FE_120`,
`Lot-1`, `3M_Lot_9`, `FE-120_A` count; `tool-hours`, `re-run` are prose
and are not recorded). Numbers may carry comma grouping: `1,000` is one
claim for the number 1000.
Counting words 0–10 are always allowed by the gate and are recorded as
passed when they appear as digits. Numbers are taken exactly as the gate
sees them, including digits inside an id: `Lot-1` also quotes the number 1,
and `Diffusion_FE_120` also quotes 120. The ledger's `total` therefore
counts quotations, not distinct data values; do not use it as a denominator
for a rate without accounting for that.

## Query

- `failed()` / `passed()` / `unchecked()`: claims by result.
- `by_value(value, kind=None)`: all claims quoting that value. The query is
  normalised like storage: `by_value("Lot-1")` and `by_value("120.0")` hit
  the stored `LOT-1` and `120`.
- `summary()`: counts only (`total` / `passed` / `failed` / `unchecked`).
  Rates belong to the quality module (`explain.quality`), not the ledger.

## Limits (declared, not hidden)

- `sources` are reported labels, not row proofs and not a verified
  fact. Multi-source values keep every label. Digits that only occur
  inside an id token stay unattributed, because the registry records no
  number source for them. Counting words 0–10 are not dropped: if a
  payload registered one, that label is quoted. A registry with no
  provenance still puts the caller-wide `sources` tuple on every claim,
  so those ledgers keep the same hash. (That increment left the field
  set unchanged and stayed within the then-current version.)
- The ledger records what was quoted and whether it checked out. It does not
  record which run produced the explanation (no seed / horizon / policy /
  label), which provider or model said it, when the explanation was
  generated, or what the registry contained at check time. `content_hash`
  covers the ledger only, not the evidence it was checked against. An audit
  that needs that binding has to keep the explanation and its evidence bundle
  next to the ledger. Recording the run reference and a registry fingerprint
  is a later increment.
- The ledger is an adapter: nothing in `explain()` writes to a ledger yet.
  Wiring it into the explainer flow (so every explanation leaves a ledger
  behind) is a separate decision, proposed in the PR that introduced this
  module.
- A failed claim is a named misattribution. The ledger is not yet wired to
  any consumer: no report or page shows it, and the quality metrics do not
  read it yet.
- Shared blind spots with the gate (the ledger follows the gate's rules, so
  it shares them): sentence splitting protects only `e.g.` / `i.e.` /
  `etc.` / `Fig.` / `vs.`. The extraction blind spots recorded here in v0 —
  a thousands separator splitting a number (`1,200` becoming claims for
  `1` and `200`, `000` recorded as failed), and ids that start with a
  digit (`3M_Lot_9`) or mix hyphen and underscore (`Diffusion_FE-120`,
  `Lot-1_FE_2`) being invisible to both gate and ledger — were closed in
  claim/v1: for the gate and the ledger, extraction now lives only in
  `common.textfacts` and both sides read it there (contract tests:
  `tests/test_explain_factcheck_extraction.py`). "Only" is scoped to the
  gate and the ledger: `agents/review_panel._numbers` still extracts
  numbers with its own regex, so a grouped number can pass the gate and
  fail the review panel, or the reverse; converging it is a follow-up.
- Post-merge fix to the v1 extraction (2026-11-20, `claim/v1` unchanged):
  the merged v1 code still misread two shapes, and the fix aligns the code
  with the v1 contract the PR text and this document already state, so no
  version bump. A registered mixed-separator id whose tail is a hyphen id
  (`3M-FE-120`, `FE_120-AB-34`) was failed by the gate while the ledger
  passed it; a grouped number with one trailing digit (`1,0005`,
  `1,0000`) was silently accepted as the grouped number plus a counting
  word. Both are fixed in `common.textfacts` (tail suppression, right
  anchor on the grouped branch) and pinned by contract tests. Ledgers
  built from the merged v1 code before this fix may record a
  `1,0005`-class number as passed; `verify()` checks self-consistency
  only and does not re-extract, so such a ledger still verifies.
- Short-group numbers are still read piecewise, not rejected: `1,00`
  becomes claims for `1` and `00`, and `1,234,56` becomes `1,234` and
  `56`. Explicitly rejecting malformed short groups is a follow-up
  decision, not part of the 2026-11-20 fix; the current behaviour is
  pinned by a contract test so it cannot change silently.
- `content_hash` covers what was claimed and the verdicts, not `checked_at`
  (so the same text and registry always build the same hash). It is a
  self-consistency check, not a signature: anyone who can rewrite the ledger
  can recompute it.

## Version rule

`claim/v1`. Changing a field, a result value or the extraction rule is a new
version, not an edit. v1 changed only the extraction rule (see Limits);
`claim/v0` ledgers still load and verify. Contract tests:
`tests/test_explain_claims.py`, `tests/test_explain_factcheck_extraction.py`.

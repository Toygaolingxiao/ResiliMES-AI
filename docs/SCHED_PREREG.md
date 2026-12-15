# Scheduling claim pre-registration (Issue #170 §7 S4 / §8)

Every scheduling improvement claim from S5 on is registered before the
experiment runs, evaluated on held-out seeds used exactly once, and
archived with its verdict — including negative results. A claim that
skips any §8 item is downgraded to an internal observation, not a
result. Contracts and arithmetic live in `resilimes/smt/prereg.py`;
this document is the template and the operating procedure. First
consumer: the S5 release-control A/B.

Records live in `docs/prereg/`: `<claim_id>.prereg.json` and
`<claim_id>.result.json`, next to each other, whatever the verdict.

Status (2026-12-15): the procedure below is unchanged. The GDPO dispatch
claim has since spent the fresh held-out block 14–18 under this procedure
(pre-registered before the run, verdict `guardrail_failed`: on-time
-3.57pp, Q-time violations +106.8 on average; checkpoint hash bound in the
result record). Two gaps against the procedure remain open for that claim:
the evaluation runner is not in the repository, and the three arms have no
per-seed archive in the repo (only aggregates). The example record further
down still shows held-out seeds 14–18 — that is an illustrative example,
not an available block; those seeds are spent.

## Noise floor (read before registering anything)

The 48h published-dues book has **56 due lots per seed**, about 10 of
them already late at t=0, so the contestable denominator is smaller.
A single arm's on-time rate over five seeds carries a binomial 95%
half-width of about **±5.9 percentage points**; the paired-difference
CI the verdict actually uses is typically wider, because it is driven
by per-seed difference variance. Consequences, enforced by
`Preregistration.validate()` for `on_time_pct` at the 48h horizon:

- A minimum effect below **3pp** is unfalsifiable on this book —
  validation rejects the registration.
- 3–5.9pp validates with a warning: the claim may come back
  `not_detected` even if the effect is real.
- A CI containing 0 is reported as "not detected", never as a win and
  never as proof of no effect.

Other metrics and horizons are not covered by that floor; the
hypothesis must state their detectability.

## Seed discipline

- Dev seeds **1–5**: tuning only. Seeds 6–8 belong to neither pool
  and stay unallocated.
- Held-out seeds: single use per claim cycle, then retired and
  replaced (§8.4). The ledger is `data/smt2020/seed_registry.json`.
  Fresh seeds are allocated as the **next contiguous block** above
  every seed the registry knows — seed numbers are never chosen
  freely, so there is nothing to cherry-pick.
- Seeds **9–13** were run and published in aggregate by pre-S4
  studies (`qtime_study`, `freeze_study`), and benchmark regeneration
  publishes per-seed rows. The registry records them as prior
  exposure; they cannot serve as fresh held-out seeds. This tightens
  §8.4's "9–13" division deliberately: the cost is losing direct
  comparability with the published held-out aggregates; the gain is
  that a claim's held-out seeds have genuinely never been looked at.
- `record_use` is called **at registration time**, before the
  held-out run. An abandoned claim keeps its seeds spent and visible
  (`mark_outcome(..., "abandoned")`); abandoning a claim after seeing
  held-out numbers does not refund the seeds.

## Registering a claim

1. Write the `Preregistration` record (schema `prereg/v1`) to
   `docs/prereg/<claim_id>.prereg.json`. The comparison is two named
   arms — candidate vs reference, each a policy plus a parameter
   pack — so a same-policy two-pack claim (S5: passthrough vs CONWIP)
   measures the change itself. The two arms must actually differ:
   same policy plus same pack hash is an A/A comparison and cannot
   register. Strong baselines **fifo / edd / cr /
   smt_rule** are required in the same table (§8.5) but are not the
   paired reference unless registered as the reference arm.
   Required content: hypothesis; change summary; both arms (policy +
   pack id + pack content hash); code SHA; dataset id + data hash;
   horizon, warmup, lot set (§8.7 — a 48h snapshot is never
   described in steady-state words); dev and held-out seed sets
   (at least 5 held-out); exactly one primary metric,
   `qtime_violations` as a mandatory guardrail (reported separately,
   never folded into a total score, §8.6), plus reported metrics —
   metric names are whitelisted against `RunResult` fields, so a
   typo is rejected at registration, not after the seeds are spent;
   context fields (`due_in_horizon`, `already_late`,
   `dispatch_decisions`, `sibling_starts`, `qtime_gates`) may only
   be reported, never primary or guardrail;
   minimum effect; compute budget (tuning claims disclose total
   evaluation count and baseline compute parity, §8.5);
   reproduction tolerance (§8.9); `registered_by` / `approved_by`;
   registration timestamp.
2. `validate()` must return no errors. Warnings are quoted in the
   claim's report, not silently dropped.
3. Register the fresh held-out block and `record_use` the claim in
   `data/smt2020/seed_registry.json`, and land the record, the
   registry update, and the seed reservation **on main before**
   running the held-out experiment. Landing on main — not merely
   committing on a branch — is what proves the registration predates
   the results. The record's `content_hash()` is quoted in the
   result record, so later edits to the claim are detectable.

Example record (hashes abbreviated here; the file carries full
`sha256:` values, and `content_hash()` over the canonical JSON is
what the result record quotes):

```json
{
  "claim_id": "s5-release-conwip",
  "title": "CONWIP release cap improves on-time rate",
  "hypothesis": "Capping releases at the bottleneck buffer raises 48h on-time rate by at least 6pp on held-out seeds.",
  "change_summary": "release_control: passthrough -> conwip cap 40",
  "candidate_arm": {"name": "conwip", "policy": "resilimes",
                    "pack_id": "params/v1", "pack_hash": "sha256:…"},
  "reference_arm": {"name": "passthrough", "policy": "resilimes",
                    "pack_id": "params/v1", "pack_hash": "sha256:…"},
  "baseline_policies": ["fifo", "edd", "cr", "smt_rule"],
  "code_sha": "b7a5d2354a3864ff860921a737759a91e0809808",
  "dataset_id": "smt2020", "data_hash": "sha256:…",
  "horizon_sec": 172800.0, "warmup_sec": 0.0,
  "lot_set": "published dues in 48h window (56 lots/seed)",
  "dev_seeds": [1, 2, 3, 4, 5],
  "held_out_seeds": [14, 15, 16, 17, 18],
  "metrics": [
    {"name": "on_time_pct", "role": "primary",
     "direction": "higher", "unit": "pp"},
    {"name": "qtime_violations", "role": "guardrail",
     "direction": "lower", "unit": "count"},
    {"name": "weighted_tardiness_min", "role": "reported",
     "direction": "lower", "unit": "min"},
    {"name": "completed_routes", "role": "reported",
     "direction": "higher", "unit": "count"},
    {"name": "cycle_time_h", "role": "reported",
     "direction": "lower", "unit": "h"}
  ],
  "min_effect": 6.0,
  "compute_budget": "5 held-out seeds x 6 arms, same engine, dispatch p50/p95 + sim wall time reported per arm",
  "reproduction_tolerance": "per-seed metrics identical on clean checkout (seed-determined engine)",
  "registered_by": "delinjiang123",
  "approved_by": "Toygaolingxiao",
  "registered_at": "2026-12-12T02:00:00+09:00",
  "schema": "prereg/v1"
}
```

Known engine gap for S5: cycle-time p95 and mean WIP are not
`RunResult` fields today, so they cannot be registered metrics until
the engine produces them; registering them now is rejected by the
whitelist, by design.

## Running and judging

1. Run candidate, reference, and all baselines on the registered
   held-out seeds, same engine and book. Record per-seed rows keyed
   by arm name — `{seed, arm, metrics{…}, dispatch_p50_ms,
   dispatch_p95_ms, sim_s}` (compute in the same table, §8.8) — in
   an `ExperimentResult` (schema `prereg-result/v1`) bound by
   `prereg_hash`, code SHA, both pack hashes, and data hash (§8.2).
2. `evaluate()` checks the binding (hash, claim, code, packs, data,
   every arm on every held-out seed, every registered metric finite
   in every row) and applies the registered rule: paired per-seed
   differences candidate minus reference, mean + 95% CI (Student t).
   Verdicts:
   - `supported` — primary CI entirely on the claimed side and mean
     effect at least the registered minimum, no guardrail
     significantly worse;
   - `guardrail_failed` — a guardrail CI is entirely on the worse
     side; this overrides a primary win (§8.6);
   - `not_detected` — everything else, including CI containing 0;
   - `aborted` — the outcome was aborted; it can never be supported.
3. Archive `docs/prereg/<claim_id>.result.json` next to the
   pre-registration whatever the verdict; negative results are
   first-class records (§8.10), with `outcome: "negative"`, and
   `mark_outcome` closes the registry entry.
4. Independent reproduction (§8.9): a clean checkout re-runs the
   registered configuration; deviation must fall inside the
   `reproduction_tolerance` stated in the claim record.

## What this does not do

No simulation runs here, no dispatch behaviour changes, and the
contracts alone do not prove a registration predates its results —
landing on main before the held-out run does. ShadowRun (S3)
measures decision sensitivity inside one run; it does not substitute
for a pre-registered A/B.

Verdict semantics, exactly: `supported` means the paired CI excludes
zero on the claimed side **and** the mean effect reaches the
registered minimum — the CI's favourable bound can still sit below
`min_effect`, so read the interval, not just the verdict word.
Guardrails have no non-inferiority margin: any guardrail whose CI is
entirely on the worse side fails the claim, however small; a
guardrail that worsens within its CI passes. Both are deliberate,
conservative choices, stated here so nobody discovers them from a
surprising verdict.

Residual risks the mechanical layer cannot close, named so reviewers
check them by eye: registering several claims and publishing one
(the registry makes spent seeds visible, but only if every
registration lands on main); weakening the reference arm's pack to
manufacture a gap (both pack hashes are bound and diffable — check
the diff); tuning on dev seeds until the held-out claim is a
formality (dev-seed evaluation counts belong in `compute_budget`).

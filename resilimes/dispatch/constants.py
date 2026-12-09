"""Shared dispatch constants (kept out of ``simulate`` to avoid cycles).

These are the default values of the versioned parameter pack
(``resilimes.dispatch.params``, Issue #170 §3.1): the pack reads them, and
the dispatcher reads the pack. Do not add new tunable thresholds here;
register them as pack fields instead.
"""

# Hard Q-time: re-check a gated origin tool at least this often.
HQ_FALLBACK_SEC = 1800.0
# Lots at least this tight stay in the candidate list when the family cap is on.
SLACK_CANDIDATE_SEC = 7200.0

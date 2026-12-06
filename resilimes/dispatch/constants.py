"""Shared dispatch constants (kept out of ``simulate`` to avoid cycles)."""

# Hard Q-time: re-check a gated origin tool at least this often.
HQ_FALLBACK_SEC = 1800.0
# Lots at least this tight stay in the candidate list when the family cap is on.
SLACK_CANDIDATE_SEC = 7200.0

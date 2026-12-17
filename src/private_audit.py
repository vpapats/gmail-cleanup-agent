"""Public counters and authenticated, run-bound weekly evidence."""
import os
from cryptography.fernet import Fernet

COUNTERS = frozenset("""
kept action_needed digest_and_trash trashed summarized summary_sent restored
feedback_reviewed historical_reviewed historical_relabelled historical_deferred
historical_missing errors
""".split())


def public_counters(stats):
    result = {key: stats[key] for key in COUNTERS if key in stats}
    if not {"summary_sent", "errors"} <= result.keys() or any(
        type(value) is not int or value < 0 for value in result.values()
    ):
        raise ValueError("Invalid public counters")
    return result


def _cipher():
    return Fernet(os.environ["GMAIL_FOMO_STATE_KEY"].strip().encode("ascii"))


def _prefix(run_id):
    return f"weekly-audit-v1:{int(run_id)}\n".encode()


def seal(run_id, raw):
    return _cipher().encrypt(_prefix(run_id) + raw)


def unseal(run_id, token):
    data = _cipher().decrypt(token)
    prefix = _prefix(run_id)
    if not data.startswith(prefix):
        raise ValueError("Audit run mismatch")
    return data[len(prefix):]

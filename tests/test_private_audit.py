from pathlib import Path
import pytest
import yaml
from cryptography.fernet import Fernet, InvalidToken
from src.private_audit import public_counters, seal, unseal


def test_private_evidence(monkeypatch):
    monkeypatch.setenv("GMAIL_FOMO_STATE_KEY", Fernet.generate_key().decode())
    raw = b'{"sender":"private@example.org"}'
    token = seal(12, raw)
    assert b"private" not in token
    assert unseal(12, token) == raw
    with pytest.raises(ValueError):
        unseal(13, token)
    with pytest.raises(InvalidToken):
        unseal(12, token[3:])


def test_public_fields():
    counters = dict(summary_sent=1, errors=0)
    assert public_counters(dict(counters, subject="private", message_id=23)) == counters
    for value in (True, -1, "private", None):
        with pytest.raises(ValueError):
            public_counters(dict(counters, kept=value))


def test_upload_allowlist():
    workflow = yaml.safe_load(Path(".github/workflows/gmail-triage.yml").read_text())
    uploads = [s["with"]["path"].splitlines() for j in workflow["jobs"].values()
               for s in j["steps"] if "upload-artifact" in s.get("uses", "")]
    assert uploads == [["audit/run-result.json", "audit/weekly.fernet"]]

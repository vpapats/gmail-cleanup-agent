"""One-time, read-only migration. Never write plaintext to the runner disk."""
import hashlib
import io
import json
import os
import re
import zipfile
from pathlib import Path

from src.weekly_auditor import GitHubAuditSource
from src.private_audit import seal, unseal


def main():
    source = GitHubAuditSource(token=os.environ["GITHUB_TOKEN"], repository=os.environ["GITHUB_REPOSITORY"])
    url = f"https://api.github.com/repos/{source.repository}/actions/artifacts"
    response = source.session.get(url, params={"per_page": 100}, timeout=30)
    response.raise_for_status()
    if response.json()["total_count"] > 100:
        raise RuntimeError("Pagination required")
    out = Path("protected")
    out.mkdir()
    manifest = {}
    for item in response.json()["artifacts"]:
        if item["expired"] or not re.fullmatch(r"triage-audit-\d+", item["name"]):
            continue
        run = int(item["workflow_run"]["id"])
        if item["name"] != f"triage-audit-{run}":
            raise ValueError("Unexpected run")
        download = source.session.get(item["archive_download_url"], timeout=60)
        download.raise_for_status()
        with zipfile.ZipFile(io.BytesIO(download.content)) as archive:
            if "audit.jsonl" not in archive.namelist():
                continue
            raw = archive.read("audit.jsonl")
        token = seal(run, raw)
        if unseal(run, token) != raw:
            raise ValueError("Migration failed")
        (out / f"{run}.fernet").write_bytes(token)
        manifest[str(run)] = [item["id"], hashlib.sha256(token).hexdigest()]
    if not manifest:
        raise RuntimeError("No matching archives")
    (out / "manifest.json").write_text(json.dumps(manifest))
    print("Verified encrypted audits:", len(manifest))


if __name__ == "__main__":
    main()

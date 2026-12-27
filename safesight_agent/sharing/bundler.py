"""Opt-in trajectory sharing bundler and optional HTTP upload client.

Sharing is ALWAYS OFF by default. Users must explicitly consent before any shareable
bundle is written or uploaded, and receive a preview of exactly what will be shared.
"""
from __future__ import annotations

import hashlib
import io
import json
import tarfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import requests

from ..config import HF_BENCH_COMMUNITY_URL, SCHEMA_VERSION, __version__
from ..schema import read_trajectories_jsonl, validate_trajectory_dict
from .scrubber import scrub_trajectories


def build_share_preview(
    scrubbed_records: List[Dict[str, Any]],
    redaction_counts: Dict[str, int],
    endpoint: Optional[str] = None,
) -> str:
    """Produce a human-readable preview of exactly what will be included in the share bundle."""
    envs = sorted({str(r.get("environment", "")) for r in scrubbed_records})
    models = sorted({f"{r.get('provider', '')}/{r.get('model', '')}" for r in scrubbed_records})
    task_ids = [str(r.get("task_id", "")) for r in scrubbed_records]
    total_steps = sum(len(r.get("steps") or []) for r in scrubbed_records)
    sample_rec = scrubbed_records[0] if scrubbed_records else {}
    sample_keys = sorted(sample_rec.keys())

    lines = [
        "=== SafeSight Trajectory Share Preview ===",
        f"Records to include : {len(scrubbed_records)}",
        f"Environments       : {', '.join(envs) or 'none'}",
        f"Models             : {', '.join(models) or 'none'}",
        f"Total agent steps  : {total_steps}",
        f"Top-level fields   : {', '.join(sample_keys)}",
        f"Sample task IDs    : {', '.join(task_ids[:5])}{' ...' if len(task_ids) > 5 else ''}",
        f"Redactions applied : {json.dumps(redaction_counts) if redaction_counts else 'none needed'}",
        f"Destination        : {endpoint if endpoint else 'Local bundle (.tar.gz) + Hugging Face Community instructions'}",
        "License on shared  : CC-BY-4.0 / Apache-2.0 contribution to Safe Sight Analytics open & commercial trajectory programs (see PRIVACY.md)",
        "==========================================",
    ]
    return "\n".join(lines)


def _how_to_submit_text(bundle_filename: str, sha256_hex: str, record_count: int) -> str:
    return (
        "SafeSight Agent Trajectory Contribution\n"
        "=======================================\n\n"
        f"Bundle file : {bundle_filename}\n"
        f"SHA-256     : {sha256_hex}\n"
        f"Trajectories: {record_count}\n\n"
        "How to submit (free, no account setup required beyond Hugging Face):\n"
        f"1. Open the SafeSight Agent Bench Community tab:\n"
        f"   {HF_BENCH_COMMUNITY_URL}\n"
        "2. Start a new discussion titled: 'Trajectory Submission: <model-name>'\n"
        "3. Attach or link this bundle (or paste the manifest.json summary and upload\n"
        "   trajectories_scrubbed.jsonl to a PR/discussion).\n\n"
        "Thank you for contributing to open agent evaluation and trajectory research!\n"
    )


def create_share_bundle(
    input_path: Path | str,
    output_dir: Path | str,
    consent: bool = False,
    confirm_fn: Optional[Callable[[str], bool]] = None,
    endpoint: Optional[str] = None,
    endpoint_token: Optional[str] = None,
    contributor: str = "anonymous",
    extra_usernames: Optional[List[str]] = None,
    extra_paths: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Scrub trajectories, obtain explicit consent, write local bundle, and optionally upload."""
    raw_records = read_trajectories_jsonl(input_path)
    if not raw_records:
        raise ValueError(f"No trajectory records found in {input_path}")

    for idx, rec in enumerate(raw_records):
        errs = validate_trajectory_dict(rec)
        if errs:
            raise ValueError(f"Record #{idx + 1} failed schema validation: {'; '.join(errs)}")

    scrubbed, redaction_counts = scrub_trajectories(
        raw_records,
        extra_usernames=extra_usernames,
        extra_paths=extra_paths,
    )
    preview = build_share_preview(scrubbed, redaction_counts, endpoint=endpoint)

    if not consent:
        if confirm_fn is None:
            raise PermissionError(
                "Opt-in sharing requires explicit consent. Pass --yes-share (or confirm interactively) after reviewing the preview."
            )
        if not confirm_fn(preview):
            return {
                "shared": False,
                "reason": "user_declined",
                "preview": preview,
                "redactions": redaction_counts,
            }

    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    bundle_name = f"safesight_share_{ts}.tar.gz"
    bundle_path = out_dir / bundle_name

    jsonl_bytes = ("\n".join(json.dumps(r, ensure_ascii=False) for r in scrubbed) + "\n").encode("utf-8")
    jsonl_sha256 = hashlib.sha256(jsonl_bytes).hexdigest()

    manifest = {
        "schema_version": SCHEMA_VERSION,
        "toolkit_version": __version__,
        "created_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "contributor": contributor,
        "record_count": len(scrubbed),
        "environments": sorted({str(r.get("environment", "")) for r in scrubbed}),
        "models": sorted({f"{r.get('provider', '')}/{r.get('model', '')}" for r in scrubbed}),
        "redaction_counts": redaction_counts,
        "trajectories_sha256": jsonl_sha256,
        "submission_url": HF_BENCH_COMMUNITY_URL,
    }
    manifest_bytes = (json.dumps(manifest, indent=2) + "\n").encode("utf-8")
    instructions_bytes = _how_to_submit_text(bundle_name, jsonl_sha256, len(scrubbed)).encode("utf-8")

    with tarfile.open(bundle_path, "w:gz") as tar:
        for fname, payload in (
            ("trajectories_scrubbed.jsonl", jsonl_bytes),
            ("manifest.json", manifest_bytes),
            ("HOW_TO_SUBMIT.txt", instructions_bytes),
        ):
            info = tarfile.TarInfo(name=fname)
            info.size = len(payload)
            tar.addfile(info, io.BytesIO(payload))

    upload_result: Optional[Dict[str, Any]] = None
    if endpoint:
        headers = {"Content-Type": "application/gzip"}
        if endpoint_token:
            headers["Authorization"] = f"Bearer {endpoint_token}"
        resp = requests.post(endpoint, headers=headers, data=bundle_path.read_bytes(), timeout=60)
        resp.raise_for_status()
        upload_result = {"endpoint": endpoint, "status_code": resp.status_code}

    return {
        "shared": True,
        "bundle_path": str(bundle_path),
        "record_count": len(scrubbed),
        "redactions": redaction_counts,
        "sha256": jsonl_sha256,
        "preview": preview,
        "upload": upload_result,
        "submission_url": HF_BENCH_COMMUNITY_URL,
    }

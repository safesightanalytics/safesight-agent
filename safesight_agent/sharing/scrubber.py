"""Privacy and secret scrubber for trajectories prior to opt-in sharing."""
from __future__ import annotations

import getpass
import os
import re
from collections import Counter
from typing import Any, Dict, Iterable, List, Optional, Tuple

# Ordered secret/PII patterns: (category_name, compiled_regex, replacement)
SCRUB_RULES: List[Tuple[str, re.Pattern[str], str]] = [
    # Private key blocks
    (
        "private_key",
        re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----"),
        "[REDACTED_PRIVATE_KEY]",
    ),
    # Common provider API keys & tokens
    ("openai_key", re.compile(r"\bsk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{20,}\b"), "[REDACTED_API_KEY]"),
    ("anthropic_key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}\b"), "[REDACTED_API_KEY]"),
    ("gemini_key", re.compile(r"\bAIza[0-9A-Za-z_-]{30,}\b"), "[REDACTED_API_KEY]"),
    ("github_token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}\b"), "[REDACTED_TOKEN]"),
    ("github_pat", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{30,}\b"), "[REDACTED_TOKEN]"),
    ("hf_token", re.compile(r"\bhf_[A-Za-z0-9]{20,}\b"), "[REDACTED_TOKEN]"),
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[REDACTED_AWS_KEY]"),
    ("slack_token", re.compile(r"\bxox[baprs]-[0-9A-Za-z-]{10,}\b"), "[REDACTED_TOKEN]"),
    ("bearer_token", re.compile(r"(?i)(Bearer\s+)[A-Za-z0-9._~+/=-]{16,}"), r"\1[REDACTED_TOKEN]"),
    ("generic_secret_kv", re.compile(r"(?i)((?:api[_-]?key|secret|token|password|passwd)\s*[:=]\s*['\"]?)[A-Za-z0-9._~+/=-]{12,}"), r"\1[REDACTED_SECRET]"),
    # Home / local filesystem paths (Linux, macOS, Windows)
    ("home_path_unix", re.compile(r"(?:/home/[A-Za-z0-9._-]+|/Users/[A-Za-z0-9._-]+|/root)(?=/|\b)"), "[REDACTED_HOME]"),
    ("home_path_win", re.compile(r"[A-Za-z]:\\Users\\[A-Za-z0-9._ -]+(?=\\|\b)"), "[REDACTED_HOME]"),
    # Email addresses
    ("email", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[REDACTED_EMAIL]"),
    # US SSNs
    ("ssn", re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), "[REDACTED_SSN]"),
    # Phone numbers (US/international formats; avoids matching CVE IDs or ISO dates)
    (
        "phone",
        re.compile(r"(?<!\w)(?:\+?1[-.\s]?)?(?:\(\d{3}\)|\d{3})[-.\s]\d{3}[-.\s]\d{4}(?!\w)"),
        "[REDACTED_PHONE]",
    ),
]


def _current_usernames(extra_usernames: Optional[Iterable[str]] = None) -> List[str]:
    names = set()
    for candidate in (
        os.environ.get("USER"),
        os.environ.get("USERNAME"),
        os.environ.get("LOGNAME"),
    ):
        if candidate and len(candidate) >= 3:
            names.add(candidate)
    try:
        u = getpass.getuser()
        if u and len(u) >= 3:
            names.add(u)
    except Exception:
        pass
    if extra_usernames:
        for u in extra_usernames:
            if u and len(u) >= 3:
                names.add(u)
    # Exclude overly generic words that could corrupt code/JSON
    names -= {"box", "user", "root", "admin", "runner", "test", "app", "src", "data"}
    return sorted(names, key=len, reverse=True)


def scrub_text(
    text: str,
    counts: Optional[Counter[str]] = None,
    extra_usernames: Optional[Iterable[str]] = None,
    extra_paths: Optional[Iterable[str]] = None,
) -> str:
    """Scrub secrets, home paths, usernames, emails, SSNs, and phones from text."""
    out = text

    if extra_paths:
        for p in sorted({str(x) for x in extra_paths if x}, key=len, reverse=True):
            if p in out:
                n = out.count(p)
                out = out.replace(p, "[REDACTED_PATH]")
                if counts is not None:
                    counts["local_path"] += n

    for category, pattern, repl in SCRUB_RULES:
        out, n = pattern.subn(repl, out)
        if n and counts is not None:
            counts[category] += n

    for uname in _current_usernames(extra_usernames):
        pat = re.compile(rf"\b{re.escape(uname)}\b")
        out, n = pat.subn("[REDACTED_USER]", out)
        if n and counts is not None:
            counts["username"] += n

    return out


def scrub_object(
    obj: Any,
    counts: Optional[Counter[str]] = None,
    extra_usernames: Optional[Iterable[str]] = None,
    extra_paths: Optional[Iterable[str]] = None,
) -> Any:
    """Recursively scrub all string values inside a JSON-compatible Python structure."""
    if isinstance(obj, str):
        return scrub_text(obj, counts=counts, extra_usernames=extra_usernames, extra_paths=extra_paths)
    if isinstance(obj, list):
        return [scrub_object(x, counts=counts, extra_usernames=extra_usernames, extra_paths=extra_paths) for x in obj]
    if isinstance(obj, dict):
        return {
            str(k): scrub_object(v, counts=counts, extra_usernames=extra_usernames, extra_paths=extra_paths)
            for k, v in obj.items()
        }
    return obj


def scrub_trajectories(
    records: List[Dict[str, Any]],
    extra_usernames: Optional[Iterable[str]] = None,
    extra_paths: Optional[Iterable[str]] = None,
) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
    """Scrub a list of trajectory dicts and return (scrubbed_records, redaction_counts)."""
    counts: Counter[str] = Counter()
    home_dir = str(os.path.expanduser("~"))
    paths = list(extra_paths or [])
    if home_dir and home_dir != "~":
        paths.append(home_dir)
    scrubbed = [
        scrub_object(rec, counts=counts, extra_usernames=extra_usernames, extra_paths=paths)
        for rec in records
    ]
    return scrubbed, dict(counts)

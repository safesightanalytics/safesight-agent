"""Configuration constants and default paths for safesight-agent."""
from __future__ import annotations

import os
from pathlib import Path

__version__ = "0.1.0"
SCHEMA_VERSION = "safesight.trajectory.v1"

HF_BENCH_REPO = "safesightanalytics/safesight-agent-bench"
HF_LEADERBOARD_URL = "https://huggingface.co/spaces/safesightanalytics/safesight-agent-bench-leaderboard"
HF_BENCH_COMMUNITY_URL = "https://huggingface.co/datasets/safesightanalytics/safesight-agent-bench/discussions"
HF_CVE_FIX_SAMPLE_URL = "https://huggingface.co/datasets/safesightanalytics/safesight-cve-fix-tasks-sample"


def package_root() -> Path:
    return Path(__file__).resolve().parent


def repo_data_dir() -> Path:
    """Locate the bundled sample data directory.

    Checks SAFESIGHT_DATA_DIR, then the data shipped inside the installed package,
    then the repository-level ``data/`` directory (source checkout), then ``./data``.
    """
    env_dir = os.environ.get("SAFESIGHT_DATA_DIR")
    if env_dir:
        return Path(env_dir)
    for cand in (package_root() / "data", package_root().parent / "data", Path.cwd() / "data"):
        if (cand / "cve_fix_sample.jsonl").exists():
            return cand
    return package_root() / "data"


def default_cache_dir() -> Path:
    env_dir = os.environ.get("SAFESIGHT_CACHE_DIR")
    if env_dir:
        return Path(env_dir)
    return Path.home() / ".cache" / "safesight-agent"


def default_cve_fix_tasks_path() -> Path:
    return repo_data_dir() / "cve_fix_sample.jsonl"

"""Sandboxed CVE-Fix coding environment and local evaluation harness."""
from .sandbox import CVEFixSandbox
from .harness import evaluate_patch, evaluate_predictions, load_cve_fix_tasks, apply_patch, ensure_bare_repo
from .tools import CVE_FIX_SCHEMAS_OPENAI, CVE_FIX_SCHEMAS_ANTHROPIC, CVE_FIX_SCHEMAS_GEMINI

__all__ = [
    "CVEFixSandbox",
    "evaluate_patch",
    "evaluate_predictions",
    "load_cve_fix_tasks",
    "apply_patch",
    "ensure_bare_repo",
    "CVE_FIX_SCHEMAS_OPENAI",
    "CVE_FIX_SCHEMAS_ANTHROPIC",
    "CVE_FIX_SCHEMAS_GEMINI",
]

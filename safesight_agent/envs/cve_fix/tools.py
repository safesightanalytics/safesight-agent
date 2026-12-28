"""Tool schemas for the sandboxed CVE-Fix coding agent (OpenAI, Anthropic, Gemini)."""
from __future__ import annotations

from typing import Any, Dict, List

CVE_FIX_TOOLS_SPEC: List[Dict[str, Any]] = [
    {
        "name": "list_files",
        "description": "List files in the checked-out repository relative to a directory.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Relative directory path (default '.')"},
                "max_depth": {"type": "integer", "description": "Maximum directory depth (default 3, max 6)"},
            },
        },
    },
    {
        "name": "read_file",
        "description": "Read a file from the repository with 1-based line numbers.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Relative file path inside the repository"},
                "start_line": {"type": "integer", "description": "1-based starting line (default 1)"},
                "end_line": {"type": "integer", "description": "1-based ending line inclusive (default 200)"},
            },
            "required": ["path"],
        },
    },
    {
        "name": "search_code",
        "description": "Search for a literal string or regex pattern across repository files.",
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search string or pattern"},
                "path": {"type": "string", "description": "Optional relative subpath to restrict search"},
                "max_results": {"type": "integer", "description": "Maximum matches to return (default 30)"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "edit_file",
        "description": "Edit a file by replacing an exact substring old_text with new_text (old_text must occur exactly once; do not include the line numbers shown by read_file). Use empty old_text to create/overwrite a file.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Relative file path inside the repository"},
                "old_text": {"type": "string", "description": "Exact existing text to replace (must occur once)"},
                "new_text": {"type": "string", "description": "Replacement text"},
            },
            "required": ["path", "old_text", "new_text"],
        },
    },
    {
        "name": "str_replace",
        "description": "Edit an existing file by replacing the exact text old_str with new_str (str_replace-style edit). old_str must match exactly once, including whitespace and indentation; do not include the line numbers shown by read_file.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Relative file path inside the repository"},
                "old_str": {"type": "string", "description": "Exact existing text to replace (must occur exactly once)"},
                "new_str": {"type": "string", "description": "Replacement text"},
            },
            "required": ["path", "old_str", "new_str"],
        },
    },
    {
        "name": "write_file",
        "description": "Create a new file, or overwrite an existing file, with the given content. Prefer edit_file or str_replace for small changes to existing files.",
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Relative file path inside the repository"},
                "content": {"type": "string", "description": "Full content to write"},
            },
            "required": ["path", "content"],
        },
    },
    {
        "name": "run_shell",
        "description": "Run a shell command inside the repository checkout (e.g. run tests, inspect git status or git diff). No network access; dependencies cannot be downloaded.",
        "parameters": {
            "type": "object",
            "properties": {
                "command": {"type": "string", "description": "Shell command to execute"},
                "timeout": {"type": "integer", "description": "Timeout in seconds (default 60, max 180)"},
            },
            "required": ["command"],
        },
    },
    {
        "name": "git_diff",
        "description": "Return the current unified git diff of modified tracked files in the repository.",
        "parameters": {
            "type": "object",
            "properties": {},
        },
    },
    {
        "name": "submit_patch",
        "description": "Finish the task and submit the current git diff (including new files) as your patch. Call this after you have edited the code and checked the change.",
        "parameters": {
            "type": "object",
            "properties": {
                "summary": {"type": "string", "description": "Short summary of the fix implemented"},
            },
        },
    },
]

CVE_FIX_SCHEMAS_OPENAI: List[Dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": t["name"],
            "description": t["description"],
            "parameters": t["parameters"],
        },
    }
    for t in CVE_FIX_TOOLS_SPEC
]

CVE_FIX_SCHEMAS_ANTHROPIC: List[Dict[str, Any]] = [
    {
        "name": t["name"],
        "description": t["description"],
        "input_schema": t["parameters"],
    }
    for t in CVE_FIX_TOOLS_SPEC
]


def _to_gemini_schema(node: Any) -> Any:
    if isinstance(node, dict):
        out = {}
        for k, v in node.items():
            if k == "type" and isinstance(v, str):
                out[k] = v.upper()
            else:
                out[k] = _to_gemini_schema(v)
        return out
    if isinstance(node, list):
        return [_to_gemini_schema(x) for x in node]
    return node


CVE_FIX_SCHEMAS_GEMINI: List[Dict[str, Any]] = [
    {
        "name": t["name"],
        "description": t["description"],
        "parameters": _to_gemini_schema(t["parameters"]),
    }
    for t in CVE_FIX_TOOLS_SPEC
]

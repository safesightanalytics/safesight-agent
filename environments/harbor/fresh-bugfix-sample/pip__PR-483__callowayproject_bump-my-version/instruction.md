# Bug Fix Task: Fix the position get_nested_value errors report when a key repeats in the path

- **Repository:** `callowayproject/bump-my-version` (python)
- **Affected area:** `bumpversion`

### Context

#### Why

`keys.index(key)` returns the first position of that key name. When a name repeats in the path, the error points at the wrong place. #481 fixed this for `set_nested_value()`; `get_nested_value()` still had it:

```python
from bumpversion.utils import get_nested_value

get_nested_value({"tool": {"docs": {"version": {"source": "file"}}}}, "tool.docs.version.version")
# KeyError: "Key 'version' not found at 'tool.docs'"      (should say 'tool.docs.version')

get_nested_value({"version": "1.2.3"}, "version.version")
# ValueError: Element at '' is not a dictionary            (should say 'version')
```

These messages are what a user sees when a `key_path` such as `project.version` in a data file does not lead where it should, so a wrong location sends them looking in the wrong place. Which exception is raised, and the value returned for a valid path, are unchanged.

#### How it was tested

[Description truncated for brevity.]

## Instructions
Fix the bug in `callowayproject/bump-my-version` starting from the checked-out base commit. Make only the minimal source changes needed to resolve the issue, and ensure both the regression tests for this bug and the existing test suite pass.

## Instructions

- The repository `callowayproject/bump-my-version` is checked out at the base commit `5970bc177cc30e7b1f287ffc035ec8523cf5c814` in `/repo`.
- Edit the source code in `/repo` so the issue above is fixed.
- Do not modify test files. The grader restores test files and then applies its own tests, so edits to tests do not help.
- Your changes are graded automatically after you finish. Leave your edits in the working tree; you do not need to commit.
- There is no network access.

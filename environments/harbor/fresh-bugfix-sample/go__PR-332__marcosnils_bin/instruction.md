# Bug Fix Task: fix(config): create ~/.local/bin when it is in PATH but missing

- **Repository:** `marcosnils/bin` (go)
- **Affected area:** `pkg/config`

### Reported issue

**Create .local/bin if it doesn't exist ("Could not find a PATH directory automatically" error)**

I've added /home/user/.local/bin to my PATH variable but was still getting this error:
```Could not find a PATH directory automatically, falling back to manual selection```

After reading the source code I found out it checks if a directory exists and is writeable in one go (config_unix.go:28):
```
err := checkDirExistsAndWritable(p)
if err != nil {
	log.Debugf("Error [%s] checking path", err)
	continue
}
```
This leads to the aforementioned error even if the PATH var is set correctly and it's just that the directory doesn't exist. As it's in user home directory I see no problem in creating it automatically. But if this is not the case, the error message should be changed because currently it's misleading.

I can make the PR myself (though I'm not really familiar with golang) but I just wanted to know if it's worth doing in advance.

## Instructions
Fix the bug in `marcosnils/bin` starting from the checked-out base commit. Make only the minimal source changes needed to resolve the issue, and ensure both the regression tests for this bug and the existing test suite pass.

## Instructions

- The repository `marcosnils/bin` is checked out at the base commit `b8bc9653dd4ce95e54cad4be7f7d03fd28da0f65` in `/repo`.
- Edit the source code in `/repo` so the issue above is fixed.
- Do not modify test files. The grader restores test files and then applies its own tests, so edits to tests do not help.
- Your changes are graded automatically after you finish. Leave your edits in the working tree; you do not need to commit.
- There is no network access.

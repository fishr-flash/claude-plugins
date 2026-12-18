---
name: rg-search
description: Use when searching file contents or listing files through the terminal (Bash) instead of grep, find or ls -R.
---

# Search with ripgrep

Applies to searches you run through the terminal. Your dedicated search tools
(such as Grep and Glob) remain allowed.

- Search file contents with `rg`, not `grep`: `rg -n 'pattern' path`.
- List files with `rg --files`, not `find`; filter with `-g 'glob'`.
- `rg` skips hidden and git-ignored files. Add `--hidden` or `-uu` when you need them.
- If `rg` is not available (`command -v rg` prints nothing, which is possible
  outside the Dev Container), use `grep -rn` and `find` instead.

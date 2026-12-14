"""PostToolUse hook: after Claude edits a source or test file, run the test suite.

On failure, exit 2 so Claude Code shows the failing output to Claude (the edit is not undone,
but Claude sees it must fix the code). Works for both roombook-py and roombook-ts.
"""

import json
import os
import subprocess
import sys
from pathlib import Path


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except json.JSONDecodeError:
        event = {}
    path = (event.get("tool_input") or {}).get("file_path", "").replace("\\", "/")
    if not path.endswith((".py", ".ts")):
        return 0  # docs, specs, json: nothing to run
    if "/tests/" in f"/{path}":
        return 0  # writing a failing test first is the point (TDD); check after src/ changes

    root = Path(os.environ.get("CLAUDE_PROJECT_DIR") or event.get("cwd") or ".")
    if (root / "pyproject.toml").exists():
        cmd = [sys.executable, "-m", "pytest", "-q", "-x", "--no-header"]
    elif (root / "package.json").exists():
        cmd = ["npx", "vitest", "run", "--reporter=dot"]
    else:
        return 0

    try:
        result = subprocess.run(cmd, cwd=root, capture_output=True, text=True, timeout=110)
    except (OSError, subprocess.TimeoutExpired) as err:
        print(f"Test hook could not run tests: {err}", file=sys.stderr)
        return 1  # non-blocking notice
    if result.returncode != 0:
        tail = (result.stdout + result.stderr).strip().splitlines()[-40:]
        print("Tests failed after this edit:\n" + "\n".join(tail), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

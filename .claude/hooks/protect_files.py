"""PreToolUse hook: block edits to protected files.

Claude Code sends the tool call as JSON on stdin. Exit 2 blocks the call and shows stderr to
Claude as the reason. Exit 0 lets it through. Anything unexpected also exits 2 (fail closed).
"""

import json
import sys
from pathlib import PurePosixPath

# Add your own: e.g. "docs/arena/core-rules.md" (the arena's fixed rules).
PROTECTED_FILES = {".env"}
PROTECTED_DIRS_JSON = {"data"}  # data/*.json is runtime data (ADR 0001)


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except (json.JSONDecodeError, UnicodeDecodeError):
        print("Blocked: the protect-files hook could not read the tool call.", file=sys.stderr)
        return 2
    raw = (event.get("tool_input") or {}).get("file_path", "")
    if not raw:
        return 0
    path = PurePosixPath(raw.replace("\\", "/"))  # Windows paths use backslashes
    text = str(path)
    if path.name in PROTECTED_FILES or path.name.startswith(".env."):
        print(f"Blocked: {raw} holds secrets and must not be edited by the agent.", file=sys.stderr)
        return 2
    if path.parent.name in PROTECTED_DIRS_JSON and path.suffix == ".json":
        print(f"Blocked: {raw} is runtime data (ADR 0001). Change bookings through the CLI or tests.",
              file=sys.stderr)
        return 2
    if any(text.endswith(p) for p in PROTECTED_FILES if "/" in p):
        print(f"Blocked: {raw} is protected in this project.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

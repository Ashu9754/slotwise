"""Block edits to files that people, not agents, should change."""
import json
import sys

PROTECTED = (".env", "migrations/applied/", ".github/workflows/")

path = json.load(sys.stdin).get("tool_input", {}).get("file_path", "")
path = path.replace("\\", "/")
for pattern in PROTECTED:
    if pattern in path:
        print(f"Blocked: {path} is protected ({pattern}). "
              "Explain the change you need instead.", file=sys.stderr)
        sys.exit(2)  # 2 blocks the edit and sends the message to the agent

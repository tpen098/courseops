"""A stand-in for the GitHub CLI, so publishing is tested without GitHub.

State lives in the JSON file named by FAKE_GH_STATE: ``signed_in``, ``login``,
``existing`` repositories, and the ``created`` ones it appends, each with its
visibility and the files Git tracks in its source folder.
"""

import json
import os
import subprocess
import sys
from pathlib import Path


def main(args):
    state_path = Path(os.environ["FAKE_GH_STATE"])
    state = json.loads(state_path.read_text(encoding="utf-8"))
    state.setdefault("calls", []).append(args)
    code = 0
    if args[:2] == ["auth", "status"]:
        code = 0 if state.get("signed_in", True) else 1
    elif args[:2] == ["api", "user"]:
        print(state.get("login", "someone"))
    elif args[:2] == ["repo", "view"]:
        code = 0 if args[2] in state.get("existing", []) else 1
    elif args[:2] == ["repo", "create"]:
        source = Path(args[args.index("--source") + 1])
        files = subprocess.run(
            ["git", "ls-files"], cwd=source, capture_output=True, text=True, check=True
        ).stdout.split()
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=source, capture_output=True)
        if head.returncode != 0 or "--push" not in args:
            print("nothing to push", file=sys.stderr)
            code = 1
        else:
            visibility = "private" if "--private" in args else "public"
            state.setdefault("created", []).append(
                {"name": args[2], "visibility": visibility, "files": files}
            )
    else:
        code = 2
    state_path.write_text(json.dumps(state), encoding="utf-8")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

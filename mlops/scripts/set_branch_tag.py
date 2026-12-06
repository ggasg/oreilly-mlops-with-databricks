"""Write the current git branch as the `branch_tag` bundle variable for `dev`.

Local developer tool, not a Databricks job script. It writes
`.databricks/bundle/dev/variable-overrides.json`, which the Databricks CLI reads
on every `bundle` command, whether run from a terminal or by the VS Code
extension. Slashes become underscores: `feat/naming-conv` -> `feat_naming-conv`.

Runs automatically on every `git checkout` / `git switch` once the hook is
installed (see CLAUDE.md, "dev naming convention"). To run it by hand, e.g. right
after cloning: `uv run scripts/set_branch_tag.py` from `mlops/`.
"""

import json
import subprocess
from pathlib import Path

OVERRIDES = (
    Path(__file__).resolve().parents[1]
    / ".databricks"
    / "bundle"
    / "dev"
    / "variable-overrides.json"
)


def current_branch() -> str:
    """Return the checked-out branch name, or "" on a detached HEAD."""
    result = subprocess.run(
        ["git", "branch", "--show-current"],
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout.strip()


def main() -> None:
    """Set `branch_tag` in the overrides file, keeping any other overrides."""
    branch = current_branch()
    if not branch:
        print("set_branch_tag: detached HEAD, branch_tag left unchanged")
        return

    overrides = json.loads(OVERRIDES.read_text()) if OVERRIDES.exists() else {}
    overrides["branch_tag"] = branch.replace("/", "_")
    OVERRIDES.parent.mkdir(parents=True, exist_ok=True)
    OVERRIDES.write_text(json.dumps(overrides, indent=2) + "\n")
    print(f"set_branch_tag: branch_tag={overrides['branch_tag']}")


if __name__ == "__main__":
    main()

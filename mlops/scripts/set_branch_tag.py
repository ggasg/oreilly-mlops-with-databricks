# ruff: noqa: SIM112
"""Write the current git branch as the `branch_tag` bundle variable for `dev`.

Local developer tool, not a Databricks job script. It writes
`.databricks/bundle/dev/variable-overrides.json`, which the Databricks CLI reads
on every `bundle` command, whether run from a terminal or by the VS Code
extension. Slashes become underscores: `feat/naming-conv` -> `feat_naming-conv`.

The bundle runs it as its `experimental.scripts.preinit` script, i.e. before every
`bundle` command and before variables are read, so the value always matches the
checked-out branch (see CLAUDE.md, "dev naming convention"). Standard library only,
run with `python3`. On a detached HEAD (e.g. in CD) it changes nothing.
"""

import json
import os
import subprocess
import sys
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

    branch_tag = branch.replace("/", "_")
    # The CLI matches BUNDLE_VAR_<name> case-sensitively, hence the lowercase
    # name (SIM112 is silenced for it at the top of the file).
    # BUNDLE_VAR_branch_tag beats the overrides file, so a stale export would
    # silently deploy to another branch's folder. Stop the bundle command instead.
    env_tag = os.environ.get("BUNDLE_VAR_branch_tag")
    if env_tag is not None and env_tag != branch_tag:
        sys.exit(
            f"set_branch_tag: BUNDLE_VAR_branch_tag={env_tag} does not match the "
            f"current branch ({branch_tag}). Run `unset BUNDLE_VAR_branch_tag`."
        )

    overrides = json.loads(OVERRIDES.read_text()) if OVERRIDES.exists() else {}
    overrides["branch_tag"] = branch_tag
    OVERRIDES.parent.mkdir(parents=True, exist_ok=True)
    OVERRIDES.write_text(json.dumps(overrides, indent=2) + "\n")
    print(f"set_branch_tag: branch_tag={overrides['branch_tag']}")


if __name__ == "__main__":
    main()

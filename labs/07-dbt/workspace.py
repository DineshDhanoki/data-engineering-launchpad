"""Prepare or safely remove the local dbt lab workspace."""

import argparse
import json
import shutil
from pathlib import Path

LAB_DIRECTORY = Path(__file__).resolve().parent
DEFAULT_WORKSPACE = LAB_DIRECTORY / "generated"
MARKER = ".dbt-lab-workspace"
MARKER_CONTENT = "data-engineering-launchpad-dbt-lab-v1\n"


class WorkspaceError(ValueError):
    """Workspace is unsafe or not owned by this lab."""


def prepare_workspace(workspace: Path) -> dict[str, str]:
    if workspace.is_symlink():
        raise WorkspaceError("workspace must not be a symbolic link")
    workspace.mkdir(parents=True, exist_ok=True)
    marker = workspace / MARKER
    existing = [entry for entry in workspace.iterdir() if entry.name != MARKER]
    if existing and not marker.is_file():
        raise WorkspaceError("refusing to adopt a non-empty unmarked workspace")
    if marker.exists() and marker.read_text(encoding="utf-8") != MARKER_CONTENT:
        raise WorkspaceError("workspace marker has unexpected content")
    marker.write_text(MARKER_CONTENT, encoding="utf-8")
    return {"status": "ready", "workspace": str(workspace)}


def clean_workspace(workspace: Path) -> dict[str, str]:
    if not workspace.exists():
        return {"status": "already clean", "workspace": str(workspace)}
    if workspace.is_symlink() or not workspace.is_dir():
        raise WorkspaceError("workspace must be a real directory")
    marker = workspace / MARKER
    if not marker.is_file() or marker.read_text(encoding="utf-8") != MARKER_CONTENT:
        raise WorkspaceError("refusing to clean a workspace without the exact lab marker")
    for entry in workspace.iterdir():
        if entry == marker:
            continue
        if entry.is_symlink() or entry.is_file():
            entry.unlink()
        elif entry.is_dir():
            shutil.rmtree(entry)
    marker.unlink()
    workspace.rmdir()
    return {"status": "removed", "workspace": str(workspace)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "clean"))
    args = parser.parse_args()
    try:
        if args.action == "prepare":
            result = prepare_workspace(DEFAULT_WORKSPACE)
        else:
            result = clean_workspace(DEFAULT_WORKSPACE)
    except (OSError, UnicodeError, WorkspaceError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()

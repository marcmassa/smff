"""The files of a new project, written in an empty folder; render_install.py takes them to their destination.

Part of the renderer; the entry point and CLI are in render.py.
"""
from pathlib import Path
import json
import shutil
import sys

from render_install import destination

# What a new project gets from .agents/skeletons/, in place of the documents of the source.
DOCUMENTS = ("PROJECT.md", "README.md", "DESIGN.md")


def _ignore_agents(dirpath: str, names: list[str]) -> set[str]:
    ignored = {"__pycache__"}
    if Path(dirpath).name == "subagents":
        ignored.add("templates")
    return ignored


def _write_consumer_state(dest: Path) -> None:
    feature_list = {
        "project": "smff:write The project's name",
        "description": "The features of this project and the rules for working on them",
        "rules": {
            "maxConcurrent": 1,
            "requireSpec": True,
            "requireTests": True,
            "requireCheck": True,
            "validStatus": ["pending", "spec_ready", "in_progress", "done", "blocked"],
        },
        "features": [],
    }
    (dest / "feature_list.json").write_text(
        json.dumps(feature_list, indent=2, ensure_ascii=False) + "\n"
    )
    progress = dest / "progress"
    progress.mkdir(exist_ok=True)
    files = {
        "current.md": (
            "# Current Session State — {YYYY-MM-DD}\n\n"
            "## Active Task\n\n"
            "None. Run /init before starting a feature.\n\n"
            "## Progress\n\n"
            "- [ ] Shape the manifest with /init\n\n"
            "## Pending\n\n"
            "- None\n\n"
            "## Blockers\n\n"
            "- None\n\n"
            "## Next Step\n\n"
            "Run /init.\n"
        ),
        "progress.md": (
            "# Progress Log\n\n"
            "Append-only chronological log of project progress.\n\n"
            "## Entry Format\n\n"
            "```\n"
            "{YYYY-MM-DD} | {type} | {brief title} | {affected files} | {next step}\n"
            "```\n"
        ),
        "backlog.md": (
            "# Backlog\n\n"
            "Prioritized list of pending features for the project. Empty until the first one.\n"
        ),
        "decisions.md": (
            "# Decisions\n\n"
            "Append-only log of architectural decisions.\n"
        ),
        "handoff.md": (
            "# Handoff\n\n"
            "Notes for the next session. Empty until the first handoff.\n"
        ),
    }
    for name, body in files.items():
        (progress / name).write_text(body)


def export_template(root: Path, dest: Path) -> int:
    """Copy the portable template payload into dest. Refuse a non-empty dest."""
    try:
        dest = destination(root, dest)
        if dest.exists() and any(dest.iterdir()):
            raise ValueError(f"destination {dest} exists and is not empty")
    except (ValueError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    files = {f".agents/skeletons/{name}": name for name in DOCUMENTS}
    # SMFF's licence travels with its files. An installed project has it there already: its LICENSE is its own.
    if not (root / ".agents/LICENSE").is_file():
        files["LICENSE"] = ".agents/LICENSE"
    files.update((rel, rel) for rel in (
        "AGENTS.md",
        "check.sh",
        ".gitignore",
        "docs/sdd.md",
        "hooks/run-hooks.sh",
        "hooks/on-spec-created_validate.sh",
        "hooks/on-feature-done_notify.sh",
        "hooks/on-check-pass_ci.sh",
    ))
    missing = [rel for rel in files if not (root / rel).is_file()]
    if missing:
        print(f"ERROR: the source does not have {', '.join(missing)}", file=sys.stderr)
        return 1
    created = not dest.exists()
    try:
        dest.mkdir(exist_ok=True)
        for rel, place in files.items():
            target = dest / place
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(root / rel, target)
        shutil.copytree(root / ".agents", dest / ".agents", ignore=_ignore_agents, dirs_exist_ok=True)
        (dest / "specs").mkdir(exist_ok=True)
        shutil.copy2(root / "specs" / "README.md", dest / "specs" / "README.md")
        shutil.copytree(
            root / "specs" / "templates",
            dest / "specs" / "templates",
            dirs_exist_ok=True,
        )
        steering_dest = dest / "steering"
        steering_dest.mkdir(exist_ok=True)
        for src in sorted((root / "steering").glob("*.md")):
            shutil.copy2(src, steering_dest / src.name)
        _write_consumer_state(dest)
    except Exception as exc:
        print(f"ERROR: export failed: {exc}", file=sys.stderr)
        if created and dest.exists():
            shutil.rmtree(dest, ignore_errors=True)
        return 1
    return 0

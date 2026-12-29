"""Build the project's roles and permissions for init --apply. The shell wrapper renders and validates them."""
from pathlib import Path
from typing import Any
import datetime
import os
import re
import subprocess
import sys

from render_adapters import RENDERERS
from render_core import _publish, detect_stack, matches_condition, save_manifest
from render_init import SCAFFOLD_ONLY_FIELDS
from render_record import is_new, planned, refusal, taken
from render_scaffold import scaffold_subagent_role_file, scaffold_subagent_soul_file

# Installed by default: one role that plans and verifies, and the implementers.
# harness, spec-author and reviewer remain optional scaffolds (--add) for teams
# that want those duties split out.
DEFAULT_ROLES = ("architect-qa", "implementer")
PRIMARY_ROLE = "architect-qa"
NAME_RE = re.compile(r"^[a-z][a-z0-9-]{0,39}$")
DEFAULT_PERMISSION = {"edit": {"specs/**": "deny", "*": "ask"}}

# The shipped progress/current.md points at /init; once init is done it must not.
CURRENT_AFTER_INIT = (
    ("None. Run /init before starting a feature.", "None. Run /spec on a pending feature."),
    ("- [ ] Shape the manifest with /init", "- [x] Manifest shaped with init --apply"),
    ("Run /init.", "Run /spec."),
)

# What tells us a CLI is in use: its generated entry file, or the host's environment.
CLI_SIGNS = {
    "opencode": ("opencode.json", "OPENCODE"),
    "gemini-cli": ("GEMINI.md", "GEMINI_CLI"),
    "claude-code": (".claude/settings.json", "CLAUDECODE"),
    "cursor": (".cursor/rules/harness-sdd.mdc", "CURSOR_TRACE_ID"),
    "codex": (".codex", ""),  # CODEX_HOME is a setting of the person, also when another CLI runs
    "antigravity": (".agents/hooks.json", "ANTIGRAVITY_AGENT"),
}
STACK_GLOBS = {"python": "**/*.py", "typescript": "**/*.ts,**/*.tsx", "go": "**/*.go", "rust": "**/*.rs",
               "terraform": "**/*.tf"}


class InitError(Exception):
    """The plan cannot be applied; the message says what to change."""


def _subagent_dir(name: str) -> str:
    return f".agents/subagents/{name}"


def _from_scaffold(scaffold: dict[str, Any]) -> dict[str, Any]:
    entry = {k: v for k, v in scaffold.items() if k not in SCAFFOLD_ONLY_FIELDS}
    entry.pop("applies_when", None)
    entry["default"] = True
    edit = dict((entry.get("permission") or {}).get("edit") or DEFAULT_PERMISSION["edit"])
    # Every role states its rule for the approved spec, ahead of any wildcard.
    entry["permission"] = {"edit": edit if "specs/**" in edit else {"specs/**": "deny", **edit}}
    entry["soul"] = f"{_subagent_dir(entry['name'])}/SOUL.md"
    return entry


def parse_implementer(spec: str) -> tuple[str, list[str]]:
    """`python=**/*.py,tests/**` -> ("python-implementer", ["**/*.py", "tests/**"])."""
    label, sep, globs_text = spec.partition("=")
    globs = [g.strip() for g in globs_text.split(",") if g.strip()]
    label = label.strip()
    if not sep or not globs or not NAME_RE.match(label):
        raise InitError(
            f"--implementer '{spec}' is not <language>=<glob>[,<glob>...] "
            "(for example python=**/*.py)"
        )
    name = label if label.endswith("implementer") else f"{label}-implementer"
    return name, globs


def _language_implementer(root: Path, base: dict[str, Any], name: str, globs: list[str]) -> dict[str, Any]:
    label = name[: -len("-implementer")] if name.endswith("-implementer") else name
    edit: dict[str, str] = {"specs/**": "deny", "feature_list.json": "ask"}
    for glob in globs:
        edit[glob] = "allow"
    edit["*"] = "ask"
    description = (
        f"Implements approved tasks in {label} code ({', '.join(globs)}), with a test "
        "for every requirement. Never edits the spec."
    )
    entry = {**base, "name": name, "description": description,
             "role_file": f"{_subagent_dir(name)}/SUBAGENT.md",
             "soul": f"{_subagent_dir(name)}/SOUL.md",
             "applies_when": {"file_glob": globs}, "permission": {"edit": edit}}
    for filename, key in (("SUBAGENT.md", "name"), ("SOUL.md", "agent")):
        source = root / _subagent_dir("implementer") / filename
        target = root / _subagent_dir(name) / filename
        if target.exists() or not source.is_file():
            continue
        text = re.sub(rf"^{key}:\s+implementer\s*$", f"{key}: {name}", source.read_text(encoding="utf-8"),
                      count=1, flags=re.MULTILINE)
        if filename == "SUBAGENT.md":
            text = re.sub(r'^description:\s*".*"\s*$', lambda _m: f'description: "{description}"',
                          text, count=1, flags=re.MULTILINE)
        target.parent.mkdir(parents=True, exist_ok=True)
        _publish(target, text)
    return entry


def require_brief(root: Path) -> None:
    """In a new project the brief comes first: raise InitError with what it lacks. Any other project has none."""
    # In a process of its own: with .agents/lib on sys.path, files such as trace.py would hide the standard library.
    script = Path(__file__).resolve().parents[2] / "lib" / "pending.py"
    asked = subprocess.run([sys.executable, str(script), "--root", str(root), "--new", "PROJECT.md"],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if asked.returncode:
        raise InitError("the brief, PROJECT.md, comes first, and nothing was changed. Correct this and run it again:\n"
                        + asked.stdout.rstrip("\n"))


def plan_lines(root: Path, manifest: dict[str, Any]) -> list[str]:
    """A short, ready-to-confirm proposal for `init --apply`; reads only, writes nothing."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "lib"))
    try:
        import quality
    finally:
        sys.path.pop(0)
    files = {root / f for f in quality.project_files(root) if quality.EXCLUDED.isdisjoint(Path(f).parts)}
    clis = [name for name, (path, env) in CLI_SIGNS.items() if (root / path).exists() or os.environ.get(env)]
    stack = [m.get("label", "?") for m in detect_stack(root, manifest, files)]
    optional = [s["name"] for s in manifest.get("_template_subagents_examples", []) or []
                if s.get("name") not in DEFAULT_ROLES and s.get("applies_when")
                and matches_condition(root, s["applies_when"], files)]
    command = "./.agents/bootstrap.sh init --apply --clis " + (",".join(clis) or "<cli>")
    command += "".join(f" --implementer '{label}={STACK_GLOBS[label]}'" for label in stack
                       if label in STACK_GLOBS)
    command += "".join(f" --add {name}" for name in optional)
    return [
        f"init plan | stack: {', '.join(stack) or 'not detected (ask)'} | CLIs seen: "
        f"{', '.join(clis) or 'none (ask)'} | optional roles matching: {', '.join(optional) or 'none'}",
        f"proposed: {command}",
        "Confirm with the human before running; adjust --clis, --implementer, --add to what they say.",
    ]


def apply_init(root: Path, manifest: dict[str, Any], clis: list[str], known_clis: list[str],
               implementers: list[str], extras: list[str], dry_run: bool = False) -> list[str]:
    """Shape a FRESH manifest. Returns the lines to print; raises InitError on a bad plan."""
    require_brief(root)
    scaffolds = {s.get("name"): s for s in manifest.get("_template_subagents_examples", []) or []}
    if manifest.get("subagents"):
        raise InitError("subagents[] is not empty: init --apply only runs on a FRESH manifest. "
                        "Edit .agents/agentic.json and re-render instead.")
    if not clis:
        raise InitError(f"--clis is required (one or more of: {', '.join(known_clis)})")
    unknown = [c for c in clis if c not in known_clis]
    if unknown:
        raise InitError(f"unknown CLI(s): {', '.join(unknown)}. Known: {', '.join(known_clis)}. "
                        "For another CLI see .agents/BOOTSTRAP.md.")
    missing = [n for n in DEFAULT_ROLES if n not in scaffolds]
    if missing:
        raise InitError(f"canonical scaffold(s) missing from the manifest: {', '.join(missing)}")
    parsed = [parse_implementer(spec) for spec in implementers]
    bad_extras = [n for n in extras if n not in scaffolds or n in DEFAULT_ROLES]
    if bad_extras:
        available = [n for n in scaffolds if n not in DEFAULT_ROLES]
        raise InitError(f"--add: not an optional scaffold: {', '.join(bad_extras)}. "
                        f"Available: {', '.join(available) or 'none'}")
    names: list[str] = []
    for name in DEFAULT_ROLES:
        names += [n for n, _ in parsed] if name == "implementer" and parsed else [name]
    names += extras
    duplicates = sorted({n for n in names if names.count(n) > 1})
    if duplicates:
        raise InitError(f"duplicate sub-agent name(s): {', '.join(duplicates)}")

    if is_new(root):  # what its renders will write, asked before anything is: the names decide it, not the roles' text
        roles = [{**_from_scaffold(scaffolds.get(n, scaffolds["implementer"])), "name": n} for n in names]
        shaped, stack = {**manifest, "subagents": roles}, detect_stack(root, manifest)
        found = {place for cli in clis for place in taken(root, cli, planned(RENDERERS[cli], root, shaped, stack))}
        if found:
            raise InitError(refusal(sorted(found)))

    plan = f"sub-agents: {', '.join(names)} | CLIs: {', '.join(clis)}"
    if dry_run:
        return [f"init --apply (dry run, nothing written): {plan}"]

    entries: list[dict[str, Any]] = []
    for name in DEFAULT_ROLES:
        base = _from_scaffold(scaffolds[name])
        if name == "implementer" and parsed:
            entries += [_language_implementer(root, base, n, globs) for n, globs in parsed]
        else:
            entries.append(base)
    for name in extras:
        entry = _from_scaffold(scaffolds[name])
        entry["mode"] = "subagent"  # one primary: architect-qa
        entries.append(entry)

    customize: list[str] = []
    for entry in entries:
        made_role = scaffold_subagent_role_file(root, entry)
        made_soul = scaffold_subagent_soul_file(root, entry)
        customize += [path for made, path in ((made_role, entry["role_file"]), (made_soul, entry["soul"])) if made]

    current = root / "progress" / "current.md"
    if current.is_file():
        text = current.read_text(encoding="utf-8")
        updated = text
        for old, new in CURRENT_AFTER_INIT:
            updated = updated.replace(old, new)
        updated = updated.replace("{YYYY-MM-DD}", datetime.date.today().isoformat(), 1)
        if updated != text:
            _publish(current, updated)

    manifest["subagents"] = entries
    manifest["default_agent"] = PRIMARY_ROLE
    manifest["target_clis"] = clis
    save_manifest(root, manifest)
    lines = [f"init --apply: {plan}"]
    if customize:
        lines.append("placeholders to replace (generated from agent-template): " + ", ".join(customize))
    return lines

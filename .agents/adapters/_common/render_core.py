"""Manifest loading, stack detection, template rendering, and file writing shared by every adapter.

Part of the renderer; the entry point and CLI are in render.py.
"""
from glob import glob
from importlib import util
from pathlib import Path
from typing import Any
import json
import os
import re
import stat

# By its path: with .agents/lib last on sys.path an installed package named `optional` would win, and with it first
# files such as trace.py would hide the standard library.
_spec = util.spec_from_file_location("optional", Path(__file__).resolve().parents[2] / "lib" / "optional.py")
optional = util.module_from_spec(_spec)
_spec.loader.exec_module(optional)


SIMPLE_VAR_RE = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_.]*)\s*\}\}")
LOOP_RE = re.compile(
    r"\{\{\s*LOOP:([A-Za-z_][A-Za-z0-9_]*)\s*\}\}(.*?)\{\{\s*ENDLOOP\s*\}\}",
    re.DOTALL,
)

CANONICAL_SUBAGENTS: set[str] = {
    "architect-qa",
    "harness",
    "spec-author",
    "implementer",
    "reviewer",
}


def _active_default_agent(manifest: dict[str, Any]) -> str:
    """Return default_agent only when it names an active subagent."""
    requested = manifest.get("default_agent")
    if not requested:
        return ""
    active = {sa.get("name") for sa in manifest.get("subagents", [])}
    if requested not in active:
        return ""
    return str(requested)


def load_manifest(root: Path) -> dict[str, Any]:
    manifest_path = root / ".agents" / "agentic.json"
    with manifest_path.open() as f:
        return json.load(f)


def save_manifest(root: Path, manifest: dict[str, Any]) -> None:
    _publish(root / ".agents" / "agentic.json", json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")


def matches_condition(root: Path, cond: dict[str, Any] | None, files=None) -> bool:
    """Match every condition, restricting init proposals to the project's own files."""
    for key, patterns in (cond or {}).items():
        if not patterns:
            continue
        if key == "file_exists":
            if not any((root / p).exists() if files is None else root / p in files for p in patterns):
                return False
        elif key == "file_glob":
            found = (f for p in patterns for f in glob(str(root / p), recursive=True))
            if not any(os.path.lexists(f) if files is None else Path(f) in files for f in found):
                return False
        else:
            return False
    return True


def detect_stack(root: Path, manifest: dict[str, Any], files=None) -> list[dict[str, Any]]:
    """Run the project_detect rules against the project root."""
    return [r for r in manifest.get("project_detect", []) if matches_condition(root, r.get("when"), files)]


def merge_permissions(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Deep-merge two permission dicts. Override values win on conflict."""
    out = dict(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = merge_permissions(out[k], v)
        else:
            out[k] = v
    return out


def _merge_unique_ordered(*lists: list[str]) -> list[str]:
    """The lists as one, in order and without repeats: an item stays where it first appears.

    It joins `manifest.skills.paths[]` with the `add_skills[]` of the `project_detect[]` rules that match.
    """
    seen: set[str] = set()
    out: list[str] = []
    for lst in lists:
        for item in lst:
            if item not in seen:
                seen.add(item)
                out.append(item)
    return out


_PLACEHOLDER_RE = re.compile(r"^(\s*)\[([A-Za-z][A-Za-z0-9 _-]{0,30})\]\s*$")


def _sanitize_template_body(body: str) -> str:
    """Put a TODO comment in place of each line that is only a placeholder, such as `[Area 1]`, outside code blocks.

    `.agents/subagents/agent-template/SUBAGENT.md` has such lines for a person to read; a role made from it must not
    keep them.
    """
    sanitized: list[str] = []
    in_code_block = False
    for line in body.splitlines():
        if line.strip().startswith("```"):
            in_code_block = not in_code_block
            sanitized.append(line)
            continue
        if in_code_block:
            sanitized.append(line)
            continue
        m = _PLACEHOLDER_RE.match(line)
        if m:
            indent = m.group(1)
            sanitized.append(f"{indent}<!-- TODO: write this section -->")
        else:
            sanitized.append(line)
    return "\n".join(sanitized) + "\n"


def load_soul_content(root: Path, sa: dict[str, Any]) -> str:
    """Load SOUL.md content for a subagent. Returns empty string if not found."""
    soul_path_str = sa.get("soul", f".agents/subagents/{sa['name']}/SOUL.md")
    soul_path = root / soul_path_str
    if soul_path.exists():
        return soul_path.read_text()
    return ""


def _strip_frontmatter(text: str) -> str:
    """Drop a leading `---` YAML block; the adapter writes its own."""
    if text.startswith("---\n"):
        end = text.find("\n---\n", 4)
        if end != -1:
            return text[end + 5:]
    return text


def _inline_file(root: Path, relative: str, pointer: str) -> str:
    """Content of a canonical file for embedding in an adapter, or `pointer`.

    Embedding saves the agent one read (a full model turn) every time a
    command or role is invoked. The pointer is the fallback when the file is
    missing, so a render never fails on it.
    """
    path = root / relative if relative else None
    if path is None or not path.is_file():
        return pointer
    body = _strip_frontmatter(path.read_text(encoding="utf-8")).strip()
    return body or pointer


def build_context(
    root: Path, manifest: dict[str, Any], stack_matches: list[dict[str, Any]]
) -> dict[str, Any]:
    """Build the substitution context from the manifest + stack detection."""
    implementer = next(
        (sa for sa in manifest["subagents"] if sa["name"] == "implementer"),
        None,
    )
    implementer_perm = implementer.get("permission", {}) if implementer else {}
    extra_skills: list[str] = []
    for m in stack_matches:
        for s in m.get("apply", {}).get("add_skills", []):
            extra_skills.append(s)
        overrides = m.get("apply", {}).get("implementer_permission_overrides", {})
        if overrides:
            implementer_perm = merge_permissions(implementer_perm, overrides)

    base_paths = manifest.get("skills", {}).get("paths", [])

    steering_global: list[str] = []
    steering_per_agent: dict[str, list[str]] = {}
    for s in manifest.get("steering", []):
        applies = s.get("applies_to", ["*"])
        file_path = s["file"]
        if "*" in applies:
            steering_global.append(file_path)
        else:
            for agent_name in applies:
                steering_per_agent.setdefault(agent_name, []).append(file_path)

    steering_all: list[str] = list(steering_global)
    for files in steering_per_agent.values():
        for f in files:
            if f not in steering_all:
                steering_all.append(f)

    enriched_subagents: list[dict[str, Any]] = []
    for sa in manifest.get("subagents", []):
        soul_content = load_soul_content(root, sa)
        soul_section = (
            f"\n## Agent Soul\n\n{soul_content}" if soul_content else ""
        )
        role_file = sa.get("role_file", "")
        role_inline = _inline_file(
            root, role_file,
            f"**Full role:** read `{role_file}` in full and follow it strictly.",
        )
        enriched_subagents.append({
            **sa, "soul_content": soul_content, "soul_section": soul_section,
            "role_inline": role_inline,
        })

    enriched_commands: list[dict[str, Any]] = []
    for cmd in manifest.get("commands", []):
        body_file = cmd.get("body_file", "")
        module = optional.owner(body_file or "")
        if module and not optional.installed(module):
            # Without its body it would only tell the agent to read a missing file. The path can hold a project's own.
            print(f"Skipped /{cmd.get('name')}: {body_file} belongs to the module '{module}', which is not installed; "
                  "a command of your own needs another file")
            continue
        pointer = f"Read `{body_file}` and execute the workflow described there."
        inline = _inline_file(root, body_file, pointer)
        description = json.dumps(cmd.get("description", ""), ensure_ascii=False).replace("\x7f", "\\u007f")
        inline_toml = pointer if "'''" in inline else inline
        enriched_commands.append({**cmd, "inline": inline, "inline_toml": inline_toml, "description_toml": description})

    return {
        "manifest": manifest,
        "root": str(root),
        "default_agent": _active_default_agent(manifest),
        "instructions": manifest.get("instructions", []),
        "skills_paths": _merge_unique_ordered(base_paths, extra_skills),
        "subagents": enriched_subagents,
        "commands": enriched_commands,
        "implementer_permission": implementer_perm,
        "stack_labels": [m.get("label", "?") for m in stack_matches],
        "extra_skills": extra_skills,
        "steering_global": steering_global,
        "steering_per_agent": steering_per_agent,
        "steering_all": steering_all,
        "steering": manifest.get("steering", []),
    }


def render_template_str(template: str, ctx: dict[str, Any]) -> str:
    """Render `{{ VAR }}` and `{{ LOOP:key }}...{{ ENDLOOP }}` blocks."""

    def expand_loops(s: str, scope: dict[str, Any]) -> str:
        def replace(m: re.Match[str]) -> str:
            key = m.group(1)
            body = m.group(2)
            items = scope.get(key)
            if not isinstance(items, list):
                return ""
            rendered = []
            for item in items:
                inner_scope = {**scope, "item": item}
                rendered.append(expand_vars(body, inner_scope))
            return "".join(rendered)

        return LOOP_RE.sub(replace, s)

    def expand_vars(s: str, scope: dict[str, Any]) -> str:
        s = expand_loops(s, scope)

        def lookup(path: str, scope: dict[str, Any]) -> Any:
            cur: Any = scope
            for part in path.split("."):
                if isinstance(cur, dict):
                    cur = cur.get(part)
                else:
                    return None
            return cur

        def replace(m: re.Match[str]) -> str:
            path = m.group(1)
            val = lookup(path, scope)
            if val is None:
                return ""
            if isinstance(val, (dict, list)):
                return json.dumps(val, indent=2, ensure_ascii=False)
            return str(val)

        return SIMPLE_VAR_RE.sub(replace, s)

    return expand_vars(template, ctx)


def _publish(path: Path, content: str) -> None:
    """Readers already holding the file keep the old version until they reopen it."""
    # New installs reject links before rendering. Older ones write through them.
    target = path.resolve() if path.is_symlink() else path
    try:
        current = target.stat()
    except FileNotFoundError:
        current = None
    if current is not None:
        if current.st_nlink > 1 or not stat.S_ISREG(current.st_mode):
            # Replacing one name would detach it from the other hard links.
            target.write_text(content)
            return
        if not os.access(target, os.W_OK):
            raise PermissionError(f"Cannot write {target}")

    temporary = target.with_name(f".render-{os.urandom(8).hex()}.tmp")
    # As with open("w"), the umask governs a file's first creation.
    fd = os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600 if current else 0o666)
    try:
        with os.fdopen(fd, "w") as stream:
            stream.write(content)
            if current is not None:
                stream.flush()
                os.fchmod(fd, stat.S_IMODE(current.st_mode))
        os.replace(temporary, target)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


# A dict while render_record.planned asks a renderer what it would write; write_file then only notes it there.
NOTED: dict[Path, str] | None = None


def write_file(path: Path, content: str, check: bool, original: str | None) -> bool:
    """Write file. In check mode, diff against original and return True if equal/missing-ok.

    Every generated file is written here: that is how it enters the record (render_record.py)."""
    if NOTED is not None:
        NOTED[path] = content
        return True
    if check:
        if not path.exists():
            print(f"  MISSING: {path}")
            return False
        existing = path.read_text()
        if existing != content:
            print(f"  DRIFT: {path}")
            return False
        return True
    path.parent.mkdir(parents=True, exist_ok=True)
    _publish(path, content)
    print(f"  WROTE: {path}")
    return True

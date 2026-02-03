"""Skill loader for bazelcode - integrates with markdown skill files."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class Skill:
    """Represents a loaded skill with its metadata and content."""

    name: str
    description: str
    sections: dict[str, str]
    raw_content: str


class SkillLoader:
    """Loads and manages skills from markdown files (opencode format)."""

    def __init__(
        self, skills_dir: Path | None = None, bundled_skills_dir: Path | None = None
    ):
        if skills_dir is None:
            env = os.environ.get("BAZELCODE_SKILLS_DIR")
            if env:
                skills_dir = Path(env).expanduser()
            else:
                legacy = Path.home() / ".claude" / "skills"
                skills_dir = legacy if legacy.exists() else (Path.home() / ".bazelcode" / "skills")
        self.skills_dir = skills_dir
        self.bundled_skills_dir = (
            bundled_skills_dir
            if bundled_skills_dir is not None
            else Path(__file__).resolve().parent / "bundled_skills"
        )
        self._skills: dict[str, Skill] = {}

    def load_skill(self, name: str) -> Skill | None:
        """Load a skill from a markdown file."""
        validate_skill_name(name)
        if name in self._skills:
            return self._skills[name]

        skill_path = self.skills_dir / f"{name}.md"
        if not skill_path.exists():
            bundled_path = self.bundled_skills_dir / f"{name}.md"
            if bundled_path.exists():
                skill_path = bundled_path
            else:
                return None

        try:
            content = skill_path.read_text(encoding="utf-8")
        except OSError as e:
            raise RuntimeError(f"Failed to read skill file: {skill_path}: {e}") from e
        skill = self._parse_skill(name, content)
        self._skills[name] = skill
        return skill

    def _parse_skill(self, name: str, content: str) -> Skill:
        """Parse a skill markdown file into sections."""
        sections: dict[str, str] = {}
        current_section = None
        current_content: list[str] = []

        # Extract description from first paragraph after heading
        description = ""
        lines = content.splitlines()
        in_first_para = False

        for line in lines:
            if line.startswith("# ") and not description:
                in_first_para = True
                continue
            if in_first_para:
                if line.strip() and not line.startswith("#"):
                    description = line.strip()
                    in_first_para = False
                continue

            if line.startswith("## "):
                if current_section:
                    sections[current_section] = "\n".join(current_content).strip()
                current_section = line[3:].strip()
                current_content = []
            elif line.startswith("### "):
                # Subsection - include in current section
                current_content.append(line)
            elif current_section:
                current_content.append(line)

        if current_section:
            sections[current_section] = "\n".join(current_content).strip()

        # Extract description from Overview section if available
        if "Overview" in sections:
            overview = sections["Overview"]
            first_line = overview.splitlines()[0] if overview else ""
            if first_line:
                description = first_line

        return Skill(
            name=name,
            description=description or f"Skill for {name}",
            sections=sections,
            raw_content=content,
        )

    def get_skill_context(self, names: list[str]) -> str:
        """Get combined context from multiple skills."""
        contexts = []
        for name in names:
            skill = self.load_skill(name)
            if skill:
                contexts.append(f"## {skill.name.upper()} SKILL\n\n{skill.raw_content}")
        return "\n\n---\n\n".join(contexts)

    def list_available_skills(self) -> list[str]:
        """List all available skill files."""
        found: set[str] = set()
        if self.skills_dir.exists():
            found.update(p.stem for p in self.skills_dir.glob("*.md") if p.is_file())
        if self.bundled_skills_dir.exists():
            found.update(
                p.stem for p in self.bundled_skills_dir.glob("*.md") if p.is_file()
            )
        return sorted(found)


# Predefined skill configurations for common Bazel scenarios
BAZEL_SKILL_PROFILES: dict[str, dict[str, Any]] = {
    "default": {
        "skills": ["bazel"],
        "prompt_additions": """
You are operating in a Bazel codebase. Follow these principles:
- Use bazel_query to understand the dependency graph
- Use bazel_build for compilation checks
- Use bazel_test for verification
- Never run wide tests (//...) without explicit user confirmation
""",
    },
    "dotnet": {
        "skills": ["bazel", "dotnet"],
        "prompt_additions": """
You are operating in a Bazel-managed .NET codebase. Follow these principles:
- Use rules_dotnet for C# and F# targets
- Prefer paket2bazel for NuGet dependency management
- Use csharp_library, csharp_binary, csharp_test rules
- For large repos, always query rdeps before building/testing
- Target frameworks should use centralized config when available
""",
    },
    "gigantic_repo": {
        "skills": ["bazel"],
        "prompt_additions": """
You are operating in a GIGANTIC Bazel codebase. Performance is critical:
- ALWAYS use targeted queries before wide operations
- Use rdeps() to find affected targets, not manual traversal
- Never run bazel test //... - use selective testing based on changes
- Leverage remote caching and execution when available
- Split work into incremental steps with verification
- Keep build graphs small and focused
""",
    },
}


def detect_repo_profile(workspace_dir: Path) -> str:
    """Detect the best skill profile for a repository."""
    # Check for .NET indicators
    if (workspace_dir / "MODULE.bazel").exists():
        content = (workspace_dir / "MODULE.bazel").read_text(encoding="utf-8", errors="replace")
        if "rules_dotnet" in content:
            return "dotnet"

    # Check for BUILD files density to detect gigantic repos
    build_file_count = 0
    try:
        for path in workspace_dir.rglob("BUILD*"):
            if path.is_file():
                build_file_count += 1
                if build_file_count > 1000:
                    return "gigantic_repo"
    except OSError:
        # Fall back to default if we can't traverse the tree.
        return "default"

    return "default"


_SKILL_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")


def validate_skill_name(name: str) -> str:
    """Validate a skill name.

    Security: skill names are used to construct file paths like `<skills_dir>/<name>.md`.
    Disallow path separators and traversal.
    """
    if not isinstance(name, str) or not name:
        raise ValueError("Skill name must be a non-empty string.")
    if "/" in name or "\\" in name:
        raise ValueError("Skill name must not contain path separators.")
    if name in (".", "..") or ".." in name:
        raise ValueError("Skill name must not contain '..'.")
    if not _SKILL_NAME_RE.fullmatch(name):
        raise ValueError(
            "Invalid skill name. Use letters/numbers plus optional '_' or '-' (e.g., 'bazel', 'dotnet')."
        )
    return name

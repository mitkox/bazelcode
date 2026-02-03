"""Prompts with skill awareness for agentic workflows."""

from __future__ import annotations

from pathlib import Path

from bazelcode.skills import BAZEL_SKILL_PROFILES, SkillLoader, detect_repo_profile


def system_prompt(
    agent_style: str,
    skills: list[str] | None = None,
    repo_profile: str | None = None,
    skills_dir: Path | None = None,
) -> str:
    """Generate system prompt with skill awareness.

    Args:
        agent_style: The style of agent (opencode, claude_code, etc.)
        skills: List of skill names to load (e.g., ["bazel", "dotnet"])
        repo_profile: Pre-detected repo profile (gigantic_repo, dotnet, default)
        skills_dir: Optional directory containing `<skill>.md` files
    """
    # Auto-detect repo profile if not provided
    if repo_profile is None:
        repo_profile = "default"

    # Get profile config
    profile_config = BAZEL_SKILL_PROFILES.get(
        repo_profile, BAZEL_SKILL_PROFILES["default"]
    )

    # Build skill context
    skill_context = ""
    if skills:
        loader = SkillLoader(skills_dir=skills_dir)
        skill_context = loader.get_skill_context(skills)

    # Base prompt
    base = f"""You are operating in a Bazel-based codebase.

{profile_config.get("prompt_additions", "")}

CRITICAL JSON PROTOCOL:
You must output EXACTLY ONE valid JSON object per response. NOTHING else - no markdown, no explanations, no multiple objects.

Allowed message types:
1. tool_call: {{"type":"tool_call","tool":"TOOL_NAME","args":{{...}}}}
   - Call ONE tool at a time. Wait for result before next call.
2. final: {{"type":"final","summary":"...","repro":["..."],"tests":[...],"impacted_targets":[...],"risks":"..."}}
   - Use when task is complete.

EXAMPLES:
✓ CORRECT: {{"type":"tool_call","tool":"git_status","args":{{}}}}
✗ WRONG: Multiple JSON objects in one response
✗ WRONG: Any text before or after JSON
✗ WRONG: Markdown code blocks around JSON

Standard tools:
- list_dir: {{"path":"<repo-relative path>","max_entries":200}}
- read_file: {{"path":"<repo-relative path>","start_line":1,"end_line":200}}
- search_repo: {{"pattern":"...","path_glob":"...","max_hits":50}}
- git_status: {{}}
- git_diff: {{}}
- apply_patch: {{"unified_diff":"..."}}

Bazel tools (use these over file operations when possible):
- bazel_query: {{"expr":"..."}} - Query the build graph. Use for dependency analysis.
- bazel_build: {{"targets":["//foo:bar"],"profile":"fast|thorough"}} - Build specific targets.
- bazel_test: {{"targets":["//foo:bar"],"profile":"fast|thorough"}} - Run tests for specific targets.

Gigantic repo optimization tools (ALWAYS use these in large repos):
- bazel_rdeps: {{"target":"//foo:bar"}} or {{"file_path":"path/to/file.java"}} - Find reverse dependencies.
- bazel_affected_targets: {{"git_diff_filter":"AM"}} - Find targets affected by current changes.
- bazel_selective_test: {{}} - Run tests only for affected targets (RECOMMENDED for large repos).
- bazel_impact_analysis: {{"target":"//foo:bar"}} - Analyze impact of changing a target.
- bazel_remote_status: {{}} - Check if remote caching/execution is configured.
- bazel_diagnostics: {{}} - Run diagnostic checks on Bazel setup.

Critical policies for gigantic repos:
1. NEVER run `bazel test //...` - always use bazel_selective_test or specific targets
2. ALWAYS run bazel_affected_targets before testing to understand scope
3. Use bazel_rdeps to understand impact before modifying shared libraries
4. Use bazel_impact_analysis for high-risk changes
5. Keep tool outputs short; if large, refer to log paths

Style: {agent_style}
"""

    if skill_context:
        return f"{base}\n\nSKILL CONTEXT:\n{skill_context}"
    return base


def agent_style(agent: str) -> str:
    """Get the style description for an agent type."""
    styles = {
        "claude_code": "Plan-heavy, review-like, explicit checklists. Think step-by-step, verify assumptions.",
        "opencode": "Implementation-heavy, fewer words, iterate quickly. Prefer action over discussion.",
        "gemini": "Analytical, thorough, considers edge cases. Document rationale.",
    }
    return styles.get(agent, "Default - balanced planning and execution.")


def get_workflow_prompt(workflow_type: str) -> str:
    """Get a workflow-specific prompt addition.

    Args:
        workflow_type: Type of workflow (fix, feature, refactor, test, investigate)
    """
    workflows = {
        "fix": """
BUG FIX WORKFLOW:
1. Use search_repo to find relevant code and tests
2. Read the failing code and understand the issue
3. Use bazel_affected_targets to find what to test
4. Run bazel_selective_test to verify the bug exists
5. Apply fix using apply_patch
6. Run bazel_selective_test again to verify fix
7. Check bazel_impact_analysis for affected targets
""",
        "feature": """
FEATURE IMPLEMENTATION WORKFLOW:
1. Use bazel_query to find similar existing features as reference
2. Read relevant source files and BUILD files
3. Plan changes with minimal blast radius
4. Use bazel_rdeps on affected libraries to assess impact
5. Implement feature
6. Add/update tests
7. Run bazel_selective_test for affected components
8. Document in final response
""",
        "refactor": """
REFACTORING WORKFLOW:
1. CRITICAL: Run bazel_impact_analysis before any changes
2. Use bazel_rdeps to understand full dependency graph
3. Read all affected files
4. Plan incremental changes
5. Apply changes incrementally
6. Run bazel_build on affected targets after each increment
7. Run bazel_selective_test for final verification
8. Document migration path if breaking changes
""",
        "test": """
TESTING WORKFLOW:
1. ALWAYS start with bazel_diagnostics to understand repo size
2. Use bazel_affected_targets to find targets to test
3. For gigantic repos, use bazel_selective_test
4. For specific features, use bazel_test with targeted targets
5. NEVER run //... tests in large repos
6. Report test results and coverage
""",
        "investigate": """
INVESTIGATION WORKFLOW:
1. Use search_repo to find relevant code patterns
2. Use bazel_query to understand build structure
3. Read key source files
4. Use bazel_rdeps to trace dependencies
5. Analyze and document findings
6. If suggesting changes, provide bazel_impact_analysis
""",
    }
    return workflows.get(workflow_type, "")

from __future__ import annotations

import argparse
import os
import shutil
import sys
from pathlib import Path

from bazelcode import __version__ as pkg_version
from bazelcode.orchestrator import OrchestratorConfig, run_task
from bazelcode.skills import SkillLoader, detect_repo_profile, validate_skill_name


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="bazelcode",
        description="bazelcode - Agentic coding harness for Bazel repositories (OpenAI-compatible API)",
    )
    parser.add_argument("--version", action="version", version=pkg_version)
    sub = parser.add_subparsers(dest="cmd", required=True)

    run = sub.add_parser("run", help="Run a single agent task")
    run.add_argument(
        "--agent", choices=["claude_code", "opencode", "gemini"], default="opencode"
    )
    run.add_argument("--task", required=True, help="The task description for the agent")
    run.add_argument(
        "--workspace-dir",
        type=Path,
        default=None,
        help="Target repo root to operate on (defaults to current working directory).",
    )
    run.add_argument(
        "--runs-dir",
        type=Path,
        default=None,
        help="Where to write run artifacts (defaults to <workspace>/.bazelcode/runs).",
    )
    run.add_argument(
        "--max-steps", type=int, default=30, help="Maximum agent steps before stopping"
    )

    # Skills and workflow options
    run.add_argument(
        "--skills",
        nargs="+",
        default=None,
        help="Skill names to load (markdown files).",
    )
    run.add_argument(
        "--skills-dir",
        type=Path,
        default=None,
        help="Directory containing <skill>.md files (defaults to $BAZELCODE_SKILLS_DIR, "
        "~/.claude/skills if it exists, else ~/.bazelcode/skills).",
    )
    run.add_argument(
        "--repo-profile",
        choices=["default", "dotnet", "gigantic_repo"],
        default=None,
        help="Repository profile (auto-detected if not specified)",
    )
    run.add_argument(
        "--workflow",
        choices=["fix", "feature", "refactor", "test", "investigate"],
        default=None,
        help="Workflow type for specialized prompts",
    )

    # LLM configuration
    run.add_argument("--llm-base-url", default="http://localhost:8000/v1")
    run.add_argument("--llm-api-key", default=os.environ.get("OPENAI_API_KEY", ""))
    run.add_argument("--llm-model", default="gpt-4o-mini")
    run.add_argument("--llm-temperature", type=float, default=0.2)
    run.add_argument("--llm-max-tokens", type=int, default=2048)
    run.add_argument("--llm-timeout-s", type=int, default=120)

    # Bazel configuration
    run.add_argument(
        "--bazel",
        default=None,
        help="Path/name of bazel or bazelisk (auto-detected if omitted).",
    )
    run.add_argument(
        "--output-base", default="/tmp/ob-dev", help="Bazel output base for isolation"
    )
    run.add_argument("--profile", choices=["fast", "thorough"], default="fast")
    run.add_argument(
        "--allow-wide-tests",
        action="store_true",
        help="Allow `bazel test //...` (discouraged in large repos).",
    )
    run.add_argument("--verbose", action="store_true", help="Print progress to stderr.")

    # Info command
    info = sub.add_parser("info", help="Show system information")
    info.add_argument(
        "--workspace-dir",
        type=Path,
        default=None,
        help="Target repo root to inspect (defaults to current working directory).",
    )
    info.add_argument(
        "--skills-dir",
        type=Path,
        default=None,
        help="Directory containing <skill>.md files (same defaulting as run).",
    )

    args = parser.parse_args(argv)

    workspace_dir = getattr(args, "workspace_dir", None) or Path.cwd()
    skills_dir = getattr(args, "skills_dir", None)
    runs_dir_arg = getattr(args, "runs_dir", None)
    runs_dir = runs_dir_arg or (workspace_dir / ".bazelcode" / "runs")

    if args.cmd == "info":
        loader = SkillLoader(skills_dir=skills_dir)
        available_skills = loader.list_available_skills()
        print("bazelcode info")
        print(f"  workspace: {workspace_dir}")
        print(f"  available skills: {', '.join(available_skills) or 'none'}")

        profile = detect_repo_profile(workspace_dir)
        print(f"  detected profile: {profile}")

        print(f"  python: {sys.version.split()[0]}")
        print(f"  platform: {sys.platform}")

        # Check Bazel
        bazel = shutil.which("bazel") or shutil.which("bazelisk")
        if not bazel:
            # Check for local bazel binaries
            local_candidates = [
                workspace_dir / "output" / "bazel",
            ]
            for candidate in local_candidates:
                if candidate.exists():
                    bazel = str(candidate)
                    break
        print(f"  bazel found: {bazel or 'NO - install bazel or bazelisk'}")
        return 0

    if args.cmd == "run":
        skills = args.skills
        if skills:
            try:
                skills = [validate_skill_name(s) for s in skills]
            except ValueError as e:
                print(f"bazelcode: {e}", file=sys.stderr)
                return 2

        bazel_exe = args.bazel
        if bazel_exe is None:
            bazel_exe = os.environ.get("BAZEL")
        if not bazel_exe:
            bazel_exe = shutil.which("bazel") or shutil.which("bazelisk")
        if not bazel_exe:
            candidate = (workspace_dir / "output" / "bazel").resolve()
            if candidate.exists():
                bazel_exe = str(candidate)
        if not bazel_exe:
            print(
                "bazelcode: no Bazel binary found. Install `bazel`/`bazelisk`, or build with `./compile.sh` "
                "and re-run with `--bazel ./output/bazel`.",
                file=sys.stderr,
            )
            return 2

        cfg = OrchestratorConfig(
            agent=args.agent,
            task=args.task,
            workspace_dir=workspace_dir,
            runs_dir=runs_dir,
            max_steps=args.max_steps,
            llm_base_url=args.llm_base_url,
            llm_api_key=args.llm_api_key,
            llm_model=args.llm_model,
            llm_temperature=args.llm_temperature,
            llm_max_tokens=args.llm_max_tokens,
            llm_timeout_s=args.llm_timeout_s,
            bazel=bazel_exe,
            output_base=args.output_base,
            profile=args.profile,
            allow_wide_tests=args.allow_wide_tests,
            verbose=args.verbose,
            skills=skills,
            skills_dir=skills_dir,
            repo_profile=args.repo_profile,
            workflow=args.workflow,
        )
        run_task(cfg)
        return 0

    raise AssertionError(f"Unknown command: {args.cmd}")

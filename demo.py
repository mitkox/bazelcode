#!/usr/bin/env python3
"""
Demo script for bazelcode agentic workflows in gigantic repositories.

This script demonstrates the key capabilities:
1. Repository analysis and profile detection
2. Selective testing (never //... in large repos)
3. Impact analysis before changes
4. Skill-based assistance

Usage:
    python3 bazelcode/demo.py [scenario]

Scenarios:
    info        - Show repository information
    fix         - Demo bug fix workflow
    feature     - Demo feature addition workflow
    refactor    - Demo refactoring workflow (with safety checks)
    test        - Demo selective testing workflow
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def run_bazelcode(*args: str) -> int:
    """Run bazelcode with the given arguments."""
    here = Path(__file__).resolve().parent
    cmd = [sys.executable, str(here / "run.py"), *args]
    print(f"\n{'=' * 60}")
    print(f"Running: {' '.join(cmd)}")
    print("=" * 60)
    return subprocess.call(cmd)


def scenario_info():
    """Show repository information."""
    print("\n📊 REPOSITORY INFORMATION DEMO")
    print("Shows detected profile, available skills, and Bazel status.")
    return run_bazelcode("info")


def scenario_fix():
    """Demo bug fix workflow."""
    print("\n🔧 BUG FIX WORKFLOW DEMO")
    print("""
This demonstrates the fix workflow:
1. Search for relevant code
2. Use bazel_affected_targets to find what to test
3. Run bazel_selective_test (not //...)
4. Apply fix
5. Verify with tests

Note: This uses a placeholder task. In a real scenario, you would
provide a specific bug description.
""")
    return run_bazelcode(
        "run",
        "--verbose",
        "--workflow",
        "fix",
        "--repo-profile",
        "gigantic_repo",
        "--max-steps",
        "20",
        "--task",
        "Find and fix a common bug pattern in the codebase (e.g., null pointer handling)",
    )


def scenario_feature():
    """Demo feature addition workflow."""
    print("\n✨ FEATURE ADDITION WORKFLOW DEMO")
    print("""
This demonstrates the feature workflow:
1. Query for similar existing features
2. Plan with minimal blast radius
3. Use bazel_rdeps to assess impact
4. Implement incrementally
5. Add tests
6. Run selective tests
""")
    return run_bazelcode(
        "run",
        "--verbose",
        "--workflow",
        "feature",
        "--skills",
        "bazel",
        "--max-steps",
        "25",
        "--task",
        "Add a new utility function for string processing with proper tests",
    )


def scenario_refactor():
    """Demo refactoring workflow with safety checks."""
    print("\n🏗️  REFACTORING WORKFLOW DEMO (SAFETY FIRST)")
    print("""
This demonstrates the refactor workflow with CRITICAL safety:
1. Run bazel_impact_analysis BEFORE any changes
2. Understand full dependency graph with bazel_rdeps
3. Plan incremental changes
4. Apply incrementally
5. Build after each increment
6. Final verification

The agent will refuse to refactor high-impact targets without
careful analysis.
""")
    return run_bazelcode(
        "run",
        "--verbose",
        "--workflow",
        "refactor",
        "--repo-profile",
        "gigantic_repo",
        "--max-steps",
        "40",
        "--task",
        "Refactor a utility class to improve code organization (safe, low-impact refactor)",
    )


def scenario_test():
    """Demo selective testing workflow."""
    print("\n🧪 SELECTIVE TESTING WORKFLOW DEMO")
    print("""
This demonstrates proper testing in gigantic repos:
1. NEVER run bazel test //...
2. Use bazel_diagnostics to understand repo size
3. Use bazel_affected_targets to find relevant tests
4. Run bazel_selective_test for only affected targets
5. Report results

This is critical for repos with 1000+ BUILD files where //...
would take hours.
""")
    return run_bazelcode(
        "run",
        "--verbose",
        "--workflow",
        "test",
        "--repo-profile",
        "gigantic_repo",
        "--max-steps",
        "15",
        "--task",
        "Run tests for recently modified code only",
    )


def show_help():
    """Show help and available scenarios."""
    print(__doc__)
    print("\nAvailable scenarios:")
    print("  info      - Show repository information")
    print("  fix       - Bug fix workflow demo")
    print("  feature   - Feature addition workflow demo")
    print("  refactor  - Refactoring workflow demo (with safety)")
    print("  test      - Selective testing workflow demo")
    print("\nExample:")
    print("  python3 demo.py info")
    print("  python3 demo.py fix")


def main():
    if len(sys.argv) < 2:
        show_help()
        return 1

    scenario = sys.argv[1].lower()

    scenarios = {
        "info": scenario_info,
        "fix": scenario_fix,
        "feature": scenario_feature,
        "refactor": scenario_refactor,
        "test": scenario_test,
        "help": show_help,
        "--help": show_help,
        "-h": show_help,
    }

    if scenario in scenarios:
        return scenarios[scenario]()
    else:
        print(f"Unknown scenario: {scenario}")
        show_help()
        return 1


if __name__ == "__main__":
    sys.exit(main())

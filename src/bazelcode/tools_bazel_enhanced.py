"""Enhanced Bazel tools with gigantic repo optimizations."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from bazelcode.tools_bazel import (
    BazelTools as BaseBazelTools,
    BAZEL_PROFILES,
    _ts,
    _tail,
)
from bazelcode.util import ProtocolError


@dataclass(frozen=True)
class EnhancedBazelTools(BaseBazelTools):
    """Extended Bazel tools with optimizations for gigantic repositories."""

    def bazel_rdeps(self, target: str, file_path: str | None = None) -> dict:
        """Query reverse dependencies - essential for selective testing in large repos.

        Args:
            target: The target to find reverse dependencies for (e.g., //src/main/java/com/example:lib)
            file_path: Optional file path to query rdeps for (alternative to target)
        """
        if file_path:
            # Find targets that depend on a specific file
            expr = f'rdeps(//..., "{file_path}")'
        elif target:
            expr = f"rdeps(//..., {target})"
        else:
            raise ProtocolError("Either target or file_path must be provided.")

        argv = [
            self.bazel,
            f"--output_base={self.output_base}",
            "query",
            *BAZEL_PROFILES["fast"]["common"],
            "--noshow_progress",
            expr,
        ]
        return self._run(argv, "bazel-rdeps")

    def bazel_affected_targets(self, git_diff_filter: str = "AM") -> dict:
        """Find targets affected by current git changes.

        Uses git status to find modified files, then queries Bazel for affected targets.
        This is the recommended approach for selective testing in large repos.
        """
        # Get modified files from git
        git_proc = subprocess.run(
            ["git", "status", "--porcelain=v1"],
            cwd=str(self.workspace_dir),
            text=True,
            capture_output=True,
            check=False,
        )

        if git_proc.returncode != 0:
            return {
                "error": f"git status failed: {git_proc.stderr}",
                "affected_targets": [],
            }

        modified_files = []
        for line in git_proc.stdout.splitlines():
            if len(line) >= 3:
                status = line[:2]
                file_path = line[3:].strip()
                # Check if file matches filter (Added, Modified)
                if any(c in status for c in git_diff_filter):
                    modified_files.append(file_path)

        if not modified_files:
            return {
                "affected_targets": [],
                "modified_files": [],
                "note": "No modified files found.",
            }

        # Build rdeps query for all modified files
        # For gigantic repos, we do this in batches to avoid query timeout
        batch_size = 10
        all_targets = set()

        for i in range(0, len(modified_files), batch_size):
            batch = modified_files[i : i + batch_size]
            # Create union of rdeps for each file in batch
            union_parts = [f'rdeps(//..., "{f}")' for f in batch]
            expr = (
                " union ".join(union_parts) if len(union_parts) > 1 else union_parts[0]
            )

            argv = [
                self.bazel,
                f"--output_base={self.output_base}",
                "query",
                "--noshow_progress",
                expr,
            ]
            result = self._run(argv, f"bazel-affected-{i}")

            if result.get("invocation", {}).get("exit_code") == 0:
                # Parse output from log tail
                log_tail = result.get("log_tail", "")
                targets = [
                    line.strip()
                    for line in log_tail.splitlines()
                    if line.strip() and not line.startswith("@")
                ]
                all_targets.update(targets)

        return {
            "modified_files": modified_files,
            "affected_targets": sorted(all_targets),
            "target_count": len(all_targets),
            "recommendation": "Use affected_targets for selective testing instead of //...",
        }

    def bazel_selective_test(
        self, git_diff_filter: str = "AM", profile: str = "fast"
    ) -> dict:
        """Run tests only for targets affected by current changes.

        This is the primary testing strategy for gigantic repositories.
        """
        # First get affected targets
        affected = self.bazel_affected_targets(git_diff_filter)
        targets = affected.get("affected_targets", [])

        if not targets:
            return {
                "note": "No affected targets found - nothing to test.",
                "affected_data": affected,
            }

        # Filter to only test targets
        test_targets = [
            t for t in targets if ":" in t and ("_test" in t or "Test" in t)
        ]

        if not test_targets:
            return {
                "note": "No test targets in affected set.",
                "affected_targets": targets,
                "recommendation": "Consider running bazel_build to verify compilation.",
            }

        # Limit batch size for very large affected sets
        if len(test_targets) > 50:
            test_targets = test_targets[:50]
            truncated = True
        else:
            truncated = False

        # Run tests
        result = self.bazel_test(test_targets, profile)
        result["selective_test_meta"] = {
            "total_affected": len(targets),
            "test_targets_selected": len(test_targets),
            "truncated": truncated,
            "original_affected": affected,
        }
        return result

    def bazel_impact_analysis(self, target: str) -> dict:
        """Analyze the impact of changing a specific target.

        Returns comprehensive info about what depends on a target,
        useful for assessing change risk in large repositories.
        """
        # Get reverse deps
        rdeps_result = self.bazel_rdeps(target=target)

        # Get direct rdeps (one level only - faster)
        argv = [
            self.bazel,
            f"--output_base={self.output_base}",
            "query",
            "--noshow_progress",
            f'kind(".*_test", rdeps(//..., {target}))',
        ]
        test_rdeps = self._run(argv, "bazel-impact-tests")

        # Get reverse deps that are binaries
        argv = [
            self.bazel,
            f"--output_base={self.output_base}",
            "query",
            "--noshow_progress",
            f'kind(".*_binary", rdeps(//..., {target}))',
        ]
        binary_rdeps = self._run(argv, "bazel-impact-binaries")

        return {
            "target": target,
            "all_rdeps": rdeps_result,
            "test_rdeps": test_rdeps,
            "binary_rdeps": binary_rdeps,
            "risk_assessment": self._assess_risk(
                rdeps_result, test_rdeps, binary_rdeps
            ),
        }

    def _assess_risk(
        self, rdeps_result: dict, test_rdeps: dict, binary_rdeps: dict
    ) -> str:
        """Assess the risk level based on impact analysis."""
        rdeps_log = rdeps_result.get("log_tail", "")
        rdeps_count = len([l for l in rdeps_log.splitlines() if l.strip()])

        test_log = test_rdeps.get("log_tail", "")
        test_count = len([l for l in test_log.splitlines() if l.strip()])

        if rdeps_count == 0:
            return "LOW - No reverse dependencies. Safe to modify."
        elif rdeps_count < 10:
            return f"LOW - Only {rdeps_count} reverse dependencies."
        elif rdeps_count < 100:
            return f"MEDIUM - {rdeps_count} reverse dependencies. Run selective tests."
        else:
            return f"HIGH - {rdeps_count}+ reverse dependencies. Requires careful testing ({test_count} tests affected)."

    def bazel_remote_status(self) -> dict:
        """Check if remote caching/execution is configured and working."""
        # Try to detect remote configuration from .bazelrc or command output
        argv = [
            self.bazel,
            f"--output_base={self.output_base}",
            "info",
        ]
        result = self._run(argv, "bazel-info")

        info_text = result.get("log_tail", "")
        remote_cache = "remote_cache" in info_text or "--remote_cache" in info_text
        remote_executor = (
            "remote_executor" in info_text or "--remote_executor" in info_text
        )

        return {
            "remote_cache_detected": remote_cache,
            "remote_executor_detected": remote_executor,
            "raw_info": result,
            "recommendation": "Consider enabling remote execution for faster builds in this large repo."
            if not remote_executor
            else "Remote execution is configured.",
        }

    def bazel_diagnostics(self) -> dict:
        """Run diagnostic checks on the Bazel setup."""
        checks = {}

        # Check Bazel version
        argv = [self.bazel, "version"]
        checks["version"] = self._run(argv, "bazel-version")

        # Check workspace status
        argv = [
            self.bazel,
            f"--output_base={self.output_base}",
            "query",
            "//...",
            "--output=max",
        ]
        result = self._run(argv, "bazel-workspace-check")
        checks["workspace_loadable"] = (
            result.get("invocation", {}).get("exit_code") == 0
        )

        # Estimate repo size
        build_files = list(self.workspace_dir.rglob("BUILD*"))
        checks["estimated_size"] = (
            "gigantic"
            if len(build_files) > 1000
            else "large"
            if len(build_files) > 100
            else "medium"
        )
        checks["build_file_count"] = len(build_files)

        return {
            "checks": checks,
            "recommendations": self._diagnostic_recommendations(checks),
        }

    def _diagnostic_recommendations(self, checks: dict) -> list[str]:
        """Generate recommendations based on diagnostic checks."""
        recs = []

        if checks.get("estimated_size") == "gigantic":
            recs.append(
                "Repository is GIGANTIC - use selective testing (bazel_selective_test) instead of //..."
            )
            recs.append("Always query rdeps before building to understand impact")
            recs.append("Consider enabling remote caching and execution")

        if not checks.get("workspace_loadable"):
            recs.append("Workspace has issues - run bazel build //... to see errors")

        return recs


# Tool registry for enhanced capabilities
ENHANCED_BAZEL_TOOLS = {
    "bazel_query": "bazel_query",
    "bazel_build": "bazel_build",
    "bazel_test": "bazel_test",
    "bazel_rdeps": "bazel_rdeps",
    "bazel_affected_targets": "bazel_affected_targets",
    "bazel_selective_test": "bazel_selective_test",
    "bazel_impact_analysis": "bazel_impact_analysis",
    "bazel_remote_status": "bazel_remote_status",
    "bazel_diagnostics": "bazel_diagnostics",
}

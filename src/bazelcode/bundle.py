from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any


def _run_git(workspace_dir: Path, argv: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *argv],
        cwd=str(workspace_dir),
        text=True,
        capture_output=True,
        check=False,
    )


def write_proof_bundle(
    *,
    workspace_dir: Path,
    run_dir: Path,
    task: str,
    final_obj: dict[str, Any],
    bazel_invocations: list[Any],
) -> None:
    run_dir.mkdir(parents=True, exist_ok=True)

    diff = _run_git(workspace_dir, ["diff"]).stdout
    (run_dir / "patch.diff").write_text(diff, encoding="utf-8")

    impacted = final_obj.get("impacted_targets") if isinstance(final_obj, dict) else None
    if not isinstance(impacted, list):
        impacted = []
    (run_dir / "impacted_targets.json").write_text(
        json.dumps(impacted, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    tests_ran = []
    for inv in bazel_invocations:
        argv = getattr(inv, "argv", None)
        if not argv:
            continue
        cmd = next((a for a in argv if a in ("query", "build", "test")), None)
        if cmd == "test":
            tests_ran.append({"argv": argv, "exit_code": inv.exit_code, "log_path": inv.log_path})
    (run_dir / "tests_ran.json").write_text(
        json.dumps(tests_ran, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    summary = final_obj.get("summary") if isinstance(final_obj, dict) else None
    risks = final_obj.get("risks") if isinstance(final_obj, dict) else None
    repro = final_obj.get("repro") if isinstance(final_obj, dict) else None
    tests = final_obj.get("tests") if isinstance(final_obj, dict) else None

    (run_dir / "summary.md").write_text(
        "\n".join(
            [
                f"# Summary",
                "",
                f"Task: {task}",
                "",
                f"{summary or '(no summary)'}",
                "",
                "## Risks",
                "",
                f"{risks or '(none)'}",
                "",
                "## Tests (reported by agent)",
                "",
                "```",
                json.dumps(tests if isinstance(tests, list) else [], ensure_ascii=False, indent=2),
                "```",
                "",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    status = _run_git(workspace_dir, ["status", "--porcelain=v1"]).stdout
    proof_lines: list[str] = [
        "# Proof",
        "",
        "## Reproduce",
        "",
    ]
    if isinstance(repro, list) and repro:
        proof_lines.extend(["```bash", *[str(x) for x in repro], "```", ""])
    else:
        proof_lines.extend(
            [
                "```bash",
                "# (agent did not provide reproduce commands)",
                "```",
                "",
            ]
        )

    proof_lines.extend(
        [
            "## Bazel commands run (captured)",
            "",
        ]
    )
    if bazel_invocations:
        for inv in bazel_invocations:
            proof_lines.extend(
                [
                    f"- exit={inv.exit_code} log={inv.log_path}",
                    "```bash",
                    " ".join(inv.argv),
                    "```",
                ]
            )
        proof_lines.append("")
    else:
        proof_lines.extend(["(none)", ""])

    proof_lines.extend(
        [
            "## Git status",
            "",
            "```",
            status.strip() or "(clean)",
            "```",
            "",
        ]
    )
    (run_dir / "proof.md").write_text("\n".join(proof_lines) + "\n", encoding="utf-8")

    (run_dir / "final.json").write_text(json.dumps(final_obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

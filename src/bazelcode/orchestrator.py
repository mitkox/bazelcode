from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from bazelcode.bundle import write_proof_bundle
from bazelcode.llm_client import LlmConfig, OpenAiCompatClient
from bazelcode.prompts import (
    agent_style,
    system_prompt,
    get_workflow_prompt,
    detect_repo_profile,
)
from bazelcode.tools_bazel import BazelTools
from bazelcode.tools_bazel_enhanced import EnhancedBazelTools
from bazelcode.tools_repo import RepoTools
from bazelcode.util import ProtocolError, json_dumps, parse_json_object


@dataclass(frozen=True)
class OrchestratorConfig:
    agent: str
    task: str
    workspace_dir: Path
    runs_dir: Path
    max_steps: int
    llm_base_url: str
    llm_api_key: str
    llm_model: str
    llm_temperature: float
    llm_max_tokens: int
    llm_timeout_s: int
    bazel: str
    output_base: str
    profile: str
    allow_wide_tests: bool
    verbose: bool
    skills: list[str] | None = None
    skills_dir: Path | None = None
    repo_profile: str | None = None
    workflow: str | None = None


@dataclass
class BazelInvocation:
    argv: list[str]
    exit_code: int
    log_path: str


def _run_id(agent: str) -> str:
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H%M%SZ")
    return f"{ts}-{agent}"


def run_task(cfg: OrchestratorConfig) -> None:
    run_id = _run_id(cfg.agent)
    run_dir = cfg.runs_dir / run_id
    logs_dir = run_dir / "logs"
    run_dir.mkdir(parents=True, exist_ok=False)
    logs_dir.mkdir(parents=True, exist_ok=True)

    trace_path = run_dir / "agent_trace.jsonl"
    bazel_invocations: list[BazelInvocation] = []

    # Auto-detect repo profile if not specified
    repo_profile = cfg.repo_profile
    if repo_profile is None:
        repo_profile = detect_repo_profile(cfg.workspace_dir)
        if cfg.verbose:
            print(
                f"[bazelcode] auto_detected_profile={repo_profile}",
                file=sys.stderr,
                flush=True,
            )

    # Determine skills to use
    skills = cfg.skills or []
    if repo_profile == "dotnet" and "dotnet" not in skills:
        skills.append("dotnet")
    if "bazel" not in skills:
        skills.insert(0, "bazel")

    if cfg.verbose:
        print(f"[bazelcode] run_dir={run_dir}", file=sys.stderr, flush=True)
        print(
            f"[bazelcode] llm_base_url={cfg.llm_base_url} model={cfg.llm_model}",
            file=sys.stderr,
            flush=True,
        )
        print(
            f"[bazelcode] bazel={cfg.bazel} output_base={cfg.output_base}",
            file=sys.stderr,
            flush=True,
        )
        print(
            f"[bazelcode] repo_profile={repo_profile} skills={skills}",
            file=sys.stderr,
            flush=True,
        )

    # Build system prompt with skill awareness
    base_prompt = system_prompt(
        agent_style(cfg.agent),
        skills=skills,
        repo_profile=repo_profile,
        skills_dir=cfg.skills_dir,
    )
    if cfg.workflow:
        workflow_addition = get_workflow_prompt(cfg.workflow)
        full_prompt = f"{base_prompt}\n{workflow_addition}"
    else:
        full_prompt = base_prompt

    llm = OpenAiCompatClient(
        LlmConfig(
            base_url=cfg.llm_base_url,
            api_key=cfg.llm_api_key,
            model=cfg.llm_model,
            temperature=cfg.llm_temperature,
            max_tokens=cfg.llm_max_tokens,
            timeout_s=cfg.llm_timeout_s,
        )
    )
    repo_tools = RepoTools(workspace_dir=cfg.workspace_dir, run_dir=run_dir)

    # Use enhanced Bazel tools for better gigantic repo support
    bazel_tools = EnhancedBazelTools(
        workspace_dir=cfg.workspace_dir,
        logs_dir=logs_dir,
        bazel=cfg.bazel,
        output_base=cfg.output_base,
        allow_wide_tests=cfg.allow_wide_tests,
    )

    # Build tools registry
    tools: dict[str, object] = {
        # Repo tools
        "list_dir": repo_tools.list_dir,
        "read_file": repo_tools.read_file,
        "search_repo": repo_tools.search_repo,
        "git_status": repo_tools.git_status,
        "git_diff": repo_tools.git_diff,
        "apply_patch": repo_tools.apply_patch,
        # Bazel tools (basic)
        "bazel_query": bazel_tools.bazel_query,
        "bazel_build": bazel_tools.bazel_build,
        "bazel_test": bazel_tools.bazel_test,
        # Enhanced Bazel tools (gigantic repo optimizations)
        "bazel_rdeps": bazel_tools.bazel_rdeps,
        "bazel_affected_targets": bazel_tools.bazel_affected_targets,
        "bazel_selective_test": bazel_tools.bazel_selective_test,
        "bazel_impact_analysis": bazel_tools.bazel_impact_analysis,
        "bazel_remote_status": bazel_tools.bazel_remote_status,
        "bazel_diagnostics": bazel_tools.bazel_diagnostics,
    }

    messages: list[dict] = [
        {"role": "system", "content": full_prompt},
        {
            "role": "user",
            "content": json_dumps(
                {"type": "task", "task": cfg.task, "repo_profile": repo_profile}
            ),
        },
    ]

    def append_assistant_message(content: object) -> None:
        if isinstance(content, (bytes, bytearray)):
            content = content.decode("utf-8", errors="replace")
        if not isinstance(content, str):
            return
        messages.append({"role": "assistant", "content": content})

    def trace(event: dict) -> None:
        with trace_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(event, ensure_ascii=False) + "\n")

    # For gigantic repos, run diagnostics on first step
    if repo_profile == "gigantic_repo" and cfg.verbose:
        print(
            f"[bazelcode] running initial diagnostics for gigantic repo...",
            file=sys.stderr,
            flush=True,
        )
        diag = bazel_tools.bazel_diagnostics()
        trace({"type": "diagnostics", "payload": diag})

    for step in range(1, cfg.max_steps + 1):
        if cfg.verbose:
            print(
                f"[bazelcode] step={step} waiting_for_llm...",
                file=sys.stderr,
                flush=True,
            )
        assistant_text = llm.chat(messages)
        trace({"type": "assistant", "step": step, "content": assistant_text})

        try:
            action = parse_json_object(assistant_text)
        except ProtocolError as e:
            if cfg.verbose:
                print(
                    f"[bazelcode] step={step} protocol_error={e}",
                    file=sys.stderr,
                    flush=True,
                )
            append_assistant_message(assistant_text)
            messages.append(
                {
                    "role": "user",
                    "content": json_dumps({"type": "error", "error": str(e)}),
                }
            )
            continue

        action_type = action.get("type")
        if action_type == "final":
            write_proof_bundle(
                workspace_dir=cfg.workspace_dir,
                run_dir=run_dir,
                task=cfg.task,
                final_obj=action,
                bazel_invocations=bazel_invocations,
            )
            trace({"type": "final", "step": step, "final": action})
            if cfg.verbose:
                print(
                    f"[bazelcode] completed: proof_bundle={run_dir}",
                    file=sys.stderr,
                    flush=True,
                )
            return

        if action_type != "tool_call":
            append_assistant_message(assistant_text)
            messages.append(
                {
                    "role": "user",
                    "content": json_dumps(
                        {"type": "error", "error": "Missing/invalid type field."}
                    ),
                }
            )
            continue

        tool_name = action.get("tool")
        args = action.get("args", {})
        if tool_name not in tools:
            append_assistant_message(assistant_text)
            messages.append(
                {
                    "role": "user",
                    "content": json_dumps(
                        {"type": "error", "error": f"Unknown tool: {tool_name}"}
                    ),
                }
            )
            continue
        if not isinstance(args, dict):
            append_assistant_message(assistant_text)
            messages.append(
                {
                    "role": "user",
                    "content": json_dumps(
                        {"type": "error", "error": "`args` must be object."}
                    ),
                }
            )
            continue

        append_assistant_message(assistant_text)
        trace({"type": "tool_call", "step": step, "tool": tool_name, "args": args})
        if cfg.verbose:
            print(
                f"[bazelcode] step={step} tool={tool_name}", file=sys.stderr, flush=True
            )

        try:
            result = tools[tool_name](**args)  # type: ignore[misc]
            # Track Bazel invocations
            if tool_name in (
                "bazel_query",
                "bazel_build",
                "bazel_test",
                "bazel_rdeps",
                "bazel_affected_targets",
                "bazel_selective_test",
                "bazel_impact_analysis",
            ) and isinstance(result, dict):
                inv = result.get("invocation")
                if isinstance(inv, dict) and isinstance(inv.get("argv"), list):
                    bazel_invocations.append(
                        BazelInvocation(
                            argv=[str(x) for x in inv.get("argv", [])],
                            exit_code=int(inv.get("exit_code", 1)),
                            log_path=str(inv.get("log_path", "")),
                        )
                    )
            tool_result = {
                "type": "tool_result",
                "tool": tool_name,
                "ok": True,
                "result": result,
            }
        except Exception as e:
            tool_result = {
                "type": "tool_result",
                "tool": tool_name,
                "ok": False,
                "error": str(e),
            }
            if cfg.verbose:
                print(
                    f"[bazelcode] step={step} tool_error={e}",
                    file=sys.stderr,
                    flush=True,
                )

        trace(
            {
                "type": "tool_result",
                "step": step,
                "tool": tool_name,
                "payload": tool_result,
            }
        )
        messages.append({"role": "user", "content": json_dumps(tool_result)})

    write_proof_bundle(
        workspace_dir=cfg.workspace_dir,
        run_dir=run_dir,
        task=cfg.task,
        final_obj={
            "type": "final",
            "summary": "Stopped: max_steps reached without a final response.",
            "repro": [],
            "tests": [],
            "impacted_targets": [],
            "risks": "Incomplete run.",
        },
        bazel_invocations=bazel_invocations,
    )
    trace({"type": "stopped", "reason": "max_steps"})

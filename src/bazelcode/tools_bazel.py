from __future__ import annotations

import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from bazelcode.util import ProtocolError


BAZEL_PROFILES: dict[str, dict[str, list[str]]] = {
    "fast": {
        "common": ["--announce_rc", "--show_timestamps"],
        "build": ["--keep_going=false"],
        "test": ["--keep_going=false", "--test_output=errors"],
    },
    "thorough": {
        "common": ["--announce_rc", "--show_timestamps"],
        "build": [],
        "test": ["--test_output=errors", "--runs_per_test=2"],
    },
}


def _ts() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _tail(path: Path, max_bytes: int = 8000) -> str:
    try:
        data = path.read_bytes()
    except Exception:
        return ""
    if len(data) <= max_bytes:
        return data.decode("utf-8", errors="replace")
    return data[-max_bytes:].decode("utf-8", errors="replace")


@dataclass(frozen=True)
class BazelTools:
    workspace_dir: Path
    logs_dir: Path
    bazel: str
    output_base: str
    allow_wide_tests: bool = False

    def _flags(self, profile: str, kind: str) -> list[str]:
        if profile not in BAZEL_PROFILES:
            raise ProtocolError(f"Unknown profile: {profile}")
        return [*BAZEL_PROFILES[profile].get("common", []), *BAZEL_PROFILES[profile].get(kind, [])]

    def _run(self, argv: list[str], log_name: str) -> dict:
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        log_path = self.logs_dir / f"{log_name}-{_ts()}.log"
        with log_path.open("wb") as log:
            try:
                proc = subprocess.run(
                    argv,
                    cwd=str(self.workspace_dir),
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    check=False,
                )
            except FileNotFoundError as e:
                raise ProtocolError(
                    f"Bazel executable not found: {argv[0]!r}. "
                    f"Install `bazel` or `bazelisk`, or build from source via `./compile.sh` "
                    f"(then re-run with `--bazel ./output/bazel`)."
                ) from e
        return {
            "invocation": {"argv": argv, "exit_code": proc.returncode, "log_path": str(log_path)},
            "log_tail": _tail(log_path),
        }

    def bazel_query(self, expr: str) -> dict:
        if not isinstance(expr, str) or not expr.strip():
            raise ProtocolError("expr must be a non-empty string.")
        argv = [
            self.bazel,
            f"--output_base={self.output_base}",
            "query",
            *BAZEL_PROFILES["fast"]["common"],
            "--noshow_progress",
            expr,
        ]
        return self._run(argv, "bazel-query")

    def bazel_build(self, targets: list[str], profile: str = "fast") -> dict:
        if not isinstance(targets, list) or not targets:
            raise ProtocolError("targets must be a non-empty list.")
        argv = [
            self.bazel,
            f"--output_base={self.output_base}",
            "build",
            *self._flags(profile, "build"),
            "--noshow_progress",
            *[str(t) for t in targets],
        ]
        return self._run(argv, "bazel-build")

    def bazel_test(self, targets: list[str], profile: str = "fast") -> dict:
        if not isinstance(targets, list) or not targets:
            raise ProtocolError("targets must be a non-empty list.")
        if not self.allow_wide_tests and any(str(t).strip() in ("//...", "...") for t in targets):
            raise ProtocolError("Refusing to run wide tests (`//...`). Re-run with allow_wide_tests=true.")
        argv = [
            self.bazel,
            f"--output_base={self.output_base}",
            "test",
            *self._flags(profile, "test"),
            "--noshow_progress",
            *[str(t) for t in targets],
        ]
        return self._run(argv, "bazel-test")

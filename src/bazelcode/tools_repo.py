from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

from bazelcode.util import ProtocolError, ensure_within


def _which(cmd: str) -> str | None:
    # First check PATH
    for p in os.environ.get("PATH", "").split(os.pathsep):
        candidate = Path(p) / cmd
        if candidate.exists() and os.access(candidate, os.X_OK):
            return str(candidate)
    # Then check bazelcode directory (for bundled tools)
    bazelcode_dir = Path(__file__).resolve().parents[2]
    candidate = bazelcode_dir / cmd
    if candidate.exists() and os.access(candidate, os.X_OK):
        return str(candidate)
    return None


@dataclass(frozen=True)
class RepoTools:
    workspace_dir: Path
    run_dir: Path

    def _resolve(self, path: str) -> Path:
        if path.startswith("/"):
            raise ProtocolError("Paths must be repo-relative.")
        return ensure_within(self.workspace_dir, self.workspace_dir / path)

    def list_dir(self, path: str, max_entries: int = 200) -> dict:
        p = self._resolve(path)
        if not p.exists():
            raise ProtocolError(f"Not found: {path}")
        if not p.is_dir():
            raise ProtocolError(f"Not a directory: {path}")
        entries = sorted(p.iterdir(), key=lambda x: x.name)
        items = []
        for e in entries[: max(0, max_entries)]:
            items.append({"name": e.name, "type": "dir" if e.is_dir() else "file"})
        return {"path": path, "entries": items, "truncated": len(entries) > max_entries}

    def read_file(self, path: str, start_line: int = 1, end_line: int = 200) -> dict:
        if start_line < 1 or end_line < start_line:
            raise ProtocolError("Invalid line range.")
        p = self._resolve(path)
        if not p.exists() or not p.is_file():
            raise ProtocolError(f"Not a file: {path}")
        try:
            text = p.read_text(encoding="utf-8", errors="replace").splitlines()
        except Exception as e:
            raise ProtocolError(f"Failed to read file: {path}: {e}") from e
        start_idx = start_line - 1
        end_idx = min(len(text), end_line)
        snippet = "\n".join(text[start_idx:end_idx])
        return {
            "path": path,
            "start_line": start_line,
            "end_line": end_idx,
            "total_lines": len(text),
            "content": snippet,
        }

    def search_repo(
        self, pattern: str, path_glob: str = "**/*", max_hits: int = 50
    ) -> dict:
        rg = _which("rg")
        if not rg:
            raise ProtocolError(
                "`rg` not found in PATH (required for search_repo in MVP)."
            )
        if max_hits < 1:
            return {"hits": []}
        argv = [
            rg,
            "-n",
            "--no-heading",
            "--color",
            "never",
            "--glob",
            path_glob,
            pattern,
            str(self.workspace_dir),
        ]
        proc = subprocess.run(argv, text=True, capture_output=True, check=False)
        out_lines = [ln for ln in proc.stdout.splitlines() if ln.strip()]
        hits = out_lines[:max_hits]
        return {
            "argv": argv,
            "exit_code": proc.returncode,
            "hits": hits,
            "truncated": len(out_lines) > max_hits,
            "stderr": (proc.stderr or "").strip()[:2000],
        }

    def git_status(self) -> dict:
        proc = subprocess.run(
            ["git", "status", "--porcelain=v1"],
            cwd=str(self.workspace_dir),
            text=True,
            capture_output=True,
            check=False,
        )
        return {
            "exit_code": proc.returncode,
            "stdout": proc.stdout,
            "stderr": (proc.stderr or "").strip(),
        }

    def git_diff(self) -> dict:
        proc = subprocess.run(
            ["git", "diff"],
            cwd=str(self.workspace_dir),
            text=True,
            capture_output=True,
            check=False,
        )
        return {
            "exit_code": proc.returncode,
            "diff": proc.stdout,
            "stderr": (proc.stderr or "").strip(),
        }

    def apply_patch(self, unified_diff: str) -> dict:
        patches_dir = self.run_dir / "patches"
        patches_dir.mkdir(parents=True, exist_ok=True)
        patch_path = patches_dir / "apply.patch"
        patch_path.write_text(unified_diff, encoding="utf-8")

        proc = subprocess.run(
            ["git", "apply", "--whitespace=nowarn", str(patch_path)],
            cwd=str(self.workspace_dir),
            text=True,
            capture_output=True,
            check=False,
        )
        ok = proc.returncode == 0
        return {
            "ok": ok,
            "exit_code": proc.returncode,
            "patch_path": str(patch_path),
            "stdout": (proc.stdout or "").strip()[:2000],
            "stderr": (proc.stderr or "").strip()[:4000],
        }

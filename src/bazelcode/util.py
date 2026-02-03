from __future__ import annotations

import json
from pathlib import Path


class ProtocolError(Exception):
    pass


def ensure_within(root: Path, candidate: Path) -> Path:
    root = root.resolve()
    candidate = candidate.resolve()
    try:
        candidate.relative_to(root)
    except ValueError as e:
        raise ProtocolError(f"Path escapes workspace: {candidate}") from e
    return candidate


def parse_json_object(text: object) -> dict:
    if not isinstance(text, (str, bytes, bytearray)):
        raise ProtocolError(
            f"Assistant output must be JSON text (str/bytes), got {type(text).__name__}."
        )
    if isinstance(text, (bytes, bytearray)):
        text = text.decode("utf-8", errors="replace")
    if text.strip() == "":
        raise ProtocolError("Assistant output is empty.")
    try:
        obj = json.loads(text)
    except (json.JSONDecodeError, TypeError) as e:
        raise ProtocolError(f"Assistant output is not valid JSON: {e}") from e
    if not isinstance(obj, dict):
        raise ProtocolError("Assistant output must be a JSON object.")
    return obj


def json_dumps(obj: object) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True)

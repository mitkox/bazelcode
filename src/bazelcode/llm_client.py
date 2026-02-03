from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass


@dataclass(frozen=True)
class LlmConfig:
    base_url: str
    api_key: str
    model: str
    temperature: float = 0.2
    max_tokens: int = 2048
    timeout_s: int = 120


class OpenAiCompatClient:
    def __init__(self, cfg: LlmConfig):
        self._cfg = cfg

    def chat(self, messages: list[dict]) -> str:
        url = self._cfg.base_url.rstrip("/") + "/chat/completions"
        body = {
            "model": self._cfg.model,
            "messages": messages,
            "temperature": self._cfg.temperature,
            "max_tokens": self._cfg.max_tokens,
        }
        data = json.dumps(body).encode("utf-8")
        req = urllib.request.Request(
            url=url,
            data=data,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self._cfg.api_key}",
            },
            method="POST",
        )
        start = time.time()
        try:
            with urllib.request.urlopen(req, timeout=self._cfg.timeout_s) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", errors="replace") if e.fp else str(e)
            raise RuntimeError(f"LLM HTTP error: {e.code}: {raw}") from e
        except Exception as e:
            raise RuntimeError(f"LLM request failed after {time.time() - start:.1f}s: {e}") from e

        try:
            payload = json.loads(raw)
        except json.JSONDecodeError as e:
            raise RuntimeError(f"LLM returned non-JSON: {raw[:500]}") from e

        try:
            choice0 = payload["choices"][0]
            message = choice0.get("message") or {}

            content = message.get("content")
            if content is not None:
                return content

            # Some OpenAI-compatible servers (and some models) return tool/function calls with
            # `content: null`. Translate that into this harness's JSON protocol.
            tool_calls = message.get("tool_calls") or choice0.get("tool_calls")
            if isinstance(tool_calls, list) and tool_calls:
                tc0 = tool_calls[0]
                fn = tc0.get("function") or {}
                name = fn.get("name")
                args_raw = fn.get("arguments", "{}")
                args: object
                if isinstance(args_raw, str):
                    try:
                        args = json.loads(args_raw) if args_raw.strip() else {}
                    except json.JSONDecodeError:
                        args = {"_raw": args_raw}
                else:
                    args = args_raw
                if not isinstance(args, dict):
                    args = {"_raw": args}
                return json.dumps(
                    {"type": "tool_call", "tool": name, "args": args},
                    ensure_ascii=False,
                    sort_keys=True,
                )

            function_call = message.get("function_call") or choice0.get("function_call")
            if isinstance(function_call, dict) and function_call:
                name = function_call.get("name")
                args_raw = function_call.get("arguments", "{}")
                args: object
                if isinstance(args_raw, str):
                    try:
                        args = json.loads(args_raw) if args_raw.strip() else {}
                    except json.JSONDecodeError:
                        args = {"_raw": args_raw}
                else:
                    args = args_raw
                if not isinstance(args, dict):
                    args = {"_raw": args}
                return json.dumps(
                    {"type": "tool_call", "tool": name, "args": args},
                    ensure_ascii=False,
                    sort_keys=True,
                )

            return ""
        except Exception as e:
            raise RuntimeError(f"Unexpected LLM response shape: {payload}") from e

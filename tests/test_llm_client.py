from __future__ import annotations

import io
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bazelcode.llm_client import LlmConfig, OpenAiCompatClient  # noqa: E402


class _FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class TestOpenAiCompatClient(unittest.TestCase):
    def test_chat_returns_content(self) -> None:
        payload = {"choices": [{"message": {"content": "hello"}}]}
        raw = json.dumps(payload).encode("utf-8")
        with mock.patch("urllib.request.urlopen", return_value=_FakeResponse(raw)):
            c = OpenAiCompatClient(LlmConfig(base_url="http://x/v1", api_key="", model="m"))
            out = c.chat([{"role": "user", "content": "hi"}])
            self.assertEqual(out, "hello")

    def test_chat_translates_tool_calls(self) -> None:
        payload = {
            "choices": [
                {
                    "message": {
                        "content": None,
                        "tool_calls": [
                            {
                                "function": {
                                    "name": "git_status",
                                    "arguments": "{}",
                                }
                            }
                        ],
                    }
                }
            ]
        }
        raw = json.dumps(payload).encode("utf-8")
        with mock.patch("urllib.request.urlopen", return_value=_FakeResponse(raw)):
            c = OpenAiCompatClient(LlmConfig(base_url="http://x/v1", api_key="", model="m"))
            out = c.chat([{"role": "user", "content": "hi"}])
            obj = json.loads(out)
            self.assertEqual(obj["type"], "tool_call")
            self.assertEqual(obj["tool"], "git_status")
            self.assertEqual(obj["args"], {})


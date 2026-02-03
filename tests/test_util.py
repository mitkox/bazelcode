from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bazelcode.util import ProtocolError, ensure_within, parse_json_object  # noqa: E402


class TestEnsureWithin(unittest.TestCase):
    def test_ensure_within_allows_child_paths(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            child = root / "a" / "b.txt"
            child.parent.mkdir(parents=True, exist_ok=True)
            child.write_text("x", encoding="utf-8")
            self.assertEqual(ensure_within(root, child), child.resolve())

    def test_ensure_within_rejects_escape(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            other = root.parent / "outside.txt"
            with self.assertRaises(ProtocolError):
                ensure_within(root, other)


class TestParseJsonObject(unittest.TestCase):
    def test_parse_json_object_requires_object(self) -> None:
        with self.assertRaises(ProtocolError):
            parse_json_object("[]")

    def test_parse_json_object_parses_object(self) -> None:
        self.assertEqual(parse_json_object('{"a": 1}')["a"], 1)


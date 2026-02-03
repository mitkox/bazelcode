from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bazelcode.skills import SkillLoader, validate_skill_name  # noqa: E402


class TestSkillNameValidation(unittest.TestCase):
    def test_validate_skill_name_accepts_common_names(self) -> None:
        self.assertEqual(validate_skill_name("bazel"), "bazel")
        self.assertEqual(validate_skill_name("dotnet"), "dotnet")
        self.assertEqual(validate_skill_name("foo_bar"), "foo_bar")
        self.assertEqual(validate_skill_name("foo-bar"), "foo-bar")
        self.assertEqual(validate_skill_name("A1"), "A1")

    def test_validate_skill_name_rejects_traversal(self) -> None:
        for name in ("../x", "..", "x/../y", "x\\y", "x/y"):
            with self.subTest(name=name):
                with self.assertRaises(ValueError):
                    validate_skill_name(name)

    def test_validate_skill_name_rejects_invalid(self) -> None:
        for name in ("", " ", "a.b", "-x", "_x", "x!y"):
            with self.subTest(name=name):
                with self.assertRaises(ValueError):
                    validate_skill_name(name)


class TestSkillLoader(unittest.TestCase):
    def test_load_missing_skill_returns_none(self) -> None:
        loader = SkillLoader(skills_dir=ROOT / "tests" / "does-not-exist")
        self.assertIsNone(loader.load_skill("this_should_not_exist"))


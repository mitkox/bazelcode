#!/usr/bin/env python3
from __future__ import annotations

import os
import sys
from pathlib import Path


def _bootstrap_import_path() -> None:
    here = Path(__file__).resolve()
    src_dir = here.parent / "src"
    sys.path.insert(0, str(src_dir))


def main(argv: list[str] | None = None) -> int:
    _bootstrap_import_path()
    from bazelcode.cli import main as cli_main

    return cli_main(argv or sys.argv[1:])


if __name__ == "__main__":
    raise SystemExit(main())

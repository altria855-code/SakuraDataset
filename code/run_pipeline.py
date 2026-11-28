# -*- coding: utf-8 -*-
"""Launcher for embedded Python runtimes that do not add cwd to sys.path."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from pipeline.cli import main

if __name__ == "__main__":
    sys.exit(main())

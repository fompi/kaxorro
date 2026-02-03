#!/usr/bin/env python3
"""Direct runner for clientdata CLI (no installation required)."""

import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

from clientdata.cli import app

if __name__ == "__main__":
    app()

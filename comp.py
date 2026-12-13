"""Compatibility launcher for source checkouts; prefer `toolbox` after installation."""

import sys
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
    from toolbox.app import main

    main()

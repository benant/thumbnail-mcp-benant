#!/usr/bin/env python3
"""Local shim: run the packaged server without installing.

    python3 server.py --title "제목 *강조*" --template color --size youtube -o out.png
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from thumbnail_mcp.server import main

if __name__ == "__main__":
    main()

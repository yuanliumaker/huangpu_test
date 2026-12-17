"""Start the evaluation server (FastAPI + optional React frontend).

Usage:
    python scripts/serve.py            # API + built frontend (if built)
    python scripts/serve.py --port 8000
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import uvicorn  # noqa: E402


def main() -> int:
    p = argparse.ArgumentParser(description="Run the evaluation server")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--runs-dir", default=None, help="runs directory to serve (default: $TB_RUNS_DIR or runs/)")
    p.add_argument("--reload", action="store_true")
    args = p.parse_args()
    if args.runs_dir:
        os.environ["TB_RUNS_DIR"] = str(Path(args.runs_dir).resolve())
    uvicorn.run("server.app:app", host=args.host, port=args.port, reload=args.reload)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

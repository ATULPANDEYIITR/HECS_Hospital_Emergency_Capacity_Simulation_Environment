#!/usr/bin/env python3
"""Start the PostgreSQL-backed authenticated HECS service."""
from __future__ import annotations
import argparse
from pathlib import Path
from multiuser import run_multiuser
from server import SimulatorService

def main() -> int:
    parser = argparse.ArgumentParser(description="Run the HECS authenticated multi-user dashboard.")
    parser.add_argument("--binary", required=True, help="Path to the hecs_sim executable.")
    parser.add_argument("--host", default="127.0.0.1", help="Bind address; use 0.0.0.0 only behind a trusted TLS reverse proxy.")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--timeout", type=int, default=120)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")
    service = SimulatorService(Path(args.binary), args.timeout)
    return run_multiuser(service, args.host, args.port)

if __name__ == "__main__":
    raise SystemExit(main())

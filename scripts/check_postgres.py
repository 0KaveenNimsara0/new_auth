"""Migrate the development DB and test against an isolated PostgreSQL database.

Run from repository root using backend/.venv/Scripts/python.exe (Windows)
or backend/.venv/bin/python (Unix). Never point test URL at a real data store.
"""
import os
import subprocess
import sys
from pathlib import Path

from dotenv import dotenv_values

root = Path(__file__).resolve().parents[1]
env = {**os.environ, **{k: v for k, v in dotenv_values(root / ".env").items() if v is not None}}
url = env["DATABASE_URL"]
env["TEST_DATABASE_URL"] = url.rsplit("/", 1)[0] + "/authforge_test"
subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], cwd=root / "backend", env=env, check=True)
subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=root / "backend", env=env, check=True)

#!/usr/bin/env python3
"""Run unit tests and herdr-app checks for every mod in this repo."""
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
MODS = sorted((ROOT / "mods").iterdir())

for mod in MODS:
    if not mod.is_dir():
        continue
    print(f"==> {mod.name}")
    if (mod / "test_probe.py").is_file():
        subprocess.run(["/usr/bin/python3", "-m", "unittest", "test_probe"], cwd=mod, check=True)
    if (mod / "test_model.mjs").is_file():
        subprocess.run(["node", "test_model.mjs"], cwd=mod, check=True)
    subprocess.run(["herdr-app", "check", str(mod)], check=True)

print("All checks passed.")

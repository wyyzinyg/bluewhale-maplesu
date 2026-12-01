#!/usr/bin/env python3
"""Apply the BluefishSU Ultra r8 UI/theme/A0/A1 source changes."""
import subprocess
import sys
from pathlib import Path

def main() -> int:
    if len(sys.argv) != 2:
        print("usage: patch_bluewhale_32768_r8.py <source-tree>", file=sys.stderr)
        return 2
    target = Path(sys.argv[1]).resolve()
    patch = Path(__file__).resolve().with_suffix(".patch")
    if not target.is_dir():
        raise SystemExit(f"source tree not found: {target}")
    proc = subprocess.run(
        ["patch", "-p1", "--forward", "--batch", "-i", str(patch)],
        cwd=target, text=True, capture_output=True,
    )
    if proc.stdout:
        print(proc.stdout)
    if proc.stderr:
        print(proc.stderr, file=sys.stderr)
    if proc.returncode != 0:
        raise SystemExit(f"r8 patch failed with exit {proc.returncode}")
    print("r8 source patch applied")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())

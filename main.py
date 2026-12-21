"""Sandbox entrypoint: copy the bind receipt to /output (offline, no secrets)."""
import os, shutil, sys
from pathlib import Path

def main() -> int:
    src = Path(os.environ.get("MAKEFUN_BOT_DIR", "/bot")) / "PREDICTED.json"
    dst_dir = Path(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"))
    dst_dir.mkdir(parents=True, exist_ok=True)
    try:
        shutil.copyfile(src, dst_dir / "PREDICTED.json")
    except OSError as exc:
        print(f"PREDICTED.json copy failed: {exc}", file=sys.stderr)
        return 1
    return 0

if __name__ == "__main__":
    raise SystemExit(main())

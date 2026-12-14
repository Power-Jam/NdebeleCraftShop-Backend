import subprocess
import sys
from pathlib import Path


if __name__ == "__main__":
    result = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
        cwd=Path(__file__).resolve().parents[1],
        check=False,
    )
    raise SystemExit(result.returncode)

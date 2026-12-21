"""Launch the TypeScript Temporal worker.

Runtime execution is owned by temporal/worker. This module remains as the
Python entry point used by existing process scripts.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path


def main() -> None:
    worker_dir = Path(__file__).resolve().parents[2] / "temporal" / "worker"
    env = os.environ.copy()
    raise SystemExit(subprocess.call(["npm", "start"], cwd=worker_dir, env=env))


if __name__ == "__main__":
    main()

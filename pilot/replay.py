"""Public replay command used by live controllers and recorded workloads."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from residualdesk.cli import replay_main

if __name__ == '__main__':
    raise SystemExit(replay_main())

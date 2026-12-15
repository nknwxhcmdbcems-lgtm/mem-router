"""直接运行入口：python run.py <args>。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from memrouter.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())

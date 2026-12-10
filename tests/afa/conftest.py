from pathlib import Path
import sys

PACKAGE_SRC = Path(__file__).resolve().parents[2] / "afa" / "src"
sys.path.insert(0, str(PACKAGE_SRC))


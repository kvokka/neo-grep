"""Paths, 017's recipe as `r17` (its file name collides with ours) and 017's fit and metrics."""
import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
CACHE = EXP / "_cache" / "020"
sys.path += [str(EXP / "017-consolidation"), str(EXP / "bench")]
_s = importlib.util.spec_from_file_location("r17", EXP / "017-consolidation" / "recipe.py")
r17 = sys.modules["r17"] = importlib.util.module_from_spec(_s)
_s.loader.exec_module(r17)
import bench  # noqa: E402, F401
import t3  # noqa: E402, F401
from lab import DEV, TEST, Judge, Slim, t3dev  # noqa: E402, F401

sys.path.insert(0, str(HERE))  # t3.py puts 021 first, which has a build.py too

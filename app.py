"""Vercel entrypoint: the FastAPI framework preset loads the whole PCly Core app as one function."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from server.main import app  # noqa: E402

__all__ = ["app"]

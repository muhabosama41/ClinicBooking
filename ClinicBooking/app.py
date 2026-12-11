"""Shortcut so `python app.py` works from the project root.
The real application lives in backend/app.py."""
import runpy
from pathlib import Path

if __name__ == "__main__":
    runpy.run_path(str(Path(__file__).resolve().parent / "backend" / "app.py"), run_name="__main__")

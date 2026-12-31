"""PCly Desktop entry point.

Run from the PCly folder:
    .venv/Scripts/python.exe -m desktop.main
"""
from __future__ import annotations

import logging
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtWidgets import QApplication  # noqa: E402

from desktop.app.main_window import MainWindow  # noqa: E402
from desktop.core.updater import cleanup_old_versions  # noqa: E402


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        cleanup_old_versions()
    except Exception:
        logging.getLogger("pcly.desktop").exception("failed to clean up old update files")
    app = QApplication(sys.argv)
    app.setApplicationName("PCly")
    app.setApplicationDisplayName("PCly")
    app.setStyle("Fusion")
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

"""PCly Desktop entry point.

Run from the PCly folder:
    .venv/Scripts/python.exe -m desktop.main
"""
from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from desktop.app.fonts import fonts_dir, load_fonts, loaded_families  # noqa: E402
from desktop.app.main_window import MainWindow  # noqa: E402
from desktop.core.config import APP_VERSION, Config, config_dir  # noqa: E402
from desktop.core.themes import CATALOG_PATH, effective_theme  # noqa: E402
from desktop.core.updater import cleanup_old_versions  # noqa: E402

log = logging.getLogger("pcly.desktop")


def _write_smoke_result(app: QApplication, window: MainWindow, out_dir: Path) -> None:
    result: dict = {"ok": False, "version": APP_VERSION}
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
        shot = out_dir / "smoke.png"
        window.grab().save(str(shot))
        result.update({
            "ok": True,
            "version": APP_VERSION,
            "language": window.lang,
            "fonts": loaded_families(),
            "fonts_dir": str(fonts_dir()),
            "catalog": str(CATALOG_PATH),
            "catalog_exists": CATALOG_PATH.exists(),
            "theme": effective_theme(window.config.get_path("theme", {}) or {})["id"],
            "server_url": window.config.get_path("server_url"),
            "relay_url": window.config.get_path("relay_url"),
            "config_version": window.config.get_path("config_version"),
            "pages": sorted(window.pages.keys()),
            "screenshot": str(shot),
        })
    except Exception as exc:  # pragma: no cover - diagnostic path for packaged smoke runs
        result["error"] = repr(exc)
    try:
        (out_dir / "smoke.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        log.exception("failed to write smoke result")
    app.quit()


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        cleanup_old_versions()
    except Exception:
        log.exception("failed to clean up old update files")
    app = QApplication(sys.argv[:1])
    app.setApplicationName("PCly")
    app.setApplicationDisplayName("PCly")
    app.setStyle("Fusion")
    load_fonts()

    smoke = "--smoke-test" in sys.argv
    if smoke:
        config = Config()
        config.set_path("updates.auto_check", False)
        config.set_path("theme.animations", False)
        window = MainWindow(config)
    else:
        window = MainWindow()
    window.show()
    if smoke:
        index = sys.argv.index("--smoke-test")
        out_dir = Path(sys.argv[index + 1]) if len(sys.argv) > index + 1 else config_dir()
        QTimer.singleShot(3500, lambda: _write_smoke_result(app, window, out_dir))
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

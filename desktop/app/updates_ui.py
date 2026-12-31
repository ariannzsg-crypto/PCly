"""In-app update controller and widgets (Settings card + dismissible banner + footer state)."""
from __future__ import annotations

import os
import threading
from datetime import datetime, timezone
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import QFrame, QHBoxLayout, QProgressBar, QTextBrowser, QVBoxLayout

from ..core import updater
from ..core.config import APP_VERSION
from ..core.i18n import t
from ..core.updater import (
    RELEASES_PAGE_URL,
    ReleaseInfo,
    UpdateCheck,
    UpdateError,
)
from .pages.common import fmt_bytes, fmt_time
from .widgets import (
    confirm_dialog,
    make_badge,
    make_button,
    make_icon_tile,
    make_label,
    set_badge_variant,
    set_tone,
    theme_colors,
)
from .workers import run_async

CHECK_ERROR_CODES = {"offline", "timeout", "rate_limited", "no_release", "malformed_release", "http_error"}


def error_message(code: str | None, lang: str, detail: str = "") -> str:
    key = f"update.err.{code or 'http_error'}"
    text = t(key, lang)
    if text == key:
        base = t("update.err.http_error", lang)
        return f"{base} ({detail})" if detail else base
    return text


def footer_status(controller: "UpdateController", lang: str) -> dict:
    """Title/detail/card state for the sidebar footer status card."""
    version = APP_VERSION
    release = controller.release
    latest = release.version if release is not None else ""
    state = controller.state
    card_state = "default"
    tone = "success"
    if state == "checking":
        title = t("update.footer_idle", lang).format(version=version)
        detail = t("update.footer_checking", lang)
        tone = "primary"
    elif state == "up_to_date":
        title = t("update.footer_up_to_date", lang).format(version=version)
        detail = t("update.footer_up_to_date_detail", lang)
    elif state == "available":
        title = t("update.footer_available", lang).format(version=version, latest=latest)
        detail = t("update.footer_available_detail", lang)
        card_state = "available"
        tone = "primary"
    elif state == "downloading":
        title = t("update.footer_downloading", lang).format(latest=latest)
        detail = t("update.footer_downloading_detail", lang)
        card_state = "available"
        tone = "primary"
    elif state == "ready":
        title = t("update.footer_ready", lang).format(version=version, latest=latest)
        detail = t("update.footer_ready_detail", lang)
        card_state = "available"
    elif state == "installing":
        title = t("update.footer_installing", lang).format(latest=latest)
        detail = t("update.footer_installing_detail", lang)
        card_state = "available"
        tone = "primary"
    elif state == "error":
        title = t("update.footer_idle", lang).format(version=version)
        detail = t("update.footer_error_detail", lang)
        card_state = "error"
        tone = "danger"
    else:
        title = t("update.footer_idle", lang).format(version=version)
        detail = t("update.footer_idle_detail", lang)
    return {"title": title, "detail": detail, "card_state": card_state, "tone": tone}


class UpdateController(QObject):
    """Holds update state and runs network work on the shared worker pool."""

    state_changed = Signal()

    def __init__(self, config, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.config = config
        self.state = "idle"
        self.release: ReleaseInfo | None = None
        self.downloaded_path: Path | None = None
        self.error_code: str | None = None
        self.error_detail = ""
        self.downloaded = 0
        self.total: int | None = None
        self._cancel_event: threading.Event | None = None
        self._auto = False

    # ---------- derived state ----------
    @property
    def current_version(self) -> str:
        return APP_VERSION

    @property
    def is_busy(self) -> bool:
        return self.state in {"checking", "downloading", "installing"}

    @property
    def is_dismissed(self) -> bool:
        if self.release is None:
            return True
        return str(self.config.get_path("updates.dismissed_version") or "") == self.release.version

    def _emit(self) -> None:
        self.state_changed.emit()

    def _set(self, state: str, error_code: str | None = None, detail: str = "") -> None:
        self.state = state
        self.error_code = error_code
        self.error_detail = detail
        self._emit()

    # ---------- actions ----------
    def check(self, auto: bool = False) -> None:
        if self.is_busy:
            return
        self._auto = auto
        self._set("checking")
        run_async(self._check_worker, self._on_checked, self._on_check_failed, parent=self)

    def _check_worker(self) -> dict:
        try:
            check = updater.check_for_update(APP_VERSION)
        except UpdateError as exc:
            return {"ok": False, "code": exc.code, "detail": exc.detail}
        except Exception as exc:  # pragma: no cover - defensive
            return {"ok": False, "code": "http_error", "detail": str(exc)}
        return {"ok": True, "check": check}

    def _on_checked(self, result: dict) -> None:
        if not result.get("ok"):
            code = str(result.get("code") or "http_error")
            if self._auto:
                self.state = "idle"
                self.error_code = code
                self.error_detail = str(result.get("detail") or "")
                self._emit()
            else:
                self._set("error", code, str(result.get("detail") or ""))
            return
        check: UpdateCheck = result["check"]
        self.release = check.release
        self.downloaded_path = None
        self.downloaded = 0
        asset = check.release.asset if check.release else None
        self.total = asset.size if asset else None
        try:
            self.config.set_path("updates.last_checked", datetime.now(timezone.utc).isoformat(timespec="seconds"))
        except OSError:
            pass
        self._set("available" if check.update_available else "up_to_date")

    def _on_check_failed(self, message: str) -> None:
        if self._auto:
            self.state = "idle"
            self.error_code = "http_error"
            self.error_detail = message
            self._emit()
        else:
            self._set("error", "http_error", message)

    def download(self) -> None:
        if self.is_busy or self.release is None:
            return
        if self.release.asset is None:
            self._set("error", "no_asset")
            return
        self._cancel_event = threading.Event()
        self.downloaded = 0
        self.total = self.release.asset.size
        self._set("downloading")
        run_async(
            self._download_worker,
            self._on_downloaded,
            self._on_download_failed,
            parent=self,
            on_progress=self._on_progress,
        )

    def _download_worker(self, progress=None) -> dict:
        if self.release is None:
            return {"ok": False, "code": "no_asset", "detail": ""}
        callback = (lambda done, total: progress((done, total))) if progress is not None else None
        try:
            path = updater.download_update(
                self.release,
                progress=callback,
                cancel_event=self._cancel_event,
            )
        except UpdateError as exc:
            return {"ok": False, "code": exc.code, "detail": exc.detail}
        except Exception as exc:  # pragma: no cover - defensive
            return {"ok": False, "code": "download_failed", "detail": str(exc)}
        return {"ok": True, "path": str(path)}

    def _on_progress(self, value: object) -> None:
        try:
            done, total = value  # type: ignore[misc]
        except (TypeError, ValueError):
            return
        self.downloaded = int(done or 0)
        if total:
            self.total = int(total)
        self._emit()

    def _on_downloaded(self, result: dict) -> None:
        if result.get("ok"):
            self.downloaded_path = Path(str(result.get("path")))
            self._set("ready")
            return
        code = str(result.get("code") or "download_failed")
        if code == "cancelled":
            self._set("available", "cancelled")
        else:
            self._set("error", code, str(result.get("detail") or ""))

    def _on_download_failed(self, message: str) -> None:
        self._set("error", "download_failed", message)

    def cancel_download(self) -> None:
        if self._cancel_event is not None:
            self._cancel_event.set()

    def install(self) -> updater.InstallPaths:
        if self.state != "ready" or self.downloaded_path is None:
            raise UpdateError("missing_download")
        if not updater.can_self_install():
            raise UpdateError("not_packaged")
        paths = updater.install_update(
            self.downloaded_path,
            current_exe=updater.running_executable(),
            pid=os.getpid(),
        )
        self._set("installing")
        return paths

    def dismiss(self) -> None:
        if self.release is not None:
            try:
                self.config.set_path("updates.dismissed_version", self.release.version)
            except OSError:
                pass
        self._emit()

    def open_release_page(self) -> None:
        url = self.release.page_url if self.release is not None else RELEASES_PAGE_URL
        QDesktopServices.openUrl(QUrl(url))


class UpdateBanner(QFrame):
    """Dismissible banner shown above the page stack when an update is available."""

    def __init__(self, main) -> None:
        super().__init__()
        self.main = main
        self.controller: UpdateController = main.updater
        self.lang = main.lang
        self.setObjectName("UpdateBanner")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 10, 12, 10)
        layout.setSpacing(12)

        theme = getattr(main, "_theme", None)
        colors = theme_colors(theme)
        self.icon_label = make_icon_tile("download", theme, "primary", 34)
        layout.addWidget(self.icon_label, 0, alignment=Qt.AlignVCenter)

        text_col = QVBoxLayout()
        text_col.setSpacing(1)
        self.title_label = make_label("", "SectionTitle")
        self.body_label = make_label("", "CardSubtitle")
        text_col.addWidget(self.title_label)
        text_col.addWidget(self.body_label)
        layout.addLayout(text_col, 1)

        self.action_btn = make_button(
            t("update.banner_action", self.lang), "Primary", self._open, icon="download", icon_color="#ffffff"
        )
        self.dismiss_btn = make_button(
            "", "Ghost", self._dismiss, tooltip=t("update.dismiss", self.lang), icon="close", icon_color=colors["muted"]
        )
        layout.addWidget(self.action_btn)
        layout.addWidget(self.dismiss_btn)
        self.controller.state_changed.connect(self.sync)
        self.sync()

    def sync(self) -> None:
        controller = self.controller
        release = controller.release
        visible = (
            controller.state == "available"
            and release is not None
            and not controller.is_dismissed
        )
        if visible and release is not None:
            self.title_label.setText(t("update.banner_title", self.lang).format(version=release.version))
            size = fmt_bytes(release.asset.size) if release.asset and release.asset.size else ""
            body = f"PCly {release.version} · {size}" if size else t("update.banner_body", self.lang)
            self.body_label.setText(body)
        self.setVisible(bool(visible))

    def _open(self) -> None:
        self.main.open_updates()

    def _dismiss(self) -> None:
        self.controller.dismiss()
        self.sync()


class UpdatesPanel(QFrame):
    """Updates card embedded in the Settings page."""

    def __init__(self, main) -> None:
        super().__init__()
        self.main = main
        self.controller: UpdateController = main.updater
        self.lang = main.lang
        self.setObjectName("GlassCard")
        theme = getattr(main, "_theme", None)
        colors = theme_colors(theme)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(11)

        header = QHBoxLayout()
        header.setSpacing(11)
        self.icon_tile = make_icon_tile("download", theme, "primary", 38)
        header.addWidget(self.icon_tile, 0, alignment=Qt.AlignVCenter)
        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        title_col.addWidget(make_label(t("update.section", self.lang), "SectionTitle"))
        title_col.addWidget(make_label(t("update.subtitle", self.lang), "CardSubtitle", wrap=True))
        header.addLayout(title_col, 1)
        self.version_badge = make_badge(f"v{APP_VERSION}", "muted")
        self.status_badge = make_badge("", "muted")
        header.addWidget(self.version_badge, 0, alignment=Qt.AlignVCenter)
        header.addWidget(self.status_badge, 0, alignment=Qt.AlignVCenter)
        layout.addLayout(header)

        self.status_label = make_label("", "Muted", wrap=True)
        layout.addWidget(self.status_label)

        self.progress = QProgressBar()
        self.progress.setObjectName("UpdateProgress")
        self.progress.setRange(0, 100)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(8)
        self.progress_label = make_label("", "Muted")
        self.progress_row = QHBoxLayout()
        self.progress_row.setSpacing(10)
        self.progress_row.addWidget(self.progress, 1)
        self.progress_row.addWidget(self.progress_label, 0)
        layout.addLayout(self.progress_row)

        self.notes = QTextBrowser()
        self.notes.setObjectName("ReleaseNotes")
        self.notes.setOpenExternalLinks(True)
        self.notes.setMinimumHeight(96)
        self.notes.setMaximumHeight(190)
        self.notes.document().setDefaultStyleSheet(
            "code, tt { font-family: 'Consolas', 'Cascadia Mono', monospace; font-size: 12px; }"
            "h1 { font-size: 17px; margin-top: 8px; margin-bottom: 4px; }"
            "h2 { font-size: 15px; margin-top: 8px; margin-bottom: 4px; }"
            "h3 { font-size: 13px; margin-top: 6px; margin-bottom: 2px; }"
            "p { margin-top: 3px; margin-bottom: 3px; }"
            "ul, ol { margin-top: 2px; margin-bottom: 2px; }"
        )
        layout.addWidget(self.notes)

        self.source_note = make_label("", "Muted", wrap=True, tone="warning")
        layout.addWidget(self.source_note)

        self.check_btn = make_button(
            t("update.check", self.lang), on_click=self._check, icon="refresh", icon_color=colors["text"]
        )
        self.download_btn = make_button(
            t("update.download", self.lang), "Primary", self._download, icon="download", icon_color="#ffffff"
        )
        self.cancel_btn = make_button(t("update.cancel", self.lang), on_click=self._cancel)
        self.install_btn = make_button(
            t("update.install", self.lang), "Primary", self._install, icon="refresh", icon_color="#ffffff"
        )
        self.release_btn = make_button(
            t("update.open_release", self.lang), on_click=self.controller.open_release_page, icon="external", icon_color=colors["text"]
        )
        self.buttons_row = QHBoxLayout()
        self.buttons_row.setSpacing(8)
        for button in (self.check_btn, self.download_btn, self.cancel_btn, self.install_btn, self.release_btn):
            self.buttons_row.addWidget(button)
        self.buttons_row.addStretch(1)
        layout.addLayout(self.buttons_row)

        self.controller.state_changed.connect(self.sync)
        self.sync()

    # ---------- actions ----------
    def _check(self) -> None:
        self.controller.check()

    def _download(self) -> None:
        self.controller.download()

    def _cancel(self) -> None:
        self.controller.cancel_download()

    def _install(self) -> None:
        controller = self.controller
        version = controller.release.version if controller.release is not None else ""
        if not confirm_dialog(
            self,
            t("update.confirm_title", self.lang),
            t("update.confirm_body", self.lang).format(version=version),
        ):
            return
        try:
            controller.install()
        except UpdateError as exc:
            controller._set("error", exc.code, exc.detail)
            return
        self.main.quit_for_update()

    # ---------- rendering ----------
    def sync(self) -> None:
        controller = self.controller
        lang = self.lang
        state = controller.state
        release = controller.release
        packaged = updater.can_self_install()
        has_asset = bool(release and release.asset)
        self.version_badge.setText(f"v{APP_VERSION}")

        badge_text = ""
        badge_variant = "muted"
        message = ""
        tone: str | None = None
        if state == "idle":
            badge_text = ""
            last_checked = controller.config.get_path("updates.last_checked")
            if last_checked:
                message = t("update.last_checked", lang).format(time=fmt_time(last_checked))
                tone = "muted"
            else:
                message = ""
                tone = "muted"
        elif state == "checking":
            badge_text = t("update.badge_checking", lang)
            message = t("update.checking", lang)
            tone = "muted"
        elif state == "up_to_date":
            badge_text = t("update.badge_up_to_date", lang)
            badge_variant = "success"
            message = t("update.up_to_date", lang).format(version=APP_VERSION)
            tone = "success"
        elif state == "available":
            badge_text = t("update.available_badge", lang)
            badge_variant = "default"
            version = release.version if release else ""
            if controller.error_code == "cancelled":
                message = t("update.err.cancelled", lang)
                tone = "warning"
            else:
                message = t("update.available", lang).format(version=version)
                tone = None
        elif state == "downloading":
            badge_text = t("update.badge_downloading", lang)
            badge_variant = "warning"
            version = release.version if release else ""
            message = t("update.downloading", lang).format(version=version)
            tone = "muted"
        elif state == "ready":
            badge_text = t("update.ready_badge", lang)
            badge_variant = "success"
            version = release.version if release else ""
            message = t("update.ready", lang).format(version=version)
            tone = "success"
        elif state == "installing":
            badge_text = t("update.badge_installing", lang)
            badge_variant = "warning"
            message = t("update.installing", lang)
            tone = "muted"
        else:  # error
            badge_text = t("update.badge_error", lang)
            badge_variant = "danger"
            message = error_message(controller.error_code, lang, controller.error_detail)
            tone = "error"

        self.status_badge.setVisible(bool(badge_text))
        if badge_text:
            self.status_badge.setText(badge_text)
            set_badge_variant(self.status_badge, badge_variant)
        self.status_label.setVisible(bool(message))
        set_tone(self.status_label, message, tone)

        downloading = state == "downloading"
        self._set_progress_visible(downloading)
        if downloading:
            total = controller.total
            done = controller.downloaded
            if total:
                percent = int(max(0, min(100, round(done * 100 / total))))
                self.progress.setRange(0, 100)
                self.progress.setValue(percent)
                self.progress_label.setText(
                    t("update.download_progress", lang).format(
                        done=fmt_bytes(done), total=fmt_bytes(total), percent=percent
                    )
                )
            else:
                self.progress.setRange(0, 0)
                self.progress_label.setText(t("update.download_progress_unknown", lang).format(done=fmt_bytes(done)))

        show_notes = bool(release) and (
            state in {"available", "downloading", "ready", "installing"}
            or (state == "error" and controller.error_code not in CHECK_ERROR_CODES)
        )
        self.notes.setVisible(show_notes)
        if show_notes and release is not None:
            self.notes.setMarkdown(self._notes_markdown(release, lang))
            self._normalize_code_fragments()

        source_text = ""
        if state == "available" and not packaged:
            source_text = t("update.source_mode", lang)
        elif state == "available" and not has_asset:
            source_text = t("update.no_asset", lang)
        self.source_note.setVisible(bool(source_text))
        self.source_note.setText(source_text)

        self.check_btn.setVisible(state not in {"downloading", "installing"})
        self.check_btn.setEnabled(state not in {"checking", "downloading", "installing"})
        self.download_btn.setVisible(state == "available" and packaged and has_asset)
        self.cancel_btn.setVisible(downloading)
        self.install_btn.setVisible(state == "ready" and packaged)
        self.release_btn.setVisible(release is not None and state not in {"downloading", "installing"})

    def _normalize_code_fragments(self) -> None:
        """Keep inline code spans readable: Qt's markdown importer shrinks them."""
        document = self.notes.document()
        cursor = QTextCursor(document)
        block = document.begin()
        while block.isValid():
            iterator = block.begin()
            while not iterator.atEnd():
                fragment = iterator.fragment()
                if fragment.isValid() and fragment.charFormat().fontFixedPitch():
                    fmt = QTextCharFormat(fragment.charFormat())
                    fmt.setFontFamilies(["Consolas", "Cascadia Mono", "Courier New"])
                    fmt.setFontPointSize(9.5)
                    cursor.setPosition(fragment.position())
                    cursor.setPosition(fragment.position() + fragment.length(), QTextCursor.KeepAnchor)
                    cursor.mergeCharFormat(fmt)
                iterator += 1
            block = block.next()

    def _set_progress_visible(self, visible: bool) -> None:
        self.progress.setVisible(visible)
        self.progress_label.setVisible(visible)

    def _notes_markdown(self, release: ReleaseInfo, lang: str) -> str:
        parts: list[str] = []
        meta: list[str] = [f"**{release.title}**"]
        if release.asset is not None:
            asset_bits = [release.asset.name]
            if release.asset.size:
                asset_bits.append(fmt_bytes(release.asset.size))
            meta.append(" · ".join(asset_bits))
        if release.published_at:
            meta.append(t("update.published", lang).format(date=fmt_time(release.published_at)))
        parts.append(" · ".join(meta))
        notes = (release.notes or "").strip()
        if notes:
            parts.append(notes)
        else:
            parts.append(f"_{t('update.no_notes', lang)}_")
        return "\n\n".join(parts)

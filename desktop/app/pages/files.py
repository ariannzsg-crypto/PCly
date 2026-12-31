"""File Manager page: recordings and screenshots inside the PCly output folder."""
from __future__ import annotations

import base64

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QComboBox, QDialog, QHBoxLayout, QInputDialog, QLineEdit, QTreeWidgetItem, QVBoxLayout

from ...core.i18n import t
from ..widgets import (
    ScrollPage,
    card,
    card_with_actions,
    confirm_dialog,
    empty_state,
    hbox,
    make_badge,
    make_button,
    make_label,
    scroll_tree,
    set_tone,
    theme_colors,
)
from ..workers import run_async
from .common import error_text, fmt_bytes, fmt_num, fmt_time


class FilesPage(ScrollPage):
    def __init__(self, main) -> None:
        super().__init__()
        self.main = main
        self.router = main.router
        self.lang = main.lang
        self._busy = False
        self._files: list[dict] = []
        theme = getattr(main, "_theme", None)
        colors = theme_colors(theme)

        header = self.page_title(t("files.title", self.lang), t("files.subtitle", self.lang))
        self.refresh_btn = make_button(
            t("common.refresh", self.lang), on_click=self.refresh, icon="refresh", icon_color=colors["text"]
        )
        header.add_action(self.refresh_btn)

        filters_card, filters_layout = card()
        filters_layout.setContentsMargins(12, 10, 12, 10)
        self.kind_combo = QComboBox()
        self.kind_combo.addItem(t("common.all", self.lang), "all")
        self.kind_combo.addItem(t("files.recordings", self.lang), "recordings")
        self.kind_combo.addItem(t("files.screenshots", self.lang), "screenshots")
        self.search = QLineEdit()
        self.search.setPlaceholderText(t("common.search", self.lang))
        self.search.returnPressed.connect(self.refresh)
        self.sort_combo = QComboBox()
        for label, value in (
            (t("files.sort_date", self.lang), "date"),
            (t("files.sort_size", self.lang), "size"),
            (t("files.sort_name", self.lang), "name"),
        ):
            self.sort_combo.addItem(label, value)
        self.order_combo = QComboBox()
        self.order_combo.addItem(t("files.order_newest", self.lang), "desc")
        self.order_combo.addItem(t("files.order_oldest", self.lang), "asc")
        filters = QHBoxLayout()
        filters.setSpacing(8)
        filters.addWidget(self.kind_combo)
        filters.addWidget(self.search, 1)
        filters.addWidget(self.sort_combo)
        filters.addWidget(self.order_combo)
        filters_layout.addLayout(filters)
        self.add(filters_card)

        self.info_label = make_label("", "Muted", wrap=True)
        self.add(self.info_label)

        self.count_badge = make_badge("0", "muted")
        list_card, list_layout = card_with_actions(t("files.library", self.lang), "", [self.count_badge])
        self.tree = scroll_tree()
        self.tree.setColumnCount(5)
        self.tree.setHeaderLabels([
            t("files.col_name", self.lang), t("files.col_kind", self.lang), t("files.col_size", self.lang),
            t("files.col_modified", self.lang), t("files.col_path", self.lang),
        ])
        self.tree.setMinimumHeight(300)
        self.tree.itemSelectionChanged.connect(self._update_buttons)
        list_layout.addWidget(self.tree)
        self.empty_label = empty_state("files", t("files.empty", self.lang), theme=theme)
        self.empty_label.setVisible(False)
        list_layout.addWidget(self.empty_label)
        self.preview_btn = make_button(t("files.preview", self.lang), on_click=self.preview, icon="monitor", icon_color=colors["text"])
        self.delete_btn = make_button(t("common.delete", self.lang), "Danger", self.delete_selected, icon="close", icon_color="#ffffff")
        self.move_btn = make_button(t("files.move", self.lang), on_click=self.move_selected, icon="external", icon_color=colors["text"])
        self.telegram_btn = make_button(t("files.send_telegram", self.lang), on_click=self.send_telegram, icon="send", icon_color=colors["text"])
        list_layout.addLayout(hbox(self.preview_btn, self.move_btn, self.telegram_btn, None, self.delete_btn))
        self.result_label = make_label("", wrap=True)
        list_layout.addWidget(self.result_label)
        self.add(list_card)
        self.finish()
        self._update_buttons()

    def on_show(self) -> None:
        self.refresh()

    def refresh(self) -> None:
        if self._busy:
            return
        self._busy = True
        self.refresh_btn.setEnabled(False)
        payload = {
            "kind": self.kind_combo.currentData(),
            "query": self.search.text().strip(),
            "sort": self.sort_combo.currentData(),
            "order": self.order_combo.currentData(),
        }
        run_async(self.router.files.list_files, self._on_data, self._on_error, parent=self, payload=payload)

    def _on_error(self, message: str) -> None:
        self._busy = False
        self.refresh_btn.setEnabled(True)
        set_tone(self.result_label, f"✕ {error_text(message)}", "error")

    def _on_data(self, data: dict) -> None:
        self._busy = False
        self.refresh_btn.setEnabled(True)
        lang = self.lang
        self._files = data.get("files", [])
        self.tree.clear()
        for item in self._files:
            row = QTreeWidgetItem([
                item["name"],
                item["kind"],
                fmt_bytes(item["size_bytes"]),
                fmt_time(item["modified"]),
                item.get("relative") or item["path"],
            ])
            row.setData(0, Qt.UserRole, item["path"])
            self.tree.addTopLevelItem(row)
        self.tree.resizeColumnToContents(0)
        self.tree.setVisible(bool(self._files))
        self.empty_label.setVisible(not self._files)
        self.count_badge.setText(str(data.get("count", 0)))
        free = fmt_bytes(data.get("disk_free_bytes"))
        total = fmt_bytes(data.get("disk_total_bytes"))
        self.info_label.setText(
            t("files.info", lang).format(
                count=data.get("count", 0), size=fmt_bytes(data.get("total_size_bytes")), free=free, total=total
            ) + f" · {data.get('output_dir', '')}"
        )
        self._update_buttons()

    def _selected_path(self) -> str | None:
        items = self.tree.selectedItems()
        if not items:
            return None
        return str(items[0].data(0, Qt.UserRole))

    def _update_buttons(self) -> None:
        has_selection = self._selected_path() is not None and not self._busy
        for button in (self.preview_btn, self.delete_btn, self.move_btn, self.telegram_btn):
            button.setEnabled(has_selection)

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        self.refresh_btn.setEnabled(not busy)
        self._update_buttons()

    def preview(self) -> None:
        path = self._selected_path()
        if not path or self._busy:
            return
        self._set_busy(True)
        run_async(self.router.files.preview, self._show_preview, self._on_error, parent=self, payload={"path": path})

    def _show_preview(self, data: dict) -> None:
        self._set_busy(False)
        lang = self.lang
        dialog = QDialog(self)
        dialog.setWindowTitle(str(data.get("name") or t("files.preview", lang)))
        dialog.resize(780, 580)
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)
        encoded = data.get("inline_base64") or data.get("thumbnail_base64")
        if encoded:
            pixmap = QPixmap()
            pixmap.loadFromData(base64.b64decode(encoded))
            image = make_label()
            image.setAlignment(Qt.AlignCenter)
            image.setPixmap(pixmap.scaled(740, 460, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            layout.addWidget(image)
        else:
            layout.addWidget(make_label(t("files.no_inline_preview", lang), "Muted"))
        lines = [
            f"{data.get('kind')} · {fmt_bytes(data.get('size_bytes'))} · {fmt_time(data.get('modified'))}",
            str(data.get("path") or ""),
        ]
        if data.get("duration_s") is not None:
            lines.insert(1, f"Duration: {fmt_num(data.get('duration_s'), 1)} s")
        if data.get("active"):
            lines.append(t("files.recording_now", lang))
        layout.addWidget(make_label("\n".join(lines), "Muted", wrap=True))
        layout.addLayout(hbox(None, make_button(t("common.close", lang), "Primary", dialog.accept)))
        dialog.exec()

    def delete_selected(self) -> None:
        path = self._selected_path()
        if not path or self._busy:
            return
        if not confirm_dialog(self, t("common.delete", self.lang), t("files.delete_confirm", self.lang).format(path=path)):
            return
        self._set_busy(True)
        run_async(self.router.files.delete, self._on_action, self._on_error, parent=self, payload={"path": path, "confirm": True})

    def move_selected(self) -> None:
        path = self._selected_path()
        if not path or self._busy:
            return
        destination, ok = QInputDialog.getText(self, t("files.move", self.lang), t("files.move_prompt", self.lang))
        if not ok or not destination.strip():
            return
        self._set_busy(True)
        run_async(self.router.files.move, self._on_action, self._on_error, parent=self,
                  payload={"path": path, "destination_dir": destination.strip(), "confirm": True})

    def send_telegram(self) -> None:
        path = self._selected_path()
        if not path or self._busy:
            return
        self._set_busy(True)
        run_async(self.router.files.send_telegram, self._on_action, self._on_error, parent=self, payload={"path": path})

    def _on_action(self, result: dict) -> None:
        self._set_busy(False)
        lang = self.lang
        if "deleted" in result:
            text = f"✓ {t('files.deleted', lang).format(name=result['deleted'])}"
        elif "moved_to" in result:
            text = f"✓ {t('files.moved', lang).format(path=result['moved_to'])}"
        elif result.get("queued"):
            text = f"✓ {t('files.queued', lang).format(name=result.get('file_name'))}"
        else:
            text = f"✓ {t('common.success', lang)}"
        set_tone(self.result_label, text, "success")
        self.refresh()

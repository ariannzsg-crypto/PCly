"""Device Connection page: one-time request codes and credential storage."""
from __future__ import annotations

import platform

import httpx
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QLineEdit

from ...core.config import machine_code
from ...core.i18n import t
from ..widgets import (
    ScrollPage,
    card,
    confirm_dialog,
    hbox,
    make_badge,
    make_button,
    make_chip,
    make_label,
    set_badge_variant,
    set_tone,
    vbox,
)
from ..workers import run_async
from .common import error_text, fmt_time


class ConnectionPage(ScrollPage):
    def __init__(self, main) -> None:
        super().__init__()
        self.main = main
        self.router = main.router
        self.config = main.config
        self.lang = main.lang
        self._busy = False
        self._request: dict | None = None
        header = self.page_title(t("connection.title", self.lang), t("connection.subtitle", self.lang))
        self.state_badge = make_badge("", "muted")
        header.add_action(self.state_badge)

        columns = hbox(spacing=12)

        left_col = vbox(spacing=12)
        status_card, status_layout = card(t("connection.status_title", self.lang), t("connection.status_subtitle", self.lang))
        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(9)
        grid.setColumnStretch(1, 1)
        self.value_labels: dict[str, object] = {}
        rows = [
            ("device", "connection.device"),
            ("device_id", "connection.device_id"),
            ("server", "connection.server"),
            ("relay", "connection.relay"),
            ("machine_code", "connection.machine_code"),
        ]
        for row, (key, title_key) in enumerate(rows):
            grid.addWidget(make_label(t(title_key, self.lang), "KeyLabel"), row, 0, alignment=Qt.AlignLeft | Qt.AlignTop)
            value = make_label("—", "ValueLabel", wrap=True)
            value.setTextInteractionFlags(Qt.TextSelectableByMouse)
            grid.addWidget(value, row, 1)
            self.value_labels[key] = value
        status_layout.addLayout(grid)
        self.new_btn = make_button(
            t("connection.new_request", self.lang), "Primary", self.new_request, icon="connection", icon_color="#ffffff"
        )
        self.unlink_btn = make_button(
            t("connection.disconnect", self.lang), "Danger", self.unlink, icon="close", icon_color="#ffffff"
        )
        status_layout.addLayout(hbox(self.new_btn, None, self.unlink_btn))
        left_col.addWidget(status_card)

        steps_card, steps_layout = card(t("connection.steps_title", self.lang))
        steps_col = vbox(spacing=8)
        for number, key in (("1", "connection.step1"), ("2", "connection.step2"), ("3", "connection.step3")):
            steps_col.addLayout(hbox(make_chip(number, "accent"), make_label(t(key, self.lang), "ValueLabel", wrap=True), spacing=9))
        steps_layout.addLayout(steps_col)
        left_col.addWidget(steps_card)

        endpoints_card, endpoints_layout = card(
            t("connection.endpoints_title", self.lang),
            t("connection.endpoints_subtitle", self.lang),
        )
        endpoints_grid = QGridLayout()
        endpoints_grid.setHorizontalSpacing(18)
        endpoints_grid.setVerticalSpacing(9)
        endpoints_grid.setColumnStretch(1, 1)
        self.server_edit = QLineEdit()
        self.relay_edit = QLineEdit()
        for edit in (self.server_edit, self.relay_edit):
            edit.setMinimumHeight(38)
        endpoints_grid.addWidget(make_label(t("connection.server_url", self.lang), "KeyLabel"), 0, 0)
        endpoints_grid.addWidget(self.server_edit, 0, 1)
        endpoints_grid.addWidget(make_label(t("connection.relay_url", self.lang), "KeyLabel"), 1, 0)
        endpoints_grid.addWidget(self.relay_edit, 1, 1)
        endpoints_layout.addLayout(endpoints_grid)
        self.save_endpoints_btn = make_button(
            t("connection.save_endpoints", self.lang), "Primary", self.save_endpoints, icon="check", icon_color="#ffffff"
        )
        endpoints_layout.addLayout(hbox(self.save_endpoints_btn, None))
        self.endpoints_result = make_label("", "Muted", wrap=True)
        endpoints_layout.addWidget(self.endpoints_result)
        left_col.addWidget(endpoints_card)
        left_col.addStretch(1)
        columns.addLayout(left_col, 3)

        request_card, request_layout = card(t("connection.request_code", self.lang), t("connection.code", self.lang))
        self.request_code_label = make_label("—", "CodeDisplay")
        self.request_code_label.setAlignment(Qt.AlignCenter)
        self.request_code_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        request_layout.addWidget(self.request_code_label)
        self.expiry_label = make_label("", "Muted")
        self.expiry_label.setAlignment(Qt.AlignCenter)
        request_layout.addWidget(self.expiry_label)
        request_layout.addWidget(make_label(t("connection.request_hint", self.lang), "Muted", wrap=True))
        self.code_edit = QLineEdit()
        self.code_edit.setPlaceholderText(t("connection.code_placeholder", self.lang))
        self.code_edit.setMinimumHeight(40)
        self.code_edit.returnPressed.connect(self.connect_device)
        self.connect_btn = make_button(
            t("connection.connect", self.lang), "Primary", self.connect_device, icon="check", icon_color="#ffffff"
        )
        request_layout.addLayout(hbox(self.code_edit, self.connect_btn, spacing=8))
        self.result_label = make_label("", wrap=True)
        request_layout.addWidget(self.result_label)
        columns.addWidget(request_card, 2)
        self.add_layout(columns)
        self.finish()
        self._sync_endpoint_fields()
        self._update_status()

    def on_show(self) -> None:
        self._sync_endpoint_fields()
        self._update_status()

    def _sync_endpoint_fields(self) -> None:
        self.server_edit.setText(str(self.config.get_path("server_url") or ""))
        self.relay_edit.setText(str(self.config.get_path("relay_url") or ""))

    def save_endpoints(self) -> None:
        server = self.server_edit.text().strip().rstrip("/")
        relay = self.relay_edit.text().strip().rstrip("/")
        if not server.startswith(("http://", "https://")) or not relay.startswith(("ws://", "wss://")):
            set_tone(self.endpoints_result, f"✕ {t('connection.endpoints_invalid', self.lang)}", "error")
            return
        self.config.update({"server_url": server, "relay_url": relay})
        self.server_edit.setText(server)
        self.relay_edit.setText(relay)
        set_tone(self.endpoints_result, f"✓ {t('connection.endpoints_saved', self.lang)}", "success")
        self._update_status()
        self.main.agent.reconnect()

    def _update_status(self) -> None:
        lang = self.lang
        linked = bool(self.config.get_path("device_token"))
        connected = bool(getattr(self.main.agent, "connected", False))
        if not linked:
            badge = t("common.not_linked", lang)
            variant = "muted"
        elif connected:
            badge = f"{t('common.linked', lang)} · {t('common.online', lang)}"
            variant = "success"
        else:
            badge = f"{t('common.linked', lang)} · {t('common.offline', lang)}"
            variant = "warning"
        self.state_badge.setText(badge)
        set_badge_variant(self.state_badge, variant)
        self.value_labels["device"].setText(str(self.config.get_path("device_name") or "—"))
        self.value_labels["device_id"].setText(str(self.config.get_path("device_id") or "—"))
        self.value_labels["server"].setText(str(self.config.get_path("server_url") or "—"))
        self.value_labels["relay"].setText(str(self.config.get_path("relay_url") or "—"))
        self.value_labels["machine_code"].setText(machine_code())
        self.unlink_btn.setEnabled(linked and not self._busy)
        self.new_btn.setEnabled(not self._busy)

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        self.connect_btn.setEnabled(not busy)
        self._update_status()

    def _server(self) -> str:
        return str(self.config.get_path("server_url") or "").rstrip("/")

    def _do_request(self) -> dict:
        payload = {
            "machine_code": machine_code(),
            "machine_name": platform.node() or "Windows PC",
            "os_info": f"{platform.system()} {platform.release()}".strip(),
        }
        try:
            response = httpx.post(f"{self._server()}/api/connect/requests", json=payload, timeout=10.0)
        except Exception:
            raise RuntimeError("server_unreachable")
        if response.status_code >= 400:
            raise RuntimeError(self._detail(response))
        return response.json()

    def _do_redeem(self, request: dict, code: str) -> dict:
        payload = {"code": code, "request_id": request["request_id"], "request_secret": request["request_secret"]}
        try:
            response = httpx.post(f"{self._server()}/api/connect/redeem", json=payload, timeout=10.0)
        except Exception:
            raise RuntimeError("server_unreachable")
        if response.status_code >= 400:
            raise RuntimeError(self._detail(response))
        return response.json()

    @staticmethod
    def _detail(response: httpx.Response) -> str:
        try:
            data = response.json()
            if isinstance(data, dict) and data.get("detail"):
                return str(data["detail"])
        except Exception:
            pass
        return f"http_{response.status_code}"

    def new_request(self) -> None:
        if self._busy:
            return
        self._set_busy(True)
        set_tone(self.result_label, "…", "muted")
        run_async(self._do_request, self._on_request, self._on_error, parent=self)

    def _on_request(self, data: dict) -> None:
        self._set_busy(False)
        self._request = data
        self.request_code_label.setText(str(data.get("request_code") or "—"))
        self.expiry_label.setText(
            t("connection.expires", self.lang).format(time=fmt_time(data.get("expires_at")))
            if data.get("expires_at")
            else ""
        )
        set_tone(self.result_label, t("connection.request_hint", self.lang), "muted")

    def connect_device(self) -> None:
        if self._busy:
            return
        code = self.code_edit.text().strip()
        if not code:
            set_tone(self.result_label, f"✕ {t('connection.need_code', self.lang)}", "error")
            return
        if self._request is None:
            set_tone(self.result_label, f"✕ {t('connection.need_request', self.lang)}", "error")
            return
        self._set_busy(True)
        run_async(self._do_redeem, self._on_redeem, self._on_error, parent=self, request=self._request, code=code)

    def _on_redeem(self, data: dict) -> None:
        self._set_busy(False)
        self.config.update({
            "device_id": data.get("device_id"),
            "device_token": data.get("device_token"),
            "device_name": data.get("device_name") or self.config.get_path("device_name"),
            "linked_at": data.get("linked_at"),
        })
        self._request = None
        self.request_code_label.setText("—")
        self.expiry_label.setText("")
        self.code_edit.clear()
        set_tone(
            self.result_label,
            f"✓ {t('connection.linked_ok', self.lang)}: {data.get('device_name')}",
            "success",
        )
        self.main.agent.reconnect()
        self._update_status()
        self.main._update_status()

    def _on_error(self, message: str) -> None:
        self._set_busy(False)
        set_tone(self.result_label, f"✕ {error_text(message)}", "error")

    def unlink(self) -> None:
        if self._busy:
            return
        if not confirm_dialog(self, t("connection.disconnect", self.lang), t("connection.unlink_confirm", self.lang)):
            return
        self.config.update({"device_id": None, "device_token": None, "linked_at": None})
        self.main.agent.reconnect()
        set_tone(self.result_label, t("connection.unlinked_hint", self.lang), "warning")
        self._update_status()
        self.main._update_status()

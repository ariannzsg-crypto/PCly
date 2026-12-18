"""Device Connection page: one-time request codes and credential storage."""
from __future__ import annotations

import platform

import httpx

from ...core.config import machine_code
from ...core.i18n import t
from ..widgets import ScrollPage, card, confirm_dialog, hbox, make_button, make_label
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

        self.page_title(t("connection.title", self.lang), t("connection.subtitle", self.lang))

        status_card, status_layout = card(t("connection.linked_as", self.lang))
        self.status_label = make_label("", wrap=True)
        status_layout.addWidget(self.status_label)
        self.new_btn = make_button(t("connection.new_request", self.lang), "Primary", self.new_request)
        self.unlink_btn = make_button(t("connection.disconnect", self.lang), "Danger", self.unlink)
        status_layout.addLayout(hbox(self.new_btn, None, self.unlink_btn))
        self.add(status_card)

        request_card, request_layout = card(t("connection.request_code", self.lang))
        self.request_code_label = make_label("—", "PageTitle")
        self.expiry_label = make_label("", "Muted")
        request_layout.addWidget(self.request_code_label)
        request_layout.addWidget(self.expiry_label)
        request_layout.addWidget(make_label(t("connection.instructions", self.lang), "Muted", wrap=True))
        self.code_edit = make_label()
        from PySide6.QtWidgets import QLineEdit

        self.code_edit = QLineEdit()
        self.code_edit.setPlaceholderText(t("connection.code_placeholder", self.lang))
        self.code_edit.returnPressed.connect(self.connect_device)
        self.connect_btn = make_button(t("connection.connect", self.lang), "Primary", self.connect_device)
        request_layout.addLayout(hbox(self.code_edit, self.connect_btn))
        self.result_label = make_label("", wrap=True)
        request_layout.addWidget(self.result_label)
        self.add(request_card)
        self.finish()
        self._update_status()

    def on_show(self) -> None:
        self._update_status()

    def _update_status(self) -> None:
        lang = self.lang
        linked = bool(self.config.get_path("device_token"))
        connected = bool(getattr(self.main.agent, "connected", False))
        lines = [
            f"{t('common.linked', lang) if linked else t('common.not_linked', lang)} · "
            f"{t('common.online' if connected else 'common.offline', lang)}",
            f"Device: {self.config.get_path('device_name') or '—'}",
            f"Device ID: {self.config.get_path('device_id') or '—'}",
            f"Server: {self.config.get_path('server_url')}",
            f"Relay: {self.config.get_path('relay_url')}",
            f"Machine code: {machine_code()}",
        ]
        self.status_label.setText("\n".join(lines))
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
        self.result_label.setText("…")
        run_async(self._do_request, self._on_request, self._on_error, parent=self)

    def _on_request(self, data: dict) -> None:
        self._set_busy(False)
        self._request = data
        self.request_code_label.setText(str(data.get("request_code") or "—"))
        self.expiry_label.setText(f"Expires: {fmt_time(data.get('expires_at'))}")
        self.result_label.setText("Approve this request code in PCly Master Bot, then enter the connection code here.")

    def connect_device(self) -> None:
        if self._busy:
            return
        code = self.code_edit.text().strip()
        if not code:
            self.result_label.setText("Enter the connection code from the bot.")
            return
        if self._request is None:
            self.result_label.setText("Create a new request first.")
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
        self.result_label.setText(f"✓ {t('common.linked', self.lang)}: {data.get('device_name')}")
        self.main.agent.reconnect()
        self._update_status()

    def _on_error(self, message: str) -> None:
        self._set_busy(False)
        self.result_label.setText(f"✕ {error_text(message)}")

    def unlink(self) -> None:
        if self._busy:
            return
        if not confirm_dialog(self, t("connection.disconnect", self.lang), "Remove the device credential from this computer?"):
            return
        self.config.update({"device_id": None, "device_token": None, "linked_at": None})
        self.main.agent.reconnect()
        self.result_label.setText("This computer was unlinked. Revoke the device in the bot if you want to block it permanently.")
        self._update_status()

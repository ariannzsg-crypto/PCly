"""Recording Studio page: FFmpeg capture with real hardware encoder detection."""
from __future__ import annotations

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QCheckBox, QComboBox, QGridLayout, QSpinBox

from ...core.i18n import t
from ..widgets import ScrollPage, card, hbox, make_badge, make_button, make_label, set_badge_variant, set_tone
from ..workers import run_async
from .common import error_text, fmt_bytes, fmt_num, fmt_time


class RecordingPage(ScrollPage):
    def __init__(self, main) -> None:
        super().__init__()
        self.main = main
        self.router = main.router
        self.recorder = main.router.recorder
        self.lang = main.lang
        self._busy = False
        saved = self.router.config.get_path("recording", {}) or {}

        header = self.page_title(t("recording.title", self.lang), t("recording.subtitle", self.lang))
        self.status_badge = make_badge(t("recording.idle", self.lang), "muted")
        self.replay_badge = make_badge(t("common.coming_soon", self.lang), "warning")
        header.add_action(self.status_badge)
        header.add_action(self.replay_badge)

        options_card, options = card(t("recording.capture_settings", self.lang), t("recording.status", self.lang))
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(10)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        self.res_combo = QComboBox()
        self.res_combo.addItems(["720p", "1080p", "1440p"])
        self.res_combo.setCurrentText(saved.get("resolution", "1080p"))
        self.fps_combo = QComboBox()
        self.fps_combo.addItems(["30", "60"])
        self.fps_combo.setCurrentText(str(saved.get("fps", 60)))
        self.bitrate = QSpinBox()
        self.bitrate.setRange(1000, 100000)
        self.bitrate.setSingleStep(500)
        self.bitrate.setValue(int(saved.get("bitrate_kbps", 12000)))
        self.encoder_combo = QComboBox()
        for name in ("auto", "h264_amf", "h264_nvenc", "h264_qsv", "libx264"):
            self.encoder_combo.addItem(name, name)
        index = self.encoder_combo.findData(saved.get("encoder", "auto"))
        if index >= 0:
            self.encoder_combo.setCurrentIndex(index)
        self.sys_audio = QCheckBox(t("recording.system_audio", self.lang))
        self.sys_audio.setChecked(bool(saved.get("record_system_audio", True)))
        self.mic = QCheckBox(t("recording.microphone", self.lang))
        self.mic.setChecked(bool(saved.get("record_microphone", False)))
        self.sys_device = QComboBox()
        self.mic_device = QComboBox()
        self.sys_device.addItem("Auto", "")
        self.mic_device.addItem("Auto", "")

        grid.addWidget(make_label(t("recording.resolution", self.lang), "KeyLabel"), 0, 0)
        grid.addWidget(self.res_combo, 0, 1)
        grid.addWidget(make_label(t("recording.fps", self.lang), "KeyLabel"), 0, 2)
        grid.addWidget(self.fps_combo, 0, 3)
        grid.addWidget(make_label(t("recording.bitrate", self.lang), "KeyLabel"), 1, 0)
        grid.addWidget(self.bitrate, 1, 1)
        grid.addWidget(make_label(t("recording.encoder", self.lang), "KeyLabel"), 1, 2)
        grid.addWidget(self.encoder_combo, 1, 3)
        grid.addWidget(self.sys_audio, 2, 0)
        grid.addWidget(self.sys_device, 2, 1)
        grid.addWidget(self.mic, 2, 2)
        grid.addWidget(self.mic_device, 2, 3)
        options.addLayout(grid)

        buttons = hbox(spacing=8)
        bg = self._bg_color()
        self.start_btn = make_button(t("recording.start", self.lang), "Primary", lambda: self._run("recording.start"), icon="recording", icon_color=bg)
        self.pause_btn = make_button(t("common.pause", self.lang), on_click=lambda: self._run("recording.pause"), icon="pause", icon_color=self._text_color())
        self.resume_btn = make_button(t("common.resume", self.lang), on_click=lambda: self._run("recording.resume"), icon="play", icon_color=self._text_color())
        self.stop_btn = make_button(t("recording.stop", self.lang), "Danger", lambda: self._run("recording.stop"), icon="stop", icon_color="#ff4d5a")
        self.shot_btn = make_button(t("recording.screenshot", self.lang), on_click=self.screenshot, icon="camera", icon_color=self._text_color())
        self.replay_btn = make_button(t("recording.replay", self.lang), tooltip=t("common.coming_soon", self.lang), icon="refresh", icon_color=self._text_color())
        self.replay_btn.setEnabled(False)
        for button in (self.start_btn, self.pause_btn, self.resume_btn, self.stop_btn, self.shot_btn, self.replay_btn):
            buttons.addWidget(button)
        buttons.addStretch(1)
        options.addLayout(buttons)
        self.result_label = make_label("", wrap=True)
        options.addWidget(self.result_label)
        self.add(options_card)
        self.result_label.setVisible(False)

        caps_card, caps_layout = card(t("recording.capabilities", self.lang), "FFmpeg / encoders / audio")
        self.caps_label = make_label("", "Muted", wrap=True)
        caps_layout.addWidget(self.caps_label)
        self.add(caps_card)

        list_card, list_layout = card(t("recording.history", self.lang), str(self.recorder.output_dir()))
        self.list_label = make_label("", wrap=True)
        list_layout.addWidget(self.list_label)
        list_layout.addLayout(hbox(None, make_button(t("common.refresh", self.lang), on_click=self.load_recordings, icon="refresh", icon_color=self._text_color())))
        self.add(list_card)
        self.finish()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._sync_state)
        self.timer.start(700)

    def _text_color(self) -> str:
        colors = ((getattr(self.main, "_theme", None) or {}).get("colors") or {})
        return colors.get("text", "#f6f1e9")

    def _bg_color(self) -> str:
        colors = ((getattr(self.main, "_theme", None) or {}).get("colors") or {})
        return colors.get("bg", "#060608")

    def on_show(self) -> None:
        self.load_capabilities()
        self.load_recordings()
        self._sync_state()

    def _sync_state(self) -> None:
        if not self.isVisible():
            return
        recording = self.recorder.is_recording
        if not recording:
            self.status_badge.setText(t("recording.idle", self.lang))
            set_badge_variant(self.status_badge, "muted")
        elif self.recorder._paused:
            self.status_badge.setText(t("recording.paused", self.lang))
            set_badge_variant(self.status_badge, "warning")
        else:
            self.status_badge.setText(t("recording.recording", self.lang))
            set_badge_variant(self.status_badge, "danger")
        self.pause_btn.setEnabled(recording and not self.recorder._paused and self._busy is False)
        self.resume_btn.setEnabled(recording and bool(self.recorder._paused) and self._busy is False)
        self.stop_btn.setEnabled(recording and self._busy is False)

    def load_capabilities(self) -> None:
        run_async(self.recorder.capability, self._on_caps, self._on_error, parent=self)

    def _on_caps(self, caps: dict) -> None:
        lang = self.lang
        ffmpeg = caps.get("ffmpeg")
        encoders = caps.get("encoders", {})
        devices = caps.get("audio_devices", [])
        lines = []
        if ffmpeg:
            lines.append(f"FFmpeg: {ffmpeg}")
        else:
            lines.append(t("recording.ffmpeg_missing", lang))
        lines.append("Encoders: " + ", ".join(f"{name}{' ✓' if ok else ' ✕'}" for name, ok in encoders.items()))
        lines.append("Audio devices: " + (", ".join(devices) if devices else "—"))
        self.caps_label.setText("\n".join(lines))
        current_sys = self.sys_device.currentData()
        current_mic = self.mic_device.currentData()
        for combo in (self.sys_device, self.mic_device):
            combo.blockSignals(True)
            combo.clear()
            combo.addItem("Auto", "")
            for device in devices:
                combo.addItem(device, device)
            combo.blockSignals(False)
        if current_sys:
            self.sys_device.setCurrentIndex(max(0, self.sys_device.findData(current_sys)))
        if current_mic:
            self.mic_device.setCurrentIndex(max(0, self.mic_device.findData(current_mic)))
        self.start_btn.setEnabled(bool(ffmpeg))

    def _payload(self) -> dict:
        return {
            "resolution": self.res_combo.currentText(),
            "fps": int(self.fps_combo.currentText()),
            "bitrate_kbps": int(self.bitrate.value()),
            "encoder": self.encoder_combo.currentData(),
            "record_system_audio": self.sys_audio.isChecked(),
            "record_microphone": self.mic.isChecked(),
            "system_audio_device": self.sys_device.currentData() or "",
            "microphone_device": self.mic_device.currentData() or "",
        }

    def _run(self, action: str) -> None:
        if self._busy:
            return
        self._busy = True
        self._set_buttons(False)
        if action == "recording.start":
            payload = self._payload()
            # Remember chosen capture settings.
            self.router.config.update({"recording": payload})
            run_async(self.recorder.start, self._on_result, self._on_error, parent=self, payload=payload)
        elif action == "recording.stop":
            run_async(self.recorder.stop, self._on_result, self._on_error, parent=self)
        elif action == "recording.pause":
            run_async(self.recorder.pause, self._on_result, self._on_error, parent=self)
        else:
            run_async(self.recorder.resume, self._on_result, self._on_error, parent=self)

    def _set_buttons(self, enabled: bool) -> None:
        self._busy = not enabled
        self.start_btn.setEnabled(enabled and bool(self.recorder.ffmpeg_path()))
        self.shot_btn.setEnabled(enabled)
        self._sync_state()

    def screenshot(self) -> None:
        if self._busy:
            return
        self._busy = True
        self.shot_btn.setEnabled(False)
        run_async(self.recorder.screenshot, self._on_result, self._on_error, parent=self)

    def _on_error(self, message: str) -> None:
        self._busy = False
        self._set_buttons(True)
        self.result_label.setVisible(True)
        set_tone(self.result_label, f"✕ {error_text(message)}", "error")
        self.load_recordings()

    def _on_result(self, result: dict) -> None:
        self._busy = False
        self._set_buttons(True)
        lang = self.lang
        if "file_name" in result and "started_at" in result:
            text = f"✓ {result['file_name']} · {fmt_num(result.get('duration_s'), 1)} s · {fmt_bytes(result.get('size_bytes'))}"
        elif "encoder" in result and "file_name" in result:
            warnings = result.get("warnings") or []
            text = f"✓ {result['file_name']} · {result['encoder']} · {result['resolution']} @ {result['fps']} fps · {result['bitrate_kbps']} Kbit/s"
            if warnings:
                text += "\n⚠ " + ", ".join(error_text(w) for w in warnings)
        elif "path" in result and "size_bytes" in result and "file_name" in result:
            text = f"✓ {result['file_name']} · {fmt_bytes(result.get('size_bytes'))}"
        else:
            text = t("common.success", lang)
        self.result_label.setVisible(True)
        set_tone(self.result_label, text, "success")
        self.load_recordings()
        self._sync_state()

    def load_recordings(self) -> None:
        run_async(self.recorder.list_recordings, self._on_recordings, None, parent=self)

    def _on_recordings(self, data: dict) -> None:
        recordings = data.get("recordings", [])
        shots = data.get("screenshots", [])
        if not recordings and not shots:
            self.list_label.setText(t("recording.empty", self.lang))
            return
        lines = [f"● {item['name']} · {fmt_bytes(item['size_bytes'])} · {fmt_time(item['modified'])}" for item in recordings]
        lines += [f"▣ {item['name']} · {fmt_bytes(item['size_bytes'])} · {fmt_time(item['modified'])}" for item in shots]
        self.list_label.setText("\n".join(lines))

    def shutdown(self) -> None:
        self.timer.stop()

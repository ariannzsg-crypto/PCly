"""Recording Studio page: FFmpeg capture with real hardware encoder detection."""
from __future__ import annotations

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QCheckBox, QComboBox, QLabel, QLineEdit, QSpinBox

from ...core.i18n import t
from ..widgets import ScrollPage, card, hbox, make_button, make_label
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

        self.page_title(t("recording.title", self.lang), t("recording.subtitle", self.lang))
        self.status_badge = make_label(t("recording.idle", self.lang), "Badge")
        self.replay_badge = make_label(t("common.coming_soon", self.lang), "BadgeSoon")
        self.add_layout(hbox(self.status_badge, None, make_label(t("recording.status", self.lang), "Muted"), self.replay_badge))

        options_card, options = card(t("recording.title", self.lang))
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
        self.sys_device.addItem(t("recording.encoder", self.lang) if False else "Auto", "")
        self.mic_device.addItem("Auto", "")

        options.addLayout(hbox(make_label(t("recording.resolution", self.lang), "Muted"), self.res_combo,
                               make_label(t("recording.fps", self.lang), "Muted"), self.fps_combo,
                               make_label(t("recording.bitrate", self.lang), "Muted"), self.bitrate))
        options.addLayout(hbox(make_label(t("recording.encoder", self.lang), "Muted"), self.encoder_combo, self.sys_audio, self.mic))
        options.addLayout(hbox(make_label(t("recording.system_audio", self.lang), "Muted"), self.sys_device,
                               make_label(t("recording.microphone", self.lang), "Muted"), self.mic_device))
        buttons = hbox()
        self.start_btn = make_button(f"⏺ {t('recording.start', self.lang)}", "Primary", lambda: self._run("recording.start"))
        self.pause_btn = make_button(f"⏸ {t('common.pause', self.lang)}", on_click=lambda: self._run("recording.pause"))
        self.resume_btn = make_button(f"▶ {t('common.resume', self.lang)}", on_click=lambda: self._run("recording.resume"))
        self.stop_btn = make_button(f"⏹ {t('recording.stop', self.lang)}", "Danger", lambda: self._run("recording.stop"))
        self.shot_btn = make_button(f"📸 {t('recording.screenshot', self.lang)}", on_click=self.screenshot)
        self.replay_btn = make_button(f"⏪ {t('recording.replay', self.lang)}", tooltip=t("common.coming_soon", self.lang))
        self.replay_btn.setEnabled(False)
        for button in (self.start_btn, self.pause_btn, self.resume_btn, self.stop_btn, self.shot_btn, self.replay_btn):
            buttons.addWidget(button)
        buttons.addStretch(1)
        options.addLayout(buttons)
        self.result_label = make_label("", wrap=True)
        options.addWidget(self.result_label)
        self.add(options_card)
        self.result_label.setVisible(False)

        caps_card, caps_layout = card(t("recording.title", self.lang), self.lang == "fa" and "FFmpeg" or "FFmpeg / encoders / audio")
        self.caps_label = make_label("", "Muted", wrap=True)
        caps_layout.addWidget(self.caps_label)
        self.add(caps_card)

        list_card, list_layout = card("Recordings", str(self.recorder.output_dir()))
        self.list_label = make_label("", wrap=True)
        list_layout.addWidget(self.list_label)
        list_layout.addLayout(hbox(None, make_button(t("common.refresh", self.lang), on_click=self.load_recordings)))
        self.add(list_card)
        self.finish()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._sync_state)
        self.timer.start(700)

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
        elif self.recorder._paused:
            self.status_badge.setText(t("recording.paused", self.lang))
        else:
            self.status_badge.setText(t("recording.recording", self.lang))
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
        self.result_label.setText(f"✕ {error_text(message)}")
        self.load_recordings()

    def _on_result(self, result: dict) -> None:
        self._busy = False
        self._set_buttons(True)
        lang = self.lang
        if "file_name" in result and "started_at" in result:
            text = f"⏹ {result['file_name']} · {fmt_num(result.get('duration_s'), 1)} s · {fmt_bytes(result.get('size_bytes'))}"
        elif "encoder" in result and "file_name" in result:
            warnings = result.get("warnings") or []
            text = f"⏺ {result['file_name']} · {result['encoder']} · {result['resolution']} @ {result['fps']} fps · {result['bitrate_kbps']} Kbit/s"
            if warnings:
                text += "\n⚠ " + ", ".join(error_text(w) for w in warnings)
        elif "path" in result and "size_bytes" in result and "file_name" in result:
            text = f"📸 {result['file_name']} · {fmt_bytes(result.get('size_bytes'))}"
        else:
            text = t("common.success", lang)
        self.result_label.setVisible(True)
        self.result_label.setText(text)
        self.load_recordings()
        self._sync_state()

    def load_recordings(self) -> None:
        run_async(self.recorder.list_recordings, self._on_recordings, None, parent=self)

    def _on_recordings(self, data: dict) -> None:
        recordings = data.get("recordings", [])
        shots = data.get("screenshots", [])
        if not recordings and not shots:
            self.list_label.setText(t("recording.history", self.lang) + ": —")
            return
        lines = [f"🎬 {item['name']} · {fmt_bytes(item['size_bytes'])} · {fmt_time(item['modified'])}" for item in recordings]
        lines += [f"📸 {item['name']} · {fmt_bytes(item['size_bytes'])} · {fmt_time(item['modified'])}" for item in shots]
        self.list_label.setText("\n".join(lines))

    def shutdown(self) -> None:
        self.timer.stop()

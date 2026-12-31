"""Recording Studio page: FFmpeg capture with real hardware encoder detection."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QCheckBox, QComboBox, QGridLayout

from ...core.i18n import t
from ..visuals import QualitySlider
from ..widgets import (
    ScrollPage,
    SelectableTile,
    card,
    card_with_actions,
    clear_layout,
    empty_state,
    hbox,
    list_row,
    make_badge,
    make_button,
    make_icon_tile,
    make_label,
    set_badge_variant,
    set_tone,
    theme_colors,
    vbox,
)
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
        self._recordings: list[dict] = []
        self._screenshots: list[dict] = []
        saved = self.router.config.get_path("recording", {}) or {}
        theme = getattr(main, "_theme", None)

        header = self.page_title(t("recording.title", self.lang), t("recording.subtitle", self.lang))
        self.status_badge = make_badge(t("recording.idle", self.lang), "muted")
        self.replay_badge = make_badge(t("common.coming_soon", self.lang), "warning")
        header.add_action(self.status_badge)
        header.add_action(self.replay_badge)

        top_row = hbox(spacing=12)
        sources_card, sources_layout = card(t("recording.sources", self.lang))
        tiles_row = hbox(spacing=10)
        self.source_fullscreen = SelectableTile(
            "monitor", t("recording.source_fullscreen", self.lang), theme=theme, selected=True
        )
        self.source_window = SelectableTile(
            "crop", t("recording.source_window", self.lang), t("common.coming_soon", self.lang), theme=theme, disabled=True
        )
        self.source_area = SelectableTile(
            "crop", t("recording.source_area", self.lang), t("common.coming_soon", self.lang), theme=theme, disabled=True
        )
        for tile in (self.source_fullscreen, self.source_window, self.source_area):
            tiles_row.addWidget(tile, 1)
        sources_layout.addLayout(tiles_row)
        self.source_caption = make_label(t("recording.source_display", self.lang), "Muted")
        sources_layout.addWidget(self.source_caption)
        top_row.addWidget(sources_card, 3)

        audio_card, audio_layout = card(t("recording.audio_title", self.lang))
        self.sys_audio = QCheckBox(t("recording.system_audio", self.lang))
        self.sys_audio.setChecked(bool(saved.get("record_system_audio", True)))
        self.mic = QCheckBox(t("recording.microphone", self.lang))
        self.mic.setChecked(bool(saved.get("record_microphone", False)))
        self.sys_device = QComboBox()
        self.mic_device = QComboBox()
        self.sys_device.addItem(t("recording.device_auto", self.lang), "")
        self.mic_device.addItem(t("recording.device_auto", self.lang), "")
        for combo in (self.sys_device, self.mic_device):
            combo.setFixedWidth(190)
        audio_layout.addLayout(hbox(self.sys_audio, None, self.sys_device, spacing=9))
        audio_layout.addLayout(hbox(self.mic, None, self.mic_device, spacing=9))
        top_row.addWidget(audio_card, 2)
        self.add_layout(top_row)

        options_card, options_layout = card(t("recording.quality", self.lang), t("recording.capture_settings", self.lang))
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
        self.encoder_combo = QComboBox()
        for name in ("auto", "h264_amf", "h264_nvenc", "h264_qsv", "libx264"):
            self.encoder_combo.addItem(name, name)
        index = self.encoder_combo.findData(saved.get("encoder", "auto"))
        if index >= 0:
            self.encoder_combo.setCurrentIndex(index)
        grid.addWidget(make_label(t("recording.resolution", self.lang), "KeyLabel"), 0, 0)
        grid.addWidget(self.res_combo, 0, 1)
        grid.addWidget(make_label(t("recording.fps", self.lang), "KeyLabel"), 0, 2)
        grid.addWidget(self.fps_combo, 0, 3)
        grid.addWidget(make_label(t("recording.encoder", self.lang), "KeyLabel"), 1, 0)
        grid.addWidget(self.encoder_combo, 1, 1)
        self.cap_label = make_label("", "Muted")
        grid.addWidget(self.cap_label, 1, 2, 1, 2, alignment=Qt.AlignRight | Qt.AlignVCenter)
        options_layout.addLayout(grid)

        quality_header = hbox(make_label(t("recording.bitrate", self.lang), "KeyLabel"), None, spacing=8)
        self.bitrate = QualitySlider()
        self.bitrate.setRange(1000, 100000)
        self.bitrate.setValue(int(saved.get("bitrate_kbps", 12000)))
        self.bitrate.valueChanged.connect(self._on_bitrate)
        options_layout.addLayout(quality_header)
        options_layout.addWidget(self.bitrate)
        scale_row = hbox(
            make_label(t("recording.quality_low", self.lang), "MetricSub"),
            None,
            make_label(t("recording.quality_high", self.lang), "MetricSub"),
            spacing=8,
        )
        options_layout.addLayout(scale_row)
        self._on_bitrate(self.bitrate.value())
        self.add(options_card)

        controls_card, controls_layout = card(t("recording.toolbar", self.lang), t("recording.status", self.lang))
        buttons = hbox(spacing=8)
        colors = theme_colors(theme)
        self.start_btn = make_button(
            t("recording.start", self.lang), "Primary", lambda: self._run("recording.start"),
            icon="recording", icon_color="#ffffff",
        )
        self.pause_btn = make_button(
            t("common.pause", self.lang), on_click=lambda: self._run("recording.pause"),
            icon="pause", icon_color=colors["text"],
        )
        self.resume_btn = make_button(
            t("common.resume", self.lang), on_click=lambda: self._run("recording.resume"),
            icon="play", icon_color=colors["text"],
        )
        self.stop_btn = make_button(
            t("recording.stop", self.lang), "Danger", lambda: self._run("recording.stop"),
            icon="stop", icon_color="#ffffff",
        )
        self.shot_btn = make_button(
            t("recording.screenshot", self.lang), on_click=self.screenshot,
            icon="camera", icon_color=colors["text"],
        )
        self.replay_btn = make_button(
            t("recording.replay", self.lang), tooltip=t("common.coming_soon", self.lang),
            icon="refresh", icon_color=colors["text"],
        )
        self.replay_btn.setEnabled(False)
        for button in (self.start_btn, self.pause_btn, self.resume_btn, self.stop_btn, self.shot_btn, self.replay_btn):
            buttons.addWidget(button)
        buttons.addStretch(1)
        controls_layout.addLayout(buttons)
        self.result_label = make_label("", wrap=True)
        controls_layout.addWidget(self.result_label)
        self.result_label.setVisible(False)
        self.add(controls_card)

        bottom_row = hbox(spacing=12)
        caps_card, caps_layout = card(t("recording.capabilities", self.lang), "FFmpeg / encoders / audio")
        self.caps_label = make_label("", "Muted", wrap=True)
        self.caps_label.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        caps_layout.addWidget(self.caps_label)
        caps_layout.addStretch(1)
        bottom_row.addWidget(caps_card, 2)

        list_card, list_layout = card_with_actions(
            t("recording.history", self.lang), str(self.recorder.output_dir()),
            [make_button(
                t("common.refresh", self.lang), on_click=self.load_recordings,
                icon="refresh", icon_color=colors["text"], small=True,
            )],
        )
        self.list_box = vbox(spacing=7)
        list_layout.addLayout(self.list_box)
        self.list_empty = empty_state("files", t("recording.empty", self.lang), theme=theme)
        list_layout.addWidget(self.list_empty)
        bottom_row.addWidget(list_card, 3)
        self.add_layout(bottom_row)
        self.finish()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._sync_state)
        self.timer.start(700)

    def _on_bitrate(self, value: int) -> None:
        self.cap_label.setText(t("recording.bitrate_cap", self.lang).format(value=f"{int(value):,}"))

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
        lines.append(t("recording.encoders", lang) + ": " + ", ".join(f"{name}{' ✓' if ok else ' ✕'}" for name, ok in encoders.items()))
        lines.append(t("recording.audio_devices", lang) + ": " + (", ".join(devices) if devices else "—"))
        self.caps_label.setText("\n".join(lines))
        current_sys = self.sys_device.currentData()
        current_mic = self.mic_device.currentData()
        for combo in (self.sys_device, self.mic_device):
            combo.blockSignals(True)
            combo.clear()
            combo.addItem(t("recording.device_auto", lang), "")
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
        self._recordings = data.get("recordings", [])
        self._screenshots = data.get("screenshots", [])
        self._rebuild_recordings()

    def _rebuild_recordings(self) -> None:
        theme = getattr(self.main, "_theme", None)
        clear_layout(self.list_box)
        entries = [
            (item, "recording", t("files.recordings", self.lang), "danger")
            for item in self._recordings
        ] + [
            (item, "camera", t("files.screenshots", self.lang), "accent")
            for item in self._screenshots
        ]
        has_entries = bool(entries)
        self.list_empty.setVisible(not has_entries)
        for item, icon_name, kind_label, tone in entries[:8]:
            frame, row_layout = list_row()
            row_layout.addWidget(make_icon_tile(icon_name, theme, tone, 32), 0, alignment=Qt.AlignVCenter)
            text_col = vbox(spacing=1)
            text_col.addWidget(make_label(str(item.get("name") or "—"), "ValueLabel"))
            text_col.addWidget(make_label(
                f"{kind_label} · {fmt_bytes(item.get('size_bytes'))} · {fmt_time(item.get('modified'))}",
                "MetricSub",
            ))
            row_layout.addLayout(text_col, 1)
            self.list_box.addWidget(frame)
        if has_entries:
            self.list_box.addStretch(1)

    def shutdown(self) -> None:
        self.timer.stop()

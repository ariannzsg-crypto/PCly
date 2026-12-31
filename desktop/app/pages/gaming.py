"""Gaming Center page: installed games, profiles and performance history."""
from __future__ import annotations

from PySide6.QtWidgets import QComboBox, QGridLayout, QLineEdit, QSpinBox

from ...core.i18n import t
from ..widgets import (
    MetricCard,
    ScrollPage,
    card,
    fill_table,
    hbox,
    make_button,
    make_label,
    make_table,
    set_tone,
)
from ..workers import run_async
from .common import fmt_num, fmt_time


class GamingPage(ScrollPage):
    def __init__(self, main) -> None:
        super().__init__()
        self.main = main
        self.router = main.router
        self.lang = main.lang
        self._busy = False
        self._games: list[dict] = []

        header = self.page_title(t("gaming.title", self.lang), t("gaming.subtitle", self.lang))
        self.refresh_btn = make_button(t("common.refresh", self.lang), on_click=self.refresh, icon="refresh", icon_color=self._text_color())
        header.add_action(self.refresh_btn)
        self.note = make_label(t("gaming.fps_note", self.lang), "Muted", wrap=True)
        self.add(self.note)

        theme = getattr(main, "_theme", None)
        metrics_row = hbox(spacing=12)
        self.running_card = MetricCard(t("gaming.active", self.lang), "", "gaming", theme=theme)
        self.fps_card = MetricCard(t("dash.fps", self.lang), "FPS", "fps", theme=theme)
        self.frame_card = MetricCard("Frame Time", "ms", "clock", theme=theme)
        metrics_row.addWidget(self.running_card)
        metrics_row.addWidget(self.fps_card)
        metrics_row.addWidget(self.frame_card)
        self.add_layout(metrics_row)
        self.running_card.set_value(t("gaming.none_active", self.lang))

        games_card, games_layout = card(t("gaming.games", self.lang))
        self.games_label = make_label(t("gaming.no_games", self.lang), "Muted", wrap=True)
        games_layout.addWidget(self.games_label)
        self.add(games_card)

        editor_card, editor_layout = card(t("gaming.profile", self.lang))
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(10)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        self.game_combo = QComboBox()
        self.game_combo.currentIndexChanged.connect(self._fill_profile_fields)
        self.profile_name = QLineEdit()
        self.resolution_combo = QComboBox()
        self.resolution_combo.addItems(["720p", "1080p", "1440p"])
        self.fps_limit = QSpinBox()
        self.fps_limit.setRange(0, 1000)
        self.fps_limit.setSpecialValueText("—")
        self.notes = QLineEdit()
        self.save_btn = make_button(t("common.save", self.lang), "Primary", self.save_profile)

        grid.addWidget(make_label(t("gaming.game", self.lang), "KeyLabel"), 0, 0)
        grid.addWidget(self.game_combo, 0, 1)
        grid.addWidget(make_label(t("gaming.profile", self.lang), "KeyLabel"), 0, 2)
        grid.addWidget(self.profile_name, 0, 3)
        grid.addWidget(make_label("Resolution", "KeyLabel"), 1, 0)
        grid.addWidget(self.resolution_combo, 1, 1)
        grid.addWidget(make_label("FPS Limit", "KeyLabel"), 1, 2)
        grid.addWidget(self.fps_limit, 1, 3)
        grid.addWidget(make_label("Notes", "KeyLabel"), 2, 0)
        grid.addWidget(self.notes, 2, 1, 1, 2)
        grid.addWidget(self.save_btn, 2, 3)
        editor_layout.addLayout(grid)
        self.save_result = make_label("", "Muted")
        editor_layout.addWidget(self.save_result)
        self.add(editor_card)

        history_card, history_layout = card(t("gaming.performance", self.lang))
        self.history_label = make_label(t("gaming.performance", self.lang), "Muted")
        self.history_table = make_table(["Game", "Started", "Duration (s)", "Avg FPS", "Avg CPU %", "Avg GPU %", "Max CPU °C", "Max GPU °C"])
        self.history_table.setMinimumHeight(220)
        history_layout.addWidget(self.history_label)
        history_layout.addWidget(self.history_table)
        self.add(history_card)
        self.finish()

    def _text_color(self) -> str:
        colors = ((getattr(self.main, "_theme", None) or {}).get("colors") or {})
        return colors.get("text", "#f6f1e9")

    def on_theme(self, theme: dict) -> None:
        for metric in (self.running_card, self.fps_card, self.frame_card):
            metric.set_theme(theme)

    def on_show(self) -> None:
        self.refresh()

    def refresh(self) -> None:
        if self._busy:
            return
        self._busy = True
        self.refresh_btn.setEnabled(False)
        run_async(self._load, self._on_data, self._on_error, parent=self)

    def _load(self) -> dict:
        return {"list": self.router.gaming.list_games(), "history": self.router.gaming.history()}

    def _on_error(self, message: str) -> None:
        self._busy = False
        self.refresh_btn.setEnabled(True)
        set_tone(self.history_label, f"✕ {message}", "error")

    def _on_data(self, data: dict) -> None:
        self._busy = False
        self.refresh_btn.setEnabled(True)
        lang = self.lang
        na = t("common.unavailable", lang)
        listing = data["list"]
        history = data["history"]
        self._games = listing.get("games", [])

        previous = self.game_combo.currentData()
        self.game_combo.blockSignals(True)
        self.game_combo.clear()
        for game in self._games:
            self.game_combo.addItem(game["name"], game["id"])
        self.game_combo.blockSignals(False)
        if previous:
            index = self.game_combo.findData(previous)
            if index >= 0:
                self.game_combo.setCurrentIndex(index)
        self._fill_profile_fields()

        if self._games:
            lines = []
            for game in self._games:
                badge = "● running" if game.get("running") else ""
                supported = t("gaming.profile", lang) if game.get("profile_supported") else game.get("source", "")
                profile = game.get("profile") or {}
                profile_text = f" · {profile.get('profile_name')}" if profile else ""
                lines.append(f"{game['name']}  [{game.get('source', '')}{' · ' + supported if supported else ''}]{profile_text} {badge}")
            self.games_label.setText("\n".join(lines))
        else:
            self.games_label.setText(t("gaming.no_games", lang))

        active = listing.get("active")
        if active:
            name = next((g["name"] for g in self._games if g["id"] == active), active)
            self.running_card.set_value(name)
        else:
            self.running_card.set_value(t("gaming.none_active", lang))
        fps = listing.get("fps")
        frame = listing.get("frame_time_ms")
        self.fps_card.set_value(fmt_num(fps, 1), unavailable_text=na)
        self.frame_card.set_value(fmt_num(frame, 1), unavailable_text=na)

        sessions = history.get("sessions", [])
        rows = [
            [
                session.get("game_name"),
                fmt_time(session.get("started_at")),
                fmt_num(session.get("duration_s"), 0) or "—",
                fmt_num(session.get("avg_fps"), 1) or na,
                fmt_num(session.get("avg_cpu_usage"), 0) or na,
                fmt_num(session.get("avg_gpu_usage"), 0) or na,
                fmt_num(session.get("max_cpu_temp"), 1) or na,
                fmt_num(session.get("max_gpu_temp"), 1) or na,
            ]
            for session in sessions
        ]
        fill_table(self.history_table, rows)
        set_tone(self.history_label, f"{t('gaming.history', lang)} · {history.get('sample_count', 0)} samples", "muted")

    def _fill_profile_fields(self) -> None:
        game_id = self.game_combo.currentData()
        game = next((g for g in self._games if g["id"] == game_id), None)
        if game is None:
            return
        profile = game.get("profile") or {}
        settings = profile.get("settings") or {}
        self.profile_name.setText(profile.get("profile_name") or f"{game['name']} profile")
        res = settings.get("resolution") or "1080p"
        self.resolution_combo.setCurrentText(res if res in {"720p", "1080p", "1440p"} else "1080p")
        self.fps_limit.setValue(int(settings.get("fps_limit") or 0))
        self.notes.setText(settings.get("notes") or "")
        self.save_result.setText("")

    def save_profile(self) -> None:
        game_id = self.game_combo.currentData()
        if not game_id:
            return
        payload = {
            "game_id": game_id,
            "profile_name": self.profile_name.text().strip() or "Game profile",
            "settings": {
                "resolution": self.resolution_combo.currentText(),
                "fps_limit": int(self.fps_limit.value()),
                "notes": self.notes.text().strip(),
            },
        }
        self.save_btn.setEnabled(False)
        run_async(self.router.gaming.save_profile, self._on_saved, self._on_error, parent=self, payload=payload)

    def _on_saved(self, result: dict) -> None:
        self.save_btn.setEnabled(True)
        set_tone(self.save_result, f"✓ {t('common.success', self.lang)}", "success")
        self.refresh()

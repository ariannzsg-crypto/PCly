"""Gaming Center page: installed games, profiles and performance history."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QGridLayout, QLineEdit, QSpinBox

from ...core.i18n import t
from ..visuals import BarChart
from ..widgets import (
    MetricCard,
    ScrollPage,
    card,
    card_with_actions,
    clear_layout,
    empty_state,
    fill_table,
    hbox,
    make_badge,
    make_button,
    make_icon_tile,
    make_label,
    list_row,
    make_table,
    set_badge_variant,
    set_tone,
    theme_colors,
    vbox,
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
        theme = getattr(main, "_theme", None)

        header = self.page_title(t("gaming.title", self.lang), t("gaming.subtitle", self.lang))
        self.refresh_btn = make_button(
            t("common.refresh", self.lang), on_click=self.refresh, icon="refresh", icon_color=self._text_color()
        )
        header.add_action(self.refresh_btn)
        self.note = make_label(t("gaming.fps_note", self.lang), "Muted", wrap=True)
        self.add(self.note)

        metrics_row = hbox(spacing=12)
        self.running_card = MetricCard(t("gaming.active", self.lang), "", "gaming", theme=theme)
        self.fps_card = MetricCard(t("dash.fps", self.lang), "FPS", "fps", theme=theme)
        self.frame_card = MetricCard(t("gaming.frame_time", self.lang), "ms", "clock", theme=theme)
        metrics_row.addWidget(self.running_card)
        metrics_row.addWidget(self.fps_card)
        metrics_row.addWidget(self.frame_card)
        self.add_layout(metrics_row)
        self.running_card.set_value(t("gaming.none_active", self.lang))

        columns = hbox(spacing=12)

        self.games_count_badge = make_badge("0", "muted")
        self.games_card, games_layout = card_with_actions(
            t("gaming.games", self.lang), "", [self.games_count_badge]
        )
        self.games_box = vbox(spacing=8)
        games_layout.addLayout(self.games_box)
        self.games_empty = empty_state("gaming", t("gaming.no_games", self.lang), theme=theme)
        games_layout.addWidget(self.games_empty)
        columns.addWidget(self.games_card, 3)

        self.perf_card, perf_layout = card(t("gaming.performance", self.lang))
        self.chart = BarChart(112)
        perf_layout.addWidget(self.chart)
        perf_layout.addStretch(1)
        self.perf_summary = make_label(t("gaming.no_sessions", self.lang), "Muted", wrap=True)
        perf_layout.addWidget(self.perf_summary)
        columns.addWidget(self.perf_card, 2)
        self.add_layout(columns)

        editor_card, editor_layout = card(t("gaming.profile", self.lang), t("gaming.select_hint", self.lang))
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
        grid.addWidget(make_label(t("common.resolution", self.lang), "KeyLabel"), 1, 0)
        grid.addWidget(self.resolution_combo, 1, 1)
        grid.addWidget(make_label(t("gaming.fps_limit", self.lang), "KeyLabel"), 1, 2)
        grid.addWidget(self.fps_limit, 1, 3)
        grid.addWidget(make_label(t("gaming.notes", self.lang), "KeyLabel"), 2, 0)
        grid.addWidget(self.notes, 2, 1, 1, 2)
        grid.addWidget(self.save_btn, 2, 3)
        editor_layout.addLayout(grid)
        self.save_result = make_label("", "Muted")
        editor_layout.addWidget(self.save_result)
        self.add(editor_card)

        history_card, history_layout = card(t("gaming.performance", self.lang))
        self.history_label = make_label(t("gaming.performance", self.lang), "Muted")
        self.history_table = make_table([
            "Game", "Started", "Duration (s)", "Avg FPS", "Avg CPU %", "Avg GPU %", "Max CPU °C", "Max GPU °C",
        ])
        self.history_table.setMinimumHeight(220)
        history_layout.addWidget(self.history_label)
        history_layout.addWidget(self.history_table)
        self.add(history_card)
        self.finish()
        self.on_theme(theme or {})

    def _text_color(self) -> str:
        return theme_colors(getattr(self.main, "_theme", None))["text"]

    def on_theme(self, theme: dict) -> None:
        colors = theme_colors(theme)
        for metric in (self.running_card, self.fps_card, self.frame_card):
            metric.set_theme(theme)
        self.chart.set_colors(colors["primary"], colors["accent"], colors["muted"])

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
        theme = getattr(self.main, "_theme", None)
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

        self._rebuild_games(theme)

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

        recent = list(reversed(sessions[-8:]))
        self.chart.set_data([
            (str(session.get("game_name") or "—")[:10], max(0.0, float(session.get("duration_s") or 0)) / 60.0)
            for session in recent
        ])
        if sessions:
            last = sessions[-1]
            self.perf_summary.setText(
                f"{last.get('game_name')} · {fmt_num((last.get('duration_s') or 0) / 60.0, 0)} min · "
                f"CPU {fmt_num(last.get('avg_cpu_usage'), 0) or '—'}% · GPU {fmt_num(last.get('avg_gpu_usage'), 0) or '—'}%"
            )
        else:
            self.perf_summary.setText(t("gaming.no_sessions", lang))

    def _rebuild_games(self, theme) -> None:
        lang = self.lang
        clear_layout(self.games_box)
        self.games_count_badge.setText(str(len(self._games)))
        set_badge_variant(self.games_count_badge, "default" if self._games else "muted")
        self.games_empty.setVisible(not self._games)
        if not self._games:
            return
        for game in self._games:
            frame, row_layout = list_row()
            icon_tile = make_icon_tile("gaming", theme, "primary", 34)
            row_layout.addWidget(icon_tile, 0, alignment=Qt.AlignVCenter)
            text_col = vbox(spacing=1)
            text_col.addWidget(make_label(game["name"], "ValueLabel"))
            source = str(game.get("source") or "")
            if game.get("profile_supported"):
                source = f"{source} · {t('gaming.profile', lang)}".strip(" ·")
            text_col.addWidget(make_label(source, "MetricSub"))
            row_layout.addLayout(text_col, 1)
            profile = game.get("profile") or {}
            if game.get("running"):
                badge = make_badge(t("gaming.running", lang), "success")
                row_layout.addWidget(badge, 0, alignment=Qt.AlignVCenter)
            if profile:
                row_layout.addWidget(make_label(str(profile.get("profile_name") or ""), "Muted"), 0, alignment=Qt.AlignVCenter)
            self.games_box.addWidget(frame)
        self.games_box.addStretch(1)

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

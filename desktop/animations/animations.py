"""Lightweight Qt animations. All helpers are no-ops when animations are disabled."""
from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, Qt
from PySide6.QtWidgets import QGraphicsOpacityEffect, QStackedWidget, QWidget


def fade_in(widget: QWidget, duration: int = 260) -> None:
    if widget is None:
        return
    effect = QGraphicsOpacityEffect(widget)
    widget.setGraphicsEffect(effect)
    animation = QPropertyAnimation(effect, b"opacity", widget)
    animation.setDuration(duration)
    animation.setStartValue(0.0)
    animation.setEndValue(1.0)
    animation.setEasingCurve(QEasingCurve.OutCubic)

    def finish() -> None:
        try:
            widget.setGraphicsEffect(None)
        except RuntimeError:
            pass

    animation.finished.connect(finish)
    widget._pcly_anim = animation  # type: ignore[attr-defined]
    animation.start()


def switch_page(stack: QStackedWidget, index: int, animate: bool = True) -> None:
    stack.setCurrentIndex(index)
    if animate:
        fade_in(stack.currentWidget())

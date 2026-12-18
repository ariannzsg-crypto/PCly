"""Background workers so slow service calls never block the Qt event loop."""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal, Slot


class WorkerSignals(QObject):
    finished = Signal(object)
    failed = Signal(str)


class Worker(QRunnable):
    def __init__(self, fn: Callable, *args, **kwargs) -> None:
        super().__init__()
        self.fn = fn
        self.args = args
        self.kwargs = kwargs
        self.signals = WorkerSignals()

    def run(self) -> None:
        try:
            result = self.fn(*self.args, **self.kwargs)
        except Exception as exc:  # report to the UI thread
            self.signals.failed.emit(f"{type(exc).__name__}: {exc}")
            return
        self.signals.finished.emit(result)


class Dispatcher(QObject):
    """Runs a callback on the thread that owns this object (the GUI thread)."""

    def __init__(self, fn: Callable, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._fn = fn

    @Slot(object)
    def on_finished(self, value: object) -> None:
        self._fn(value)


class ErrorDispatcher(QObject):
    def __init__(self, fn: Callable[[str], None], parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._fn = fn

    @Slot(str)
    def on_failed(self, message: str) -> None:
        self._fn(message)


def run_async(
    fn: Callable,
    on_done: Callable | None = None,
    on_error: Callable | None = None,
    parent: QObject | None = None,
    *args,
    **kwargs,
) -> Worker:
    worker = Worker(fn, *args, **kwargs)
    if on_done is not None:
        done_dispatch = Dispatcher(on_done, parent)
        worker.signals.finished.connect(done_dispatch.on_finished)
    if on_error is not None:
        error_dispatch = ErrorDispatcher(on_error, parent)
        worker.signals.failed.connect(error_dispatch.on_failed)
    QThreadPool.globalInstance().start(worker)
    return worker

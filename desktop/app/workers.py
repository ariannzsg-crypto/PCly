"""Background workers so slow service calls never block the Qt event loop."""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal, Slot


class WorkerSignals(QObject):
    finished = Signal(object)
    failed = Signal(str)
    progress = Signal(object)


class Worker(QRunnable):
    def __init__(self, fn: Callable, *args, progress_callback: Callable | None = None, **kwargs) -> None:
        super().__init__()
        self.fn = fn
        self.args = args
        self.kwargs = kwargs
        self._progress_callback = progress_callback
        self.signals = WorkerSignals()

    def run(self) -> None:
        kwargs = dict(self.kwargs)
        if self._progress_callback is not None:
            kwargs["progress"] = self._progress_callback
        try:
            result = self.fn(*self.args, **kwargs)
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


class ProgressDispatcher(QObject):
    def __init__(self, fn: Callable[[object], None], parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._fn = fn

    @Slot(object)
    def on_progress(self, value: object) -> None:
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
    on_progress: Callable[[object], None] | None = None,
    **kwargs,
) -> Worker:
    """Run ``fn`` on the global thread pool.

    When ``on_progress`` is given, ``fn`` is called with a ``progress`` keyword
    argument it may invoke with arbitrary values to report progress.
    """
    worker = Worker(fn, *args, **kwargs)
    dispatchers: list[QObject] = []
    if on_progress is not None:
        progress_dispatch = ProgressDispatcher(on_progress, parent)
        worker._progress_callback = worker.signals.progress.emit
        worker.signals.progress.connect(progress_dispatch.on_progress)
        dispatchers.append(progress_dispatch)
    if on_done is not None:
        done_dispatch = Dispatcher(on_done, parent)
        worker.signals.finished.connect(done_dispatch.on_finished)
        dispatchers.append(done_dispatch)
    if on_error is not None:
        error_dispatch = ErrorDispatcher(on_error, parent)
        worker.signals.failed.connect(error_dispatch.on_failed)
        dispatchers.append(error_dispatch)
    worker._dispatchers = dispatchers  # type: ignore[attr-defined]
    QThreadPool.globalInstance().start(worker)
    return worker

"""Background jobs (update check and download, reading a save). Results arrive in the UI thread."""
from __future__ import annotations

import threading

from PySide6.QtCore import QObject, Signal, Slot

from .. import updater


class _Job(QObject):
    """Lives in the UI thread: its bound slots make the worker thread's emits queued calls."""
    progress = Signal(int, int)
    result = Signal(object, str)

    def __init__(self, on_result, on_progress=None):
        super().__init__()
        self.on_result, self.on_progress = on_result, on_progress
        self.result.connect(self._deliver)
        self.progress.connect(self._tick)
        _pending.add(self)   # keep it alive until the thread answers

    @Slot(int, int)
    def _tick(self, done, total):
        if self.on_progress:
            self.on_progress(done, total)

    @Slot(object, str)
    def _deliver(self, value, err):
        _pending.discard(self)
        self.on_result(value, err)

    def run(self, fn):
        def work():
            try:
                self.result.emit(fn(self), "")
            except Exception as e:  # noqa: BLE001  a broken file must not kill the thread silently
                self.result.emit(None, str(e) or type(e).__name__)
        threading.Thread(target=work, daemon=True).start()


_pending: set[_Job] = set()


def run_in_background(fn, on_result) -> None:
    """fn() in a thread; on_result(value | None, error) in the UI thread."""
    _Job(on_result).run(lambda job: fn())


def check_in_background(on_result) -> None:
    """on_result(Release | None, error)."""
    _Job(on_result).run(lambda job: updater.check())


def install_in_background(rel: updater.Release, on_result, on_progress) -> None:
    """on_result(folder | None, error); on_progress(done, total) in bytes."""
    _Job(on_result, on_progress).run(lambda job: updater.install(rel, lambda d, t: job.progress.emit(d, t)))

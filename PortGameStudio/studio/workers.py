"""Background worker primitives with buffered worker-thread logging."""
import threading
import traceback
from contextlib import nullcontext
from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, Signal

from . import core


class Signals(QObject):
    log = Signal(str)
    progress = Signal(float, str)
    finished = Signal(object)
    failed = Signal(str, bool)


class Worker(QRunnable):
    def __init__(self, fn, log_path=None):
        super().__init__()
        self.fn = fn
        self.log_path = Path(log_path) if log_path else None
        self.signals = Signals()
        self.cancel = threading.Event()

    def run(self):
        if self.log_path:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
        log_ctx = self.log_path.open("a", encoding="utf-8", buffering=1) if self.log_path else nullcontext(None)
        with log_ctx as log_file:
            def emit_log(line):
                clean = core.redact(line)
                if log_file is not None:
                    log_file.write(clean + "\n")
                self.signals.log.emit(clean)

            ctx = core.Context(emit_log, self.signals.progress.emit, self.cancel)
            try:
                self.signals.finished.emit(self.fn(ctx))
            except Exception as error:
                emit_log(traceback.format_exc())
                self.signals.failed.emit(core.redact(str(error)), isinstance(error, core.Cancelled))

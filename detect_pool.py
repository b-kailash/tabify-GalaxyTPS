"""Run status detection in worker threads without blocking a window (no GTK dependency).

`deliver(key, status, error)` is called from a worker thread; the caller hands it to the UI main loop
(for example with GLib.idle_add). The newest request per key wins, and nothing is delivered after close().
"""
import contextlib
import threading


class DetectPool:
    def __init__(self, detect, deliver, on_idle=None):
        """`on_idle()` is called (from a worker thread) when the last outstanding request has finished."""
        self._detect, self._deliver, self._on_idle = detect, deliver, on_idle
        self._generation = {}
        self._pending = 0
        self._closed = False
        self._lock = threading.Lock()

    def request(self, key, item):
        """Start detecting `item`; returns at once."""
        with self._lock:
            if self._closed:
                return
            gen = self._generation[key] = self._generation.get(key, 0) + 1
            self._pending += 1
        threading.Thread(target=self._run, args=(key, item, gen), daemon=True).start()

    def _run(self, key, item, gen):
        status, error = None, None
        try:
            status = self._detect(item)
        except Exception as exc:               # reported to the window as "could not check"
            error = exc
        with self._lock:
            self._pending -= 1
            current = self._generation.get(key) == gen and not self._closed
            idle = self._pending == 0 and not self._closed
        if current:
            with contextlib.suppress(Exception):   # the window may already be gone
                self._deliver(key, status, error)
        if idle and self._on_idle is not None:     # also after a superseded result, so the caller can refresh its buttons
            with contextlib.suppress(Exception):
                self._on_idle()

    @property
    def busy(self):
        with self._lock:
            return self._pending > 0

    @property
    def closed(self):
        with self._lock:
            return self._closed

    def close(self):
        with self._lock:
            self._closed = True

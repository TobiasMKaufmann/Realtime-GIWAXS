"""Real-time monitoring of an acquisition directory.

This delivers on the "real-time" promise of the project: instead of processing a
fixed batch of files once, :class:`RealTimeWatcher` watches a directory and
feeds each new frame to the pipeline as it lands on disk.

``watchdog`` is an optional dependency. If it is installed the watcher uses
filesystem events; otherwise it transparently falls back to lightweight polling,
so the feature works everywhere.

Example
-------
>>> from giwaxs_pipeline import GIWAXSPipeline
>>> from giwaxs_pipeline.watcher import RealTimeWatcher
>>> pipe = GIWAXSPipeline(...)            # doctest: +SKIP
>>> watcher = RealTimeWatcher(pipe)       # doctest: +SKIP
>>> watcher.start()                       # process frames as they arrive
>>> watcher.stop()                        # doctest: +SKIP
"""

from __future__ import annotations

import fnmatch
import threading
from collections.abc import Callable
from pathlib import Path

from .logging_utils import get_logger

logger = get_logger(__name__)


class RealTimeWatcher:
    """Watch a directory and process new frames through a pipeline.

    Parameters
    ----------
    pipeline:
        A :class:`~giwaxs_pipeline.core.GIWAXSPipeline` instance. Its
        ``process_new_files`` method is called with the list of newly detected
        paths.
    watch_dir:
        Directory to watch. Defaults to the pipeline's input directory.
    poll_interval:
        Seconds between scans when using the polling backend.
    on_update:
        Optional callback invoked (with the pipeline) after each batch of new
        files is processed -- handy for refreshing a live plot.
    """

    def __init__(
        self,
        pipeline,
        watch_dir: str | Path | None = None,
        poll_interval: float = 2.0,
        on_update: Callable[[object], None] | None = None,
    ) -> None:
        self.pipeline = pipeline
        self.watch_dir = Path(watch_dir) if watch_dir else Path(pipeline.input_files_dir)
        self.poll_interval = poll_interval
        self.on_update = on_update
        self._glob = pipeline.config.file_glob
        self._seen: set[str] = set()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    # ------------------------------------------------------------------ #
    def _current_files(self) -> list[Path]:
        return sorted(p for p in self.watch_dir.glob(self._glob) if p.is_file())

    def _handle_new(self, paths: list[Path]) -> None:
        fresh = [p for p in paths if p.name not in self._seen]
        if not fresh:
            return
        for p in fresh:
            self._seen.add(p.name)
        logger.info("Detected %d new frame(s): %s", len(fresh),
                    ", ".join(p.name for p in fresh))
        try:
            self.pipeline.process_new_files(fresh)
        except Exception as exc:  # noqa: BLE001 - keep watching despite a bad frame
            logger.exception("Error processing new frames: %s", exc)
            return
        if self.on_update is not None:
            self.on_update(self.pipeline)

    # ------------------------------------------------------------------ #
    def scan_once(self) -> list[Path]:
        """Scan the directory once, process any new files, return them."""
        before = set(self._seen)
        self._handle_new(self._current_files())
        return [p for p in self._current_files() if p.name not in before]

    def _poll_loop(self) -> None:
        logger.info("Polling %s every %.1fs (glob=%s)", self.watch_dir,
                    self.poll_interval, self._glob)
        while not self._stop.is_set():
            self._handle_new(self._current_files())
            self._stop.wait(self.poll_interval)

    # ------------------------------------------------------------------ #
    def start(self, process_existing: bool = True, background: bool = True) -> None:
        """Start watching.

        Parameters
        ----------
        process_existing:
            If True, frames already present when the watcher starts are processed
            first.
        background:
            If True, watch in a daemon thread and return immediately. If False,
            block until :meth:`stop` is called (e.g. from another thread or a
            signal handler).
        """
        if process_existing:
            self._handle_new(self._current_files())
        else:
            self._seen.update(p.name for p in self._current_files())

        self._stop.clear()
        try:
            self._start_watchdog()
            logger.info("Watching %s with watchdog backend", self.watch_dir)
            if not background:
                self._block()
        except ImportError:
            if background:
                self._thread = threading.Thread(target=self._poll_loop, daemon=True)
                self._thread.start()
            else:
                self._poll_loop()

    def _start_watchdog(self) -> None:
        from watchdog.events import FileSystemEventHandler
        from watchdog.observers import Observer

        watcher = self

        class _Handler(FileSystemEventHandler):
            def on_created(self, event) -> None:
                if event.is_directory:
                    return
                if fnmatch.fnmatch(Path(event.src_path).name, watcher._glob):
                    watcher._handle_new(watcher._current_files())

        self._observer = Observer()
        self._observer.schedule(_Handler(), str(self.watch_dir), recursive=False)
        self._observer.start()

    def _block(self) -> None:
        try:
            while not self._stop.is_set():
                self._stop.wait(self.poll_interval)
        finally:
            self._observer.stop()
            self._observer.join()

    def stop(self) -> None:
        """Stop watching and release resources."""
        self._stop.set()
        observer = getattr(self, "_observer", None)
        if observer is not None:
            observer.stop()
            observer.join()
        if self._thread is not None:
            self._thread.join(timeout=self.poll_interval * 2)
        logger.info("Stopped watching %s", self.watch_dir)

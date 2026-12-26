"""Cooperative stop and live answer of the requests being processed."""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar


class RunCancelled(RuntimeError):
    """The owner stopped the request."""

    def __init__(self) -> None:
        super().__init__("Demande arrêtée.")


class RunControl:
    """Link between one running request and whoever follows or stops it."""

    def __init__(self, on_delta: Callable[[str | None], None] | None = None) -> None:
        self._stop = threading.Event()
        self._on_delta = on_delta
        self.finished = threading.Event()
        self.mission_id: str | None = None
        # Nobody is watching: the tools able to act on the computer stay closed.
        self.unattended = False
        # Only the final answer is worth showing: plans and steps are not streamed.
        self.answering = False
        # What really answered, for display: name, online or not, and the model it replaced.
        self.answered_by: dict[str, object] | None = None
        self.replaced_model: str | None = None

    @property
    def cancelled(self) -> bool:
        return self._stop.is_set()

    @property
    def streams(self) -> bool:
        return self.answering and self._on_delta is not None

    def cancel(self) -> None:
        self._stop.set()

    def wait(self, seconds: float) -> bool:
        """Sleep until the stop is requested, for at most ``seconds``."""
        return self._stop.wait(seconds)

    def raise_if_cancelled(self) -> None:
        if self.cancelled:
            raise RunCancelled()

    def emit(self, text: str | None) -> None:
        """Send the next piece of the answer; ``None`` discards what was sent before."""
        if self.streams and not self.cancelled:
            self._on_delta(text)


_current_run: ContextVar[RunControl | None] = ContextVar("jarvis_current_run", default=None)


def current_run() -> RunControl | None:
    """Return the control of the request being processed, also from its worker threads."""
    return _current_run.get()


class RunRegistry:
    """Requests in progress in this process, by request identifier."""

    def __init__(self) -> None:
        self._runs: dict[str, RunControl] = {}
        self._lock = threading.Lock()

    @contextmanager
    def track(
        self,
        run_id: str,
        *,
        on_delta: Callable[[str | None], None] | None = None,
        mission_id: str | None = None,
    ) -> Iterator[RunControl]:
        control = RunControl(on_delta)
        control.mission_id = mission_id
        with self._lock:
            if run_id in self._runs:
                raise ValueError("Une demande avec cet identifiant est déjà en cours.")
            self._runs[run_id] = control
        token = _current_run.set(control)
        try:
            yield control
        finally:
            _current_run.reset(token)
            with self._lock:
                del self._runs[run_id]
            control.finished.set()

    def active(self) -> bool:
        """Return True while at least one request runs in this process."""
        with self._lock:
            return bool(self._runs)

    def cancel(self, run_id: str) -> bool:
        """Ask a request to stop. Return False when it is not running here."""
        with self._lock:
            control = self._runs.get(run_id)
        if control is None:
            return False
        control.cancel()
        return True

    def cancel_mission(self, mission_id: str) -> RunControl | None:
        """Ask the request executing this mission to stop, if it runs here."""
        with self._lock:
            control = next((run for run in self._runs.values() if run.mission_id == mission_id), None)
        if control is not None:
            control.cancel()
        return control


__all__ = ["RunCancelled", "RunControl", "RunRegistry", "current_run"]

"""Run the Hermes bridge so that its answer can be followed and stopped."""

from __future__ import annotations

import json
import subprocess
import threading
import time
from collections.abc import Sequence
from pathlib import Path
from typing import IO

from jarvis.core.run_control import RunCancelled, RunControl


POLL_SECONDS = 0.1
# Time left to the bridge to stop its tools and close the model connection by itself.
STOP_GRACE_SECONDS = 5.0


def _read_answer(stream: IO[str], lines: list[str], control: RunControl) -> None:
    for line in stream:
        try:
            payload = json.loads(line)
        except ValueError:
            payload = None
        if isinstance(payload, dict) and payload.keys() == {"delta"}:
            text = payload["delta"]
            if text is None or isinstance(text, str):
                control.emit(text)
        else:
            lines.append(line)


def _send(stream: IO[str], text: str) -> None:
    try:
        stream.write(text + "\n")
        stream.flush()
    except OSError:
        pass  # The bridge already stopped: its exit code tells why.


def _stop(process: subprocess.Popen[str], sender: threading.Thread) -> None:
    """Close the bridge input, which it treats as a stop request, then make sure it ends.

    Killing the ``uv`` launcher first would leave the bridge running on Windows.
    """
    if process.stdin is not None and not sender.is_alive():
        try:
            process.stdin.close()
        except OSError:
            pass
        try:
            process.wait(STOP_GRACE_SECONDS)
            return
        except subprocess.TimeoutExpired:
            pass
    process.kill()
    process.wait()


def run_bridge(
    command: Sequence[str],
    request: str,
    *,
    cwd: Path,
    env: dict[str, str],
    timeout: float,
    control: RunControl,
) -> subprocess.CompletedProcess[str]:
    """Behave like ``subprocess.run`` while obeying ``control``."""
    control.raise_if_cancelled()
    process = subprocess.Popen(
        command,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=cwd,
        env=env,
    )
    deadline = time.monotonic() + timeout
    answer: list[str] = []
    errors: list[str] = []
    sender = threading.Thread(target=_send, args=(process.stdin, request), daemon=True)
    readers = (
        threading.Thread(target=_read_answer, args=(process.stdout, answer, control), daemon=True),
        threading.Thread(target=lambda: errors.extend(process.stderr), daemon=True),
    )
    for thread in (sender, *readers):
        thread.start()
    try:
        while process.poll() is None:
            if control.wait(POLL_SECONDS):
                raise RunCancelled()
            if time.monotonic() >= deadline:
                raise subprocess.TimeoutExpired(command, timeout)
    except BaseException:
        _stop(process, sender)
        raise
    finally:
        # A program started by a tool may keep the pipes open: never wait for it forever.
        for reader, stream in zip(readers, (process.stdout, process.stderr)):
            reader.join(STOP_GRACE_SECONDS)
            if not reader.is_alive():
                stream.close()
    if process.stdin is not None:
        try:
            process.stdin.close()
        except OSError:
            pass
    control.raise_if_cancelled()
    return subprocess.CompletedProcess(command, process.returncode, "".join(answer), "".join(errors))


__all__ = ["run_bridge"]

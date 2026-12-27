"""Keep one secret on disk, readable only by the owner's session."""

from __future__ import annotations

import base64
import json
import os
from pathlib import Path


def _dpapi(data: bytes, *, protect: bool) -> bytes:
    """Encrypt or decrypt with the key Windows ties to the user account."""
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_char))]

    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    function = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    function.argtypes = [
        ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
        ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(Blob),
    ]
    function.restype = wintypes.BOOL
    buffer = ctypes.create_string_buffer(data, len(data))
    source = Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)))
    result = Blob()
    ui_forbidden = 0x1
    if not function(ctypes.byref(source), None, None, None, None, ui_forbidden, ctypes.byref(result)):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return ctypes.string_at(result.data, result.size)
    finally:
        kernel32.LocalFree(result.data)


def save_secret(path: Path, values: dict[str, object]) -> None:
    data = json.dumps(values, ensure_ascii=False).encode("utf-8")
    kind = "plain"
    if os.name == "nt":
        data, kind = _dpapi(data, protect=True), "dpapi"
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.unlink(missing_ok=True)
    descriptor = os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(descriptor, "w", encoding="ascii") as stream:
        json.dump({"kind": kind, "data": base64.b64encode(data).decode("ascii")}, stream)
    os.replace(temporary, path)


def load_secret(path: Path) -> dict[str, object] | None:
    """Return the saved values, or None when there are none this session can read."""
    try:
        saved = json.loads(path.read_text(encoding="ascii"))
        data = base64.b64decode(saved["data"])
        if saved["kind"] == "dpapi":
            data = _dpapi(data, protect=False)
        values = json.loads(data)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None
    return values if isinstance(values, dict) else None


__all__ = ["load_secret", "save_secret"]

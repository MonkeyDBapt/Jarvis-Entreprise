"""Sandboxed filesystem integration."""

from __future__ import annotations

from pathlib import Path


class FileSystemIntegration:
    """Read/write text only inside an explicitly configured sandbox root."""

    def __init__(self, root: str | Path, *, allow_write: bool = False) -> None:
        self.root = Path(root).expanduser().resolve()
        self.allow_write = allow_write
        self.root.mkdir(parents=True, exist_ok=True)

    def _safe_path(self, relative_path: str | Path) -> Path:
        candidate = (self.root / Path(relative_path)).resolve()
        try:
            candidate.relative_to(self.root)
        except ValueError as exc:
            raise PermissionError("filesystem path escapes the configured sandbox") from exc
        return candidate

    def read_text(self, relative_path: str | Path, *, max_bytes: int = 1_000_000) -> str:
        path = self._safe_path(relative_path)
        if not path.is_file():
            raise FileNotFoundError(relative_path)
        if path.stat().st_size > max_bytes:
            raise ValueError("file exceeds the configured read limit")
        return path.read_text(encoding="utf-8")

    def write_text(self, relative_path: str | Path, content: str) -> None:
        if not self.allow_write:
            raise PermissionError("filesystem writes are disabled")
        path = self._safe_path(relative_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def exists(self, relative_path: str | Path) -> bool:
        return self._safe_path(relative_path).exists()

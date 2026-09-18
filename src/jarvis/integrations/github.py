"""Read-only GitHub REST integration."""

from __future__ import annotations

import json
import os
from urllib.request import Request, urlopen


class GitHubIntegration:
    """Read GitHub repository metadata and files through the REST API.

    Authentication is optional for public repositories and is read from
    GITHUB_TOKEN at runtime only; no token is persisted by this integration.
    """

    API_ROOT = "https://api.github.com"

    def __init__(self, *, token: str | None = None, timeout: float = 10.0) -> None:
        self.token = token if token is not None else os.getenv("GITHUB_TOKEN")
        self.timeout = timeout

    def _get_json(self, path: str) -> dict:
        if not path.startswith("/repos/") or "?" in path or "#" in path:
            raise ValueError("only canonical repository REST paths are allowed")
        request = Request(
            self.API_ROOT + path,
            headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": "JARVIS-Enterprise/0.1",
                **({"Authorization": f"Bearer {self.token}"} if self.token else {}),
            },
        )
        with urlopen(request, timeout=self.timeout) as response:
            return json.loads(response.read().decode("utf-8"))

    def repository(self, owner: str, repo: str) -> dict:
        return self._get_json(f"/repos/{owner}/{repo}")

    def file(self, owner: str, repo: str, path: str, *, ref: str | None = None) -> dict:
        if not path or path.startswith("/") or ".." in path.split("/"):
            raise ValueError("invalid repository file path")
        suffix = f"?ref={ref}" if ref else ""
        return self._get_json(f"/repos/{owner}/{repo}/contents/{path}{suffix}")

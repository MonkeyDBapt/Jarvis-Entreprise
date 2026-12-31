"""Read-only GitHub REST integration with an explicit repository allowlist."""

from __future__ import annotations

import json
import os
from typing import Any
from urllib.parse import quote
from urllib.request import Request, urlopen


class GitHubIntegration:
    """Read GitHub repository metadata and files through the REST API."""

    tool_id = "github_read"
    API_ROOT = "https://api.github.com"
    DEFAULT_MAX_BYTES = 2_000_000

    def __init__(
        self,
        *,
        token: str | None = None,
        timeout: float = 10.0,
        allowed_repositories: set[str] | list[str] | None = None,
        max_bytes: int = DEFAULT_MAX_BYTES,
    ) -> None:
        if isinstance(max_bytes, bool) or not isinstance(max_bytes, int) or max_bytes < 1:
            raise ValueError("max_bytes must be a positive integer")
        self.token = token if token is not None else os.getenv("JARVIS_GITHUB_TOKEN")
        self.timeout = timeout
        self.max_bytes = max_bytes
        self.allowed_repositories = frozenset(
            item.strip().lower() for item in (allowed_repositories or []) if item.strip()
        )

    def _check_repository(self, owner: str, repo: str) -> None:
        repository = f"{owner}/{repo}".strip().lower()
        if repository not in self.allowed_repositories:
            raise PermissionError("repository is outside the configured GitHub allowlist")

    def _get_json(self, path: str) -> dict[str, Any]:
        if not path.startswith("/repos/") or "#" in path:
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
            data = response.read(self.max_bytes + 1)
        if len(data) > self.max_bytes:
            raise ValueError("GitHub API response exceeds the configured size limit")
        try:
            result = json.loads(data.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError("GitHub API returned invalid UTF-8 JSON") from exc
        if not isinstance(result, dict):
            raise ValueError("GitHub API response must be a JSON object")
        return result

    def repository(self, owner: str, repo: str) -> dict[str, Any]:
        self._check_repository(owner, repo)
        return self._get_json(f"/repos/{quote(owner, safe='')}/{quote(repo, safe='')}")

    def file(self, owner: str, repo: str, path: str, *, ref: str | None = None) -> dict[str, Any]:
        self._check_repository(owner, repo)
        if not path or path.startswith("/") or any(part == ".." for part in path.split("/")):
            raise ValueError("invalid repository file path")
        endpoint = (
            f"/repos/{quote(owner, safe='')}/{quote(repo, safe='')}"
            f"/contents/{quote(path, safe='/')}"
        )
        if ref is not None:
            endpoint += f"?ref={quote(ref, safe='')}"
        return self._get_json(endpoint)

    def execute(self, payload: Any = None) -> dict[str, Any]:
        """Execute one allowlisted, read-only GitHub operation through ToolAdapter."""
        if not isinstance(payload, dict):
            raise TypeError("github_read payload must be an object")
        action = payload.get("action")
        owner = payload.get("owner")
        repo = payload.get("repo")
        if not isinstance(owner, str) or not owner.strip():
            raise TypeError("github_read payload must contain an owner")
        if not isinstance(repo, str) or not repo.strip():
            raise TypeError("github_read payload must contain a repo")
        if action == "repository":
            return self.repository(owner, repo)
        if action == "file":
            path = payload.get("path")
            ref = payload.get("ref")
            if not isinstance(path, str) or not path:
                raise TypeError("github_read file action must contain a path")
            if ref is not None and not isinstance(ref, str):
                raise TypeError("github_read ref must be a string")
            return self.file(owner, repo, path, ref=ref)
        raise ValueError("github_read action must be 'repository' or 'file'")

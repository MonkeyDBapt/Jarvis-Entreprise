"""Read-only GitHub REST integration with an explicit repository allowlist."""

from __future__ import annotations

import json
import os
from urllib.parse import quote
from urllib.request import Request, urlopen


class GitHubIntegration:
    tool_id = "github_read"

    """Read GitHub repository metadata and files through the REST API.

    Authentication is optional for public repositories and is read from
    JARVIS_GITHUB_TOKEN at runtime only; no token is persisted by this
    integration. Access can additionally be constrained to an explicit
    owner/repository allowlist.
    """

    API_ROOT = "https://api.github.com"

    def __init__(
        self,
        *,
        token: str | None = None,
        timeout: float = 10.0,
        allowed_repositories: set[str] | list[str] | None = None,
    ) -> None:
        self.token = token if token is not None else os.getenv("JARVIS_GITHUB_TOKEN")
        self.timeout = timeout
        # None and an empty list both mean deny all. Repository access must
        # be explicitly allowlisted before the read-only adapter can make a request.
        self.allowed_repositories = frozenset(
            item.strip().lower() for item in (allowed_repositories or []) if item.strip()
        )

    def _check_repository(self, owner: str, repo: str) -> None:
        repository = f"{owner}/{repo}".strip().lower()
        if repository not in self.allowed_repositories:
            raise PermissionError("repository is outside the configured GitHub allowlist")

    def _get_json(self, path: str) -> dict:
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
            return json.loads(response.read().decode("utf-8"))

    def repository(self, owner: str, repo: str) -> dict:
        self._check_repository(owner, repo)
        return self._get_json(f"/repos/{quote(owner, safe='')}/{quote(repo, safe='')}")

    def file(self, owner: str, repo: str, path: str, *, ref: str | None = None) -> dict:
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

"""Low-risk built-in tool adapters.

Only read-oriented operations are enabled here. Write operations, shell
execution, browser automation, arbitrary network access, and service mutation
remain separate future integrations requiring stronger controls.
"""

from __future__ import annotations

import base64
import ipaddress
import json
import os
import socket
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlparse
from urllib.request import Request, urlopen

from jarvis.core import SecurityController, Tool, ToolRegistry

from .integration import ToolIntegration, ToolIntegrationError, bind_tool_handler


MAX_FILE_BYTES = 1_048_576
MAX_HTTP_BYTES = 2_000_000
DEFAULT_TIMEOUT = 10.0
GITHUB_API_VERSION = "2026-03-10"


BUILTIN_TOOLS: tuple[Tool, ...] = (
    Tool(
        id="file_read",
        name="File read",
        description="Read a text file from an explicitly configured allowed root.",
        configuration={
            "permission_resource": "tool:file_read",
            "permission_action": "read",
            "risk_level": "medium",
        },
    ),
    Tool(
        id="http_get",
        name="HTTP GET",
        description="Read an HTTPS resource from an explicit host allowlist.",
        configuration={
            "permission_resource": "tool:http_get",
            "permission_action": "read",
            "risk_level": "medium",
        },
    ),
    Tool(
        id="github_read",
        name="GitHub read",
        description="Read public GitHub repository metadata or file contents.",
        configuration={
            "permission_resource": "tool:github_read",
            "permission_action": "read",
            "risk_level": "medium",
        },
    ),
)


def _bounded_bytes(data: bytes, limit: int, label: str) -> bytes:
    if len(data) > limit:
        raise ToolIntegrationError(f"{label} dépasse la limite de {limit} octets.")
    return data


def _parse_payload(payload: Any) -> dict[str, Any]:
    if payload is None:
        return {}
    if not isinstance(payload, dict):
        raise TypeError("Le payload de l'outil doit être un objet JSON.")
    return payload


class FileReadAdapter:
    """Read text files only below explicitly allowed roots."""

    tool_id = "file_read"

    def __init__(self, allowed_roots: list[str | Path], *, max_bytes: int = MAX_FILE_BYTES) -> None:
        if not allowed_roots:
            raise ValueError("Au moins un dossier autorisé est requis.")
        self.allowed_roots = tuple(Path(root).expanduser().resolve() for root in allowed_roots)
        self.max_bytes = max_bytes

    def _resolve_allowed(self, raw_path: str) -> Path:
        if not isinstance(raw_path, str) or not raw_path.strip():
            raise ValueError("path doit être une chaîne non vide.")
        candidate = Path(raw_path).expanduser()
        if not candidate.is_absolute():
            candidate = self.allowed_roots[0] / candidate
        resolved = candidate.resolve()
        if not any(resolved == root or root in resolved.parents for root in self.allowed_roots):
            raise PermissionError("Le fichier demandé est hors des dossiers autorisés.")
        return resolved

    def execute(self, payload: Any = None) -> dict[str, Any]:
        data = _parse_payload(payload)
        path = self._resolve_allowed(data.get("path"))
        if not path.is_file():
            raise FileNotFoundError(str(path))
        raw = _bounded_bytes(path.read_bytes(), self.max_bytes, "Le fichier")
        encoding = data.get("encoding", "utf-8")
        if not isinstance(encoding, str):
            raise TypeError("encoding doit être une chaîne.")
        return {
            "path": str(path),
            "content": raw.decode(encoding),
            "bytes": len(raw),
        }


def _reject_private_address(host: str) -> None:
    try:
        infos = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise ToolIntegrationError(f"Impossible de résoudre l'hôte '{host}'.") from exc

    for info in infos:
        address = ipaddress.ip_address(info[4][0])
        if (
            address.is_private
            or address.is_loopback
            or address.is_link_local
            or address.is_multicast
            or address.is_reserved
            or address.is_unspecified
        ):
            raise PermissionError("Les adresses réseau privées ou locales sont refusées.")


class HttpGetAdapter:
    """Perform bounded HTTPS GET requests against an explicit host allowlist."""

    tool_id = "http_get"

    def __init__(
        self,
        allowed_hosts: set[str] | list[str],
        *,
        timeout: float = DEFAULT_TIMEOUT,
        max_bytes: int = MAX_HTTP_BYTES,
    ) -> None:
        normalized = {host.lower().rstrip(".") for host in allowed_hosts}
        if not normalized:
            raise ValueError("Une allowlist d'hôtes HTTPS est requise.")
        self.allowed_hosts = frozenset(normalized)
        self.timeout = timeout
        self.max_bytes = max_bytes

    def execute(self, payload: Any = None) -> dict[str, Any]:
        data = _parse_payload(payload)
        url = data.get("url")
        if not isinstance(url, str) or not url.strip():
            raise ValueError("url doit être une chaîne non vide.")

        parsed = urlparse(url)
        if parsed.scheme != "https" or not parsed.hostname:
            raise PermissionError("Seules les URLs HTTPS sont autorisées.")
        host = parsed.hostname.lower().rstrip(".")
        if host not in self.allowed_hosts:
            raise PermissionError(f"L'hôte '{host}' n'est pas autorisé.")
        _reject_private_address(host)

        request = Request(url, method="GET", headers={"User-Agent": "JARVIS-Enterprise/0.1"})
        try:
            with urlopen(request, timeout=self.timeout) as response:
                raw = _bounded_bytes(response.read(self.max_bytes + 1), self.max_bytes, "La réponse HTTP")
                content_type = response.headers.get("Content-Type", "")
                status = getattr(response, "status", 200)
        except HTTPError as exc:
            raise ToolIntegrationError(f"HTTP {exc.code} pour {url}.") from exc
        except URLError as exc:
            raise ToolIntegrationError(f"Échec réseau pour {url}: {exc.reason}") from exc

        return {
            "url": url,
            "status": status,
            "content_type": content_type,
            "content": raw.decode("utf-8", errors="replace"),
            "bytes": len(raw),
        }


class GitHubReadAdapter:
    """Read-only GitHub REST adapter for public repositories by default."""

    tool_id = "github_read"

    def __init__(
        self,
        *,
        token_env: str = "JARVIS_GITHUB_TOKEN",
        timeout: float = DEFAULT_TIMEOUT,
        max_bytes: int = MAX_HTTP_BYTES,
    ) -> None:
        self.token_env = token_env
        self.timeout = timeout
        self.max_bytes = max_bytes

    def _request(self, url: str) -> dict[str, Any]:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": GITHUB_API_VERSION,
            "User-Agent": "JARVIS-Enterprise/0.1",
        }
        token = os.getenv(self.token_env)
        if token:
            headers["Authorization"] = f"Bearer {token}"

        request = Request(url, method="GET", headers=headers)
        try:
            with urlopen(request, timeout=self.timeout) as response:
                raw = _bounded_bytes(response.read(self.max_bytes + 1), self.max_bytes, "La réponse GitHub")
        except HTTPError as exc:
            raise ToolIntegrationError(f"GitHub HTTP {exc.code}.") from exc
        except URLError as exc:
            raise ToolIntegrationError(f"Échec réseau GitHub: {exc.reason}") from exc

        try:
            return json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError as exc:
            raise ToolIntegrationError("GitHub a renvoyé une réponse JSON invalide.") from exc

    def execute(self, payload: Any = None) -> dict[str, Any]:
        data = _parse_payload(payload)
        owner = data.get("owner")
        repo = data.get("repo")
        if not all(isinstance(value, str) and value.strip() for value in (owner, repo)):
            raise ValueError("owner et repo sont requis.")

        operation = data.get("operation", "repo")
        base = f"https://api.github.com/repos/{quote(owner, safe='')}/{quote(repo, safe='')}"

        if operation == "repo":
            return self._request(base)
        if operation == "file":
            path = data.get("path")
            if not isinstance(path, str) or not path.strip():
                raise ValueError("path est requis pour operation=file.")
            url = f"{base}/contents/{quote(path, safe='/')}"
            if data.get("ref"):
                url += f"?ref={quote(str(data['ref']), safe='')}"
            result = self._request(url)
            if result.get("encoding") == "base64" and isinstance(result.get("content"), str):
                result["decoded_content"] = base64.b64decode(result["content"]).decode(
                    "utf-8", errors="replace"
                )
            return result

        raise ValueError("operation doit être 'repo' ou 'file'.")


def build_builtin_tool_integration(
    *,
    allowed_file_roots: list[str | Path],
    allowed_http_hosts: set[str] | list[str],
    security: SecurityController | None = None,
) -> ToolIntegration:
    """Build the read-only built-in tool catalog and its adapters."""

    registry = ToolRegistry()
    for tool in BUILTIN_TOOLS:
        registry.register(tool)

    integration = ToolIntegration(registry, security or SecurityController())
    integration.register_adapter(FileReadAdapter(allowed_file_roots))
    integration.register_adapter(HttpGetAdapter(allowed_http_hosts))
    integration.register_adapter(GitHubReadAdapter())
    return integration


def make_tool_capability_handler(integration: ToolIntegration, tool_id: str):
    """Public helper for binding a tool behind CapabilityExecutor."""

    return bind_tool_handler(integration, tool_id)

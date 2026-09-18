"""Restricted HTTPS GET integration with SSRF-oriented guardrails."""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener


class _NoRedirectHandler(HTTPRedirectHandler):
    """Prevent a validated public URL from redirecting into a private target."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise PermissionError("HTTP redirects are disabled by the JARVIS web boundary")


class WebIntegration:
    """Perform bounded HTTPS GET requests against an explicit host allowlist."""

    tool_id = "http_get"

    def __init__(
        self,
        *,
        allowed_hosts: set[str] | list[str],
        timeout: float = 10.0,
        max_bytes: int = 2_000_000,
    ) -> None:
        normalized = {host.lower().rstrip(".") for host in allowed_hosts}
        if not normalized:
            raise ValueError("an explicit HTTPS host allowlist is required")
        self.allowed_hosts = frozenset(normalized)
        self.timeout = timeout
        self.max_bytes = max_bytes

    @staticmethod
    def _validate_public_host(host: str) -> None:
        if host in {"localhost", "localhost.localdomain"} or host.endswith(".local"):
            raise PermissionError("local hostnames are blocked")
        try:
            addresses = {ipaddress.ip_address(host)}
        except ValueError:
            try:
                addresses = {
                    ipaddress.ip_address(info[4][0])
                    for info in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
                }
            except OSError as exc:
                raise ValueError("hostname could not be resolved") from exc
        if any(
            address.is_private
            or address.is_loopback
            or address.is_link_local
            or address.is_multicast
            or address.is_reserved
            or address.is_unspecified
            for address in addresses
        ):
            raise PermissionError("private or local network targets are blocked")

    def get_text(self, url: str) -> str:
        parsed = urlparse(url)
        if parsed.scheme != "https" or not parsed.hostname:
            raise PermissionError("only HTTPS URLs are allowed")
        host = parsed.hostname.lower().rstrip(".")
        if host not in self.allowed_hosts:
            raise PermissionError("host is not in the configured allowlist")
        self._validate_public_host(host)

        request = Request(url, headers={"User-Agent": "JARVIS-Enterprise/0.1"})
        with build_opener(_NoRedirectHandler()).open(request, timeout=self.timeout) as response:
            data = response.read(self.max_bytes + 1)
        if len(data) > self.max_bytes:
            raise ValueError("response exceeds the configured size limit")
        return data.decode("utf-8", errors="replace")

    def execute(self, payload=None):
        if not isinstance(payload, dict) or not isinstance(payload.get("url"), str):
            raise TypeError("http_get payload must contain a URL")
        return {"content": self.get_text(payload["url"])}

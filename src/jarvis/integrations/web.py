"""Restricted HTTP GET integration with SSRF-oriented guardrails."""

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
    """Perform bounded HTTP(S) GET requests without arbitrary local targets."""

    def __init__(self, *, timeout: float = 10.0, max_bytes: int = 2_000_000) -> None:
        self.timeout = timeout
        self.max_bytes = max_bytes

    @staticmethod
    def _validate_url(url: str) -> None:
        parsed = urlparse(url)
        if parsed.scheme not in {"https", "http"} or not parsed.hostname:
            raise ValueError("only HTTP(S) URLs are allowed")
        host = parsed.hostname.lower().rstrip(".")
        blocked_names = {"localhost", "localhost.localdomain"}
        if host in blocked_names or host.endswith(".local"):
            raise PermissionError("local hostnames are blocked")
        try:
            addresses = {ipaddress.ip_address(host)}
        except ValueError:
            try:
                addresses = {
                    ipaddress.ip_address(info[4][0])
                    for info in socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
                }
            except OSError as exc:
                raise ValueError("hostname could not be resolved") from exc
        if any(
            address.is_private
            or address.is_loopback
            or address.is_link_local
            or address.is_multicast
            or address.is_reserved
            for address in addresses
        ):
            raise PermissionError("private or local network targets are blocked")

    def get_text(self, url: str) -> str:
        self._validate_url(url)
        request = Request(url, headers={"User-Agent": "JARVIS-Enterprise/0.1"})
        with build_opener(_NoRedirectHandler()).open(request, timeout=self.timeout) as response:
            data = response.read(self.max_bytes + 1)
        if len(data) > self.max_bytes:
            raise ValueError("response exceeds the configured size limit")
        return data.decode("utf-8", errors="replace")

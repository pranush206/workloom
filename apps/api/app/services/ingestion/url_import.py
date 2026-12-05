"""Fetches a public web page for ingestion as a document — WorkLoom's "one document source"
integration (product spec section 13). Treated as a real external-network call, so it gets the same
SSRF defenses any server-side URL fetcher needs: scheme allowlist, DNS-resolved IP range checks
(not just a hostname string check, which DNS rebinding defeats), capped redirects re-validated at
each hop, and a response-size cap.
"""

import ipaddress
import socket
from urllib.parse import urlparse

import httpx

from app.services.ingestion.parsers import MAX_FILE_SIZE_BYTES

MAX_REDIRECTS = 3
FETCH_TIMEOUT_SECONDS = 15.0


class UrlImportError(Exception):
    pass


def _is_blocked_ip(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return True
    return ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified


def _assert_public_host(hostname: str) -> None:
    try:
        infos = socket.getaddrinfo(hostname, None)
    except socket.gaierror as exc:
        raise UrlImportError(f"Could not resolve host '{hostname}': {exc}") from exc

    if not infos:
        raise UrlImportError(f"Could not resolve host '{hostname}'.")

    for info in infos:
        ip_str = info[4][0]
        if _is_blocked_ip(ip_str):
            raise UrlImportError("This URL resolves to a private or internal address and cannot be imported.")


def _validate_url(url: str) -> urlparse:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise UrlImportError("Only http:// and https:// URLs can be imported.")
    if not parsed.hostname:
        raise UrlImportError("That doesn't look like a valid URL.")
    _assert_public_host(parsed.hostname)
    return parsed


async def fetch_url(url: str) -> tuple[bytes, str, str]:
    """Returns (content_bytes, content_type, final_url). Raises UrlImportError on any failure,
    including an attempt to reach a private/internal address at any hop of a redirect chain."""
    current_url = url
    _validate_url(current_url)

    async with httpx.AsyncClient(timeout=FETCH_TIMEOUT_SECONDS, follow_redirects=False) as client:
        for _ in range(MAX_REDIRECTS + 1):
            try:
                async with client.stream("GET", current_url, headers={"User-Agent": "WorkLoom-DocumentImport/1.0"}) as response:
                    if response.is_redirect:
                        next_url = response.headers.get("location")
                        if not next_url:
                            raise UrlImportError("Server returned a redirect with no location.")
                        current_url = httpx.URL(current_url).join(next_url).human_repr()
                        _validate_url(current_url)
                        continue

                    if response.status_code != 200:
                        raise UrlImportError(f"The page returned HTTP {response.status_code}.")

                    content_type = response.headers.get("content-type", "text/html").split(";")[0].strip()
                    chunks = []
                    total = 0
                    async for chunk in response.aiter_bytes():
                        total += len(chunk)
                        if total > MAX_FILE_SIZE_BYTES:
                            raise UrlImportError(f"The page exceeds the {MAX_FILE_SIZE_BYTES // (1024 * 1024)} MB import limit.")
                        chunks.append(chunk)
                    return b"".join(chunks), content_type, current_url
            except httpx.HTTPError as exc:
                raise UrlImportError(f"Could not fetch the URL: {exc}") from exc

    raise UrlImportError("Too many redirects.")

"""One guarded way for the server to fetch a URL a User typed (ADR 0004, ticket 09).

Refuses private, loopback, link-local and other non-public addresses, also
after redirects, and connects to the address it checked (no DNS rebinding).
Enforces a timeout and a response size cap.
"""

import http.client
import ipaddress
import re
import socket
import ssl
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit

USER_AGENT = "Mozilla/5.0 (compatible; Doger/1.0; self-hosted gear tracker)"
MAX_REDIRECTS = 5


class FetchError(Exception):
    """The URL could not be fetched safely; the message is shown to the User."""


@dataclass
class Fetched:
    url: str
    content_type: str
    body: bytes
    filename: str = ""  # from Content-Disposition, if any


def is_public_ip(ip):
    addr = ipaddress.ip_address(ip)
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped:
        addr = addr.ipv4_mapped
    return addr.is_global and not addr.is_multicast


def _resolve(host, port):
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise FetchError(f"Could not find {host}.") from exc
    ips = list(dict.fromkeys(info[4][0] for info in infos))
    if not ips or not all(is_public_ip(ip) for ip in ips):
        raise FetchError(f"{host} is not a public internet address.")
    return ips[0]


class _PinnedHTTPConnection(http.client.HTTPConnection):
    def __init__(self, host, port, ip, timeout):
        super().__init__(host, port, timeout=timeout)
        self._ip = ip

    def connect(self):
        self.sock = socket.create_connection((self._ip, self.port), self.timeout)


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, host, port, ip, timeout):
        super().__init__(host, port, timeout=timeout, context=ssl.create_default_context())
        self._ip = ip

    def connect(self):
        sock = socket.create_connection((self._ip, self.port), self.timeout)
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)


def fetch(url, *, max_bytes, timeout=8, accept="*/*"):
    for _ in range(MAX_REDIRECTS + 1):
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https") or not parts.hostname:
            raise FetchError("Only http:// and https:// addresses can be fetched.")
        if parts.username or parts.password:
            raise FetchError("Addresses with a user name or password are not fetched.")
        port = parts.port or (443 if parts.scheme == "https" else 80)
        ip = _resolve(parts.hostname, port)
        conn_cls = _PinnedHTTPSConnection if parts.scheme == "https" else _PinnedHTTPConnection
        conn = conn_cls(parts.hostname, port, ip, timeout)
        path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        try:
            conn.request("GET", path, headers={
                "User-Agent": USER_AGENT, "Accept": accept, "Accept-Encoding": "identity",
            })
            response = conn.getresponse()
            if response.status in (301, 302, 303, 307, 308) and response.getheader("Location"):
                url = urljoin(url, response.getheader("Location"))
                continue
            if response.status in (401, 403, 429):
                site = (parts.hostname or "").removeprefix("www.")
                raise FetchError(f"{site} refuses automatic requests (it answered {response.status}), "
                                 "so Doger can't read this page. Fill in the details by hand.")
            if response.status != 200:
                raise FetchError(f"The site answered {response.status}.")
            length = response.getheader("Content-Length")
            if length and length.isdigit() and int(length) > max_bytes:
                raise FetchError("The page is too large to read.")
            body = response.read(max_bytes + 1)
            if len(body) > max_bytes:
                raise FetchError("The page is too large to read.")
            disposition = response.getheader("Content-Disposition") or ""
            match = re.search(r'filename="?([^";]+)"?', disposition)
            return Fetched(url, (response.getheader("Content-Type") or "").split(";")[0].strip().lower(), body,
                           match.group(1).strip() if match else "")
        except (OSError, http.client.HTTPException) as exc:
            raise FetchError("The site could not be reached.") from exc
        finally:
            conn.close()
    raise FetchError("Too many redirects.")

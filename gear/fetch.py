"""One guarded way for the server to fetch a URL a User typed (ticket 09).

Refuses private, loopback, link-local and other non-public addresses, also
after redirects, and connects to the address it checked (no DNS rebinding).
Enforces a time limit on the whole fetch and a response size cap.
"""

import http.client
import ipaddress
import re
import socket
import ssl
import threading
import time
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit

from doger.params import int_param

USER_AGENT = "Mozilla/5.0 (compatible; Doger/1.0; self-hosted gear tracker)"
MAX_REDIRECTS = 5
# Seconds for the whole fetch, redirects included. The socket timeout alone only limits each read,
# so a site sending one byte at a time could otherwise hold a server thread for hours.
TOTAL_TIMEOUT = 20

# NAT64 (RFC 6052): a gateway forwards these to the IPv4 address in their last 32 bits.
_NAT64 = ipaddress.ip_network("64:ff9b::/96")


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
    if isinstance(addr, ipaddress.IPv6Address):
        if addr.ipv4_mapped:
            addr = addr.ipv4_mapped
        elif addr in _NAT64:
            addr = ipaddress.IPv4Address(int(addr) & 0xFFFF_FFFF)
    return addr.is_global and not addr.is_multicast


def _resolve(host, port):
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError) as exc:  # UnicodeError: a name part longer than DNS allows
        raise FetchError(f"Could not find {host}.") from exc
    ips = list(dict.fromkeys(info[4][0] for info in infos))
    if not ips or not all(is_public_ip(ip) for ip in ips):
        raise FetchError(f"{host} is not a public internet address.")
    return ips[0]


class _Cuttable:
    """A connection the deadline timer can cut from its own thread, ending any read in progress."""

    cut_off = False
    _live = None

    def cut(self):
        self.cut_off = True
        if self._live is not None:
            try:
                # The plain socket's shutdown, also for TLS: it wakes up a blocked read at once.
                socket.socket.shutdown(self._live, socket.SHUT_RDWR)
            except OSError:
                pass

    def _connected(self, sock):
        self._live = sock
        if self.cut_off:  # the deadline passed while connecting
            self.cut()
        return sock


class _PinnedHTTPConnection(_Cuttable, http.client.HTTPConnection):
    def __init__(self, host, port, ip, timeout):
        super().__init__(host, port, timeout=timeout)
        self._ip = ip

    def connect(self):
        self.sock = self._connected(socket.create_connection((self._ip, self.port), self.timeout))


class _PinnedHTTPSConnection(_Cuttable, http.client.HTTPSConnection):
    def __init__(self, host, port, ip, timeout):
        super().__init__(host, port, timeout=timeout, context=ssl.create_default_context())
        self._ip = ip

    def connect(self):
        sock = socket.create_connection((self._ip, self.port), self.timeout)
        tls = self._context.wrap_socket(sock, server_hostname=self.host, do_handshake_on_connect=False)
        self.sock = self._connected(tls)
        tls.do_handshake()


def fetch(url, *, max_bytes, timeout=8, total_timeout=TOTAL_TIMEOUT, accept="*/*"):
    give_up = time.monotonic() + total_timeout
    for _ in range(MAX_REDIRECTS + 1):
        try:
            parts = urlsplit(url)
            port = parts.port
        except ValueError as exc:  # e.g. a port out of range, an unclosed [IPv6 address
            raise FetchError("This is not a valid web address.") from exc
        if parts.scheme not in ("http", "https") or not parts.hostname:
            raise FetchError("Only http:// and https:// addresses can be fetched.")
        if parts.username or parts.password:
            raise FetchError("Addresses with a user name or password are not fetched.")
        port = port or (443 if parts.scheme == "https" else 80)
        ip = _resolve(parts.hostname, port)
        remaining = give_up - time.monotonic()
        if remaining <= 0:
            raise FetchError("The site took too long to answer.")
        conn_cls = _PinnedHTTPSConnection if parts.scheme == "https" else _PinnedHTTPConnection
        conn = conn_cls(parts.hostname, port, ip, min(timeout, remaining))
        deadline = threading.Timer(remaining, conn.cut)
        deadline.daemon = True
        deadline.start()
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
            length = int_param(response.getheader("Content-Length"))
            if length is not None and length > max_bytes:
                raise FetchError("The page is too large to read.")
            body = response.read(max_bytes + 1)
            if conn.cut_off:  # what was read is cut short
                raise FetchError("The site took too long to answer.")
            if len(body) > max_bytes:
                raise FetchError("The page is too large to read.")
            disposition = response.getheader("Content-Disposition") or ""
            match = re.search(r'filename="?([^";]+)"?', disposition)
            return Fetched(url, (response.getheader("Content-Type") or "").split(";")[0].strip().lower(), body,
                           match.group(1).strip() if match else "")
        except (OSError, http.client.HTTPException) as exc:
            if conn.cut_off:
                raise FetchError("The site took too long to answer.") from exc
            raise FetchError("The site could not be reached.") from exc
        finally:
            deadline.cancel()
            conn.close()
    raise FetchError("Too many redirects.")

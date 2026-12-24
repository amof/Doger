"""One guarded way for the server to fetch a URL a User typed (ticket 09).

Refuses private, loopback, link-local and other non-public addresses, also
after redirects, and connects to the address it checked (no DNS rebinding).
Enforces a time limit on the whole fetch, name lookups included, and a response
size cap, and runs only a few fetches at once.
"""

import contextlib
import http.client
import ipaddress
import re
import socket
import ssl
import string
import threading
import time
from dataclasses import dataclass
from urllib.parse import quote, urljoin, urlsplit

from django.utils.translation import gettext as _

from doger.params import int_param

USER_AGENT = "Mozilla/5.0 (compatible; Doger/1.0; self-hosted gear tracker)"
MAX_REDIRECTS = 5
# Seconds for the whole fetch, redirects and name lookups included. The socket timeout alone only limits
# each read, so a site sending one byte at a time could otherwise hold a server thread for hours.
TOTAL_TIMEOUT = 20
# Fetches running at once in one server process. gunicorn gives each process 4 threads (Dockerfile), so
# Users fetching slow sites can never take all of them; a fetch past the limit is refused at once.
FETCHES_AT_ONCE = 2
_slots = threading.BoundedSemaphore(FETCHES_AT_ONCE)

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
    charset: str = ""  # from Content-Type, if any: the encoding of a text body


def is_public_ip(ip):
    addr = ipaddress.ip_address(ip)
    if isinstance(addr, ipaddress.IPv6Address):
        if addr.ipv4_mapped:
            addr = addr.ipv4_mapped
        elif addr in _NAT64:
            addr = ipaddress.IPv4Address(int(addr) & 0xFFFF_FFFF)
    return addr.is_global and not addr.is_multicast


def _lookup(host, port, give_up):
    """getaddrinfo, given up on at the deadline: it cannot be interrupted, so it runs in its own thread."""
    found = {}

    def run():
        try:
            found["infos"] = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        except Exception as exc:  # handed to the waiting thread
            found["error"] = exc

    thread = threading.Thread(target=run, name="doger-lookup", daemon=True)
    thread.start()
    thread.join(max(give_up - time.monotonic(), 0))
    if thread.is_alive():  # left to finish on its own; the system resolver's own timeout ends it
        raise FetchError(_("The site took too long to answer."))
    if "error" in found:
        raise found["error"]
    return found["infos"]


def _resolve(host, port, give_up):
    try:
        infos = _lookup(host, port, give_up)
    except (socket.gaierror, UnicodeError) as exc:  # UnicodeError: a name part longer than DNS allows
        raise FetchError(_("Could not find %(host)s.") % {"host": host}) from exc
    ips = list(dict.fromkeys(info[4][0] for info in infos))
    if not ips or not all(is_public_ip(ip) for ip in ips):
        raise FetchError(_("%(host)s is not a public internet address.") % {"host": host})
    return ips[0]


class _Cuttable:
    """A connection the deadline timer can cut from its own thread, ending any read in progress."""

    cut_off = False
    _live = None

    def cut(self):
        self.cut_off = True
        if self._live is not None:
            # The plain socket's shutdown, also for TLS: it wakes up a blocked read at once.
            with contextlib.suppress(OSError):
                socket.socket.shutdown(self._live, socket.SHUT_RDWR)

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


def fetch(url, *, max_bytes, timeout=8, total_timeout=TOTAL_TIMEOUT, deadline=None, accept="*/*"):
    """Fetch url within total_timeout seconds, or by deadline (a time.monotonic() time) to share one limit."""
    give_up = deadline if deadline is not None else time.monotonic() + total_timeout
    if not _slots.acquire(blocking=False):
        raise FetchError(_("Doger is busy fetching other pages; try again in a moment."))
    try:
        return _fetch(url, max_bytes, timeout, give_up, accept)
    finally:
        _slots.release()


def _ascii(address):
    """An address as it is sent: é becomes %C3%A9, a space %20. What is written so already stays."""
    return quote(address, safe=string.punctuation)


def _fetch(url, max_bytes, timeout, give_up, accept):
    for _redirect in range(MAX_REDIRECTS + 1):
        try:
            parts = urlsplit(url)
            port = parts.port
        except ValueError as exc:  # e.g. a port out of range, an unclosed [IPv6 address
            raise FetchError(_("This is not a valid web address.")) from exc
        if parts.scheme not in ("http", "https") or not parts.hostname:
            raise FetchError(_("Only http:// and https:// addresses can be fetched."))
        if parts.username or parts.password:
            raise FetchError(_("Addresses with a user name or password are not fetched."))
        port = port or (443 if parts.scheme == "https" else 80)
        if give_up <= time.monotonic():
            raise FetchError(_("The site took too long to answer."))
        ip = _resolve(parts.hostname, port, give_up)
        remaining = give_up - time.monotonic()
        if remaining <= 0:
            raise FetchError(_("The site took too long to answer."))
        conn_cls = _PinnedHTTPSConnection if parts.scheme == "https" else _PinnedHTTPConnection
        conn = conn_cls(parts.hostname, port, ip, min(timeout, remaining))
        deadline = threading.Timer(remaining, conn.cut)
        deadline.daemon = True
        deadline.start()
        path = _ascii((parts.path or "/") + (f"?{parts.query}" if parts.query else ""))
        try:
            conn.request("GET", path, headers={
                "User-Agent": USER_AGENT, "Accept": accept, "Accept-Encoding": "identity",
            })
            response = conn.getresponse()
            if response.status in (301, 302, 303, 307, 308) and response.getheader("Location"):
                # http.client reads headers as Latin-1: back to the bytes the site sent, UTF-8 most of the time.
                url = urljoin(url, _ascii(response.getheader("Location").encode("latin-1")))
                continue
            if response.status in (401, 403, 429):
                site = (parts.hostname or "").removeprefix("www.")
                raise FetchError(_("%(site)s refuses automatic requests (it answered %(status)s), so Doger can't read "
                                   "this page. Fill in the details by hand.") % {"site": site, "status": response.status})
            if response.status != 200:
                raise FetchError(_("The site answered %(status)s.") % {"status": response.status})
            length = int_param(response.getheader("Content-Length"))
            if length is not None and length > max_bytes:
                raise FetchError(_("The page is too large to read."))
            body = response.read(max_bytes + 1)
            if conn.cut_off:  # what was read is cut short
                raise FetchError(_("The site took too long to answer."))
            if len(body) > max_bytes:
                raise FetchError(_("The page is too large to read."))
            disposition = response.getheader("Content-Disposition") or ""
            match = re.search(r'filename="?([^";]+)"?', disposition)
            content_type = response.getheader("Content-Type") or ""
            charset = re.search(r'charset\s*=\s*"?([^";\s]+)', content_type, re.I)
            return Fetched(url, content_type.split(";")[0].strip().lower(), body,
                           match.group(1).strip() if match else "", charset.group(1).lower() if charset else "")
        except (OSError, http.client.HTTPException) as exc:
            if conn.cut_off:
                raise FetchError(_("The site took too long to answer.")) from exc
            raise FetchError(_("The site could not be reached.")) from exc
        finally:
            deadline.cancel()
            conn.close()
    raise FetchError(_("Too many redirects."))

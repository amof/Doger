"""Ticket 09: the guarded fetcher."""

import http.server
import threading

import pytest

from doger import fetch as f


@pytest.mark.parametrize("ip, public", [
    ("8.8.8.8", True), ("2606:4700:4700::1111", True),
    ("127.0.0.1", False), ("10.1.2.3", False), ("192.168.1.10", False), ("172.16.0.5", False),
    ("169.254.169.254", False), ("100.64.0.1", False), ("0.0.0.0", False), ("::1", False),
    ("fd00::1", False), ("fe80::1", False), ("224.0.0.1", False), ("::ffff:127.0.0.1", False),
    # NAT64: judged by the IPv4 address a gateway would forward to.
    ("64:ff9b::7f00:1", False), ("64:ff9b::a00:1", False), ("64:ff9b::808:808", True),
])
def test_only_public_addresses_count_as_public(ip, public):
    assert f.is_public_ip(ip) is public


@pytest.mark.parametrize("url", [
    "http://127.0.0.1/", "http://localhost:8000/admin/", "http://10.0.0.1/", "http://169.254.169.254/latest/meta-data/",
    "http://[::1]/", "file:///etc/passwd", "ftp://example.org/x", "http://user:pw@example.org/", "not a url",
    # Malformed: a port out of range, an unclosed IPv6 address, a name part longer than DNS allows.
    "http://example.org:99999/", "http://[::1/", "http://" + "a" * 100 + ".org/",
])
def test_refuses_internal_and_non_http_addresses(url):
    with pytest.raises(f.FetchError):
        f.fetch(url, max_bytes=1000)


class _Handler(http.server.BaseHTTPRequestHandler):
    routes = {}

    def do_GET(self):
        status, headers, body = self.routes.get(self.path, (404, {}, b"no"))
        self.send_response(status)
        for k, v in headers.items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@pytest.fixture
def site(monkeypatch):
    """A local web server; only its address is treated as public."""
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    monkeypatch.setattr(f, "is_public_ip", lambda ip: ip == "127.0.0.1")
    base = f"http://127.0.0.1:{server.server_address[1]}"
    _Handler.routes = {}
    yield base, _Handler.routes
    server.shutdown()


def test_fetches_a_page(site):
    base, routes = site
    routes["/tent"] = (200, {"Content-Type": "text/html; charset=utf-8"}, b"<title>Tent</title>")

    got = f.fetch(base + "/tent", max_bytes=1000)

    assert got.body == b"<title>Tent</title>"
    assert got.content_type == "text/html"


def test_follows_redirects_on_public_addresses(site):
    base, routes = site
    routes["/old"] = (301, {"Location": "/new"}, b"")
    routes["/new"] = (200, {"Content-Type": "text/html"}, b"ok")

    got = f.fetch(base + "/old", max_bytes=1000)

    assert got.url == base + "/new" and got.body == b"ok"


@pytest.mark.parametrize("typed, asked", [
    ("/réchaud?goût=thé vert", "/r%C3%A9chaud?go%C3%BBt=th%C3%A9%20vert"),
    ("/r%C3%A9chaud?a=1&b=%20", "/r%C3%A9chaud?a=1&b=%20"),  # written so already: as it is
])
def test_an_address_with_accents_is_asked_for_as_a_browser_does(site, typed, asked):
    base, routes = site
    routes[asked] = (200, {"Content-Type": "text/html"}, b"ok")

    assert f.fetch(base + typed, max_bytes=1000).body == b"ok"


def test_follows_a_redirect_to_an_address_with_accents(site):
    base, routes = site
    # Sent as UTF-8, as many sites do; the server above writes its headers in Latin-1.
    routes["/old"] = (301, {"Location": "/réchaud".encode().decode("latin-1")}, b"")
    routes["/r%C3%A9chaud"] = (200, {"Content-Type": "text/html"}, b"ok")

    assert f.fetch(base + "/old", max_bytes=1000).body == b"ok"


def test_refuses_a_redirect_to_an_internal_address(site):
    base, routes = site
    routes["/sneaky"] = (302, {"Location": "http://10.0.0.1/admin"}, b"")

    with pytest.raises(f.FetchError, match="not a public"):
        f.fetch(base + "/sneaky", max_bytes=1000)


def test_stops_after_too_many_redirects(site):
    base, routes = site
    routes["/loop"] = (302, {"Location": "/loop"}, b"")

    with pytest.raises(f.FetchError, match="redirects"):
        f.fetch(base + "/loop", max_bytes=1000)


def test_refuses_responses_over_the_size_cap(site):
    base, routes = site
    routes["/big"] = (200, {"Content-Type": "text/html"}, b"x" * 5000)

    with pytest.raises(f.FetchError, match="too large"):
        f.fetch(base + "/big", max_bytes=1000)


def test_a_slow_name_lookup_is_given_up_on_in_time(monkeypatch):
    import time

    release = threading.Event()
    def lookup(*args, **kwargs):
        release.wait(5)
        return []

    monkeypatch.setattr(f.socket, "getaddrinfo", lookup)
    started = time.monotonic()
    try:
        with pytest.raises(f.FetchError, match="too long"):
            f.fetch("http://slow-dns.example/", max_bytes=1000, total_timeout=0.3)
        assert time.monotonic() - started < 1.5
    finally:
        release.set()


def test_a_deadline_already_past_fetches_nothing(monkeypatch):
    import time

    def lookup(*args, **kwargs):
        raise AssertionError("looked up a name after the deadline")

    monkeypatch.setattr(f.socket, "getaddrinfo", lookup)

    with pytest.raises(f.FetchError, match="too long"):
        f.fetch("http://x.example/", max_bytes=1000, deadline=time.monotonic() - 1)


def test_only_a_few_fetches_run_at_once(site):
    base, routes = site
    routes["/tent"] = (200, {"Content-Type": "text/html"}, b"ok")
    held = [f._slots.acquire(blocking=False) for _ in range(f.FETCHES_AT_ONCE)]
    try:
        assert all(held)
        with pytest.raises(f.FetchError, match="try again in a moment"):
            f.fetch(base + "/tent", max_bytes=1000)
    finally:
        for _ in held:
            f._slots.release()


def test_each_fetch_gives_its_slot_back(site):
    base, routes = site
    routes["/tent"] = (200, {"Content-Type": "text/html"}, b"ok")

    for _ in range(f.FETCHES_AT_ONCE + 1):
        assert f.fetch(base + "/tent", max_bytes=1000).body == b"ok"
        with pytest.raises(f.FetchError, match="404"):
            f.fetch(base + "/missing", max_bytes=1000)


def test_reports_error_statuses(site):
    base, _ = site

    with pytest.raises(f.FetchError, match="404"):
        f.fetch(base + "/missing", max_bytes=1000)


@pytest.mark.parametrize("status", [401, 403, 429])
def test_sites_that_refuse_automatic_requests_get_a_clear_message(site, status):
    base, routes = site
    routes["/shop"] = (status, {"Content-Type": "text/html"}, b"blocked")

    with pytest.raises(f.FetchError, match="refuses automatic requests") as exc:
        f.fetch(base + "/shop", max_bytes=1000)
    assert "Fill in the details by hand" in str(exc.value)



@pytest.fixture
def raw_site(monkeypatch):
    """A local server that sends exactly the bytes a test gives it, then, if asked, one more byte at a time forever."""
    import socket
    import time

    listener = socket.create_server(("127.0.0.1", 0))
    listener.settimeout(0.2)
    monkeypatch.setattr(f, "is_public_ip", lambda ip: ip == "127.0.0.1")
    stop = threading.Event()
    answer = {"head": b"", "drip": b""}

    def serve():
        while not stop.is_set():
            try:
                conn, _ = listener.accept()
            except TimeoutError:
                continue
            with conn:
                try:
                    conn.recv(4096)
                    conn.sendall(answer["head"])
                    while answer["drip"] and not stop.is_set():
                        conn.sendall(answer["drip"])
                        time.sleep(0.05)
                except OSError:
                    pass

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{listener.getsockname()[1]}/", answer
    stop.set()
    thread.join()
    listener.close()


OK_HEAD = b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nConnection: close\r\n"


def test_an_odd_content_length_is_ignored(raw_site):
    url, answer = raw_site
    answer["head"] = OK_HEAD + "Content-Length: ²\r\n\r\nok".encode("latin-1")

    assert f.fetch(url, max_bytes=1000).body == b"ok"


@pytest.mark.parametrize("head, drip", [
    (OK_HEAD + b"X-Slow: ", b"X"),  # one never-ending header line
    (OK_HEAD + b"\r\n", b"x"),  # a never-ending body
], ids=["headers", "body"])
def test_a_site_answering_byte_by_byte_is_given_up_on_in_time(raw_site, head, drip):
    import time

    url, answer = raw_site
    answer.update(head=head, drip=drip)
    started = time.monotonic()

    with pytest.raises(f.FetchError, match="too long"):
        f.fetch(url, max_bytes=1_000_000, timeout=5, total_timeout=1)
    # Each byte comes well within the 5 s socket timeout; only the limit on the whole fetch stops it.
    assert time.monotonic() - started < 3


def test_the_charset_a_page_declares_is_kept(site):
    base, routes = site
    routes["/latin"] = (200, {"Content-Type": 'text/html; charset="ISO-8859-1"'}, b"<title>l\xe9g\xe8re</title>")
    routes["/plain"] = (200, {"Content-Type": "text/html"}, b"<title>x</title>")

    latin, plain = f.fetch(base + "/latin", max_bytes=1000), f.fetch(base + "/plain", max_bytes=1000)

    assert (latin.content_type, latin.charset) == ("text/html", "iso-8859-1")
    assert plain.charset == ""

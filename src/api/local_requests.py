"""Accept requests only from this app's own page on this computer.

Binding to 127.0.0.1 keeps other computers out, but a web page in the browser could still
try to reach the local server: directly (cross-origin) or by DNS rebinding, where a foreign
domain is pointed at 127.0.0.1 so that its Origin and Host headers match each other. Checking
that the Host is a loopback name and that the Origin is that same address blocks both.
"""
from urllib.parse import urlsplit

LOCAL_HOSTNAMES = {'127.0.0.1', 'localhost', '::1'}


def is_local_host(host_header: str) -> bool:
    try:
        return urlsplit(f'//{host_header}').hostname in LOCAL_HOSTNAMES
    except ValueError:
        return False


def is_local_page(origin_header: str | None, host_header: str, origin_required: bool = True) -> bool:
    """True if the request comes from the app's own page (same loopback origin).

    Browsers always send Origin on WebSocket handshakes and cross-origin POSTs; a missing
    Origin is allowed only when `origin_required` is False (e.g. a local command-line tool).
    """
    if not is_local_host(host_header):
        return False
    if origin_header is None:
        return not origin_required
    origin = urlsplit(origin_header)
    return origin.scheme in ('http', 'https') and origin.netloc == host_header

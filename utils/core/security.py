from urllib.parse import urlparse, urlsplit


_LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}


def is_loopback_origin(origin: str | None) -> bool:
    if not origin:
        return False

    try:
        parsed = urlparse(origin)
    except ValueError:
        return False

    if parsed.scheme not in {"http", "https"}:
        return False

    host = parsed.hostname
    if not host:
        return False

    return host.lower() in _LOOPBACK_HOSTS


def is_loopback_host(host: str | None) -> bool:
    if not host:
        return False

    if host.lower() in _LOOPBACK_HOSTS:
        return True

    try:
        hostname = urlsplit("//" + host).hostname
    except ValueError:
        return False

    return bool(hostname) and hostname.lower() in _LOOPBACK_HOSTS


def cors_headers_for_origin(origin: str | None) -> dict[str, str]:
    if not is_loopback_origin(origin):
        return {}

    return {
        "Access-Control-Allow-Origin": origin,
        "Vary": "Origin",
    }

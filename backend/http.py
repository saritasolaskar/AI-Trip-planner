"""Tiny HTTP helper (standard library only, so there is nothing extra to install)."""
import json
import socket
import urllib.error
import urllib.parse
import urllib.request

from .config import USER_AGENT


class UpstreamError(Exception):
    """An outside service failed. `status` is the HTTP status when there was one."""

    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


def request_json(url, params=None, headers=None, data=None, method=None, timeout=20):
    if params:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    hdr = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    hdr.update(headers or {})
    body = None
    if data is not None:
        if isinstance(data, (dict, list)):
            body = json.dumps(data).encode("utf-8")
            hdr.setdefault("Content-Type", "application/json")
        elif isinstance(data, str):
            body = data.encode("utf-8")
            hdr.setdefault("Content-Type", "application/x-www-form-urlencoded")
        else:
            body = data
    req = urllib.request.Request(url, data=body, headers=hdr, method=method or ("POST" if body is not None else "GET"))
    host = urllib.parse.urlparse(url).netloc
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:400]
        raise UpstreamError(f"{host} returned HTTP {e.code}: {detail}", e.code)
    except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError) as e:
        raise UpstreamError(f"Could not reach {host}: {getattr(e, 'reason', e)}")
    try:
        return json.loads(raw)
    except ValueError:
        raise UpstreamError(f"{host} sent a response that is not valid JSON")

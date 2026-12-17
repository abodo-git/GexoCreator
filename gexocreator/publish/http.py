"""Tiny HTTP helper (urllib) with multipart support. Tests monkeypatch `request`."""
import json, mimetypes, os, uuid, urllib.request, urllib.error


class HttpError(RuntimeError):
    pass


class PlatformRefused(HttpError):
    """The platform answered the request and refused it.

    Typed because it decides what the person is told: a refusal means nothing was posted, so a pack is the
    honest outcome. Any other failure means the app cannot tell whether the post landed, and that reads
    "uncertain" instead."""


class AuthError(PlatformRefused):
    """The platform refused the credentials (401/403).

    Typed, because the decision that hangs on it is money: a refusal means nothing was posted and a pack is the
    honest outcome, while any other failure means the app cannot tell. That decision used to be a regex over the
    message, which is the catch-all wearing a different coat."""

    def __init__(self, message, code=None):
        super().__init__(message)
        self.code = code


def request(method, url, headers=None, data=None, timeout=300):
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read()
            return r.status, (json.loads(body) if body[:1] in (b"{", b"[") else body.decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        cls = AuthError if e.code in (401, 403) else HttpError
        raise cls(f"HTTP {e.code}: {e.read()[:300].decode('utf-8', 'replace')}", code=e.code)
    except urllib.error.URLError as e:
        raise HttpError(f"network: {e.reason}")


def multipart(fields: dict, file_field: str, file_path: str):
    b = uuid.uuid4().hex
    out = bytearray()
    for k, v in fields.items():
        out += f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
    ct = mimetypes.guess_type(file_path)[0] or "application/octet-stream"
    out += (f'--{b}\r\nContent-Disposition: form-data; name="{file_field}"; filename="{os.path.basename(file_path)}"\r\n'
            f"Content-Type: {ct}\r\n\r\n").encode()
    with open(file_path, "rb") as f:
        out += f.read()
    out += f"\r\n--{b}--\r\n".encode()
    return bytes(out), {"Content-Type": f"multipart/form-data; boundary={b}"}


def request_with_headers(method, url, headers=None, data=None, timeout=300):
    """Returns (status, Location header). Used by resumable upload init."""
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.headers.get("Location", "")
    except urllib.error.HTTPError as e:
        cls = AuthError if e.code in (401, 403) else HttpError
        raise cls(f"HTTP {e.code}: {e.read()[:300].decode('utf-8', 'replace')}", code=e.code)
    except urllib.error.URLError as e:
        raise HttpError(f"network: {e.reason}")

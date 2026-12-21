"""Pure-stdlib HTTP client and opaque-box response helpers for 漫港 MangaHK E2E tests."""

from __future__ import annotations

import http.cookiejar
import io
import json
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any, Mapping, Optional


@dataclass
class ApiResponse:
    """Normalized HTTP response returned by ApiClient."""

    status_code: int
    headers: dict[str, str]
    content: bytes
    url: str
    raw_headers: list[tuple[str, str]]

    @property
    def text(self) -> str:
        return self.content.decode("utf-8", errors="replace")

    def json(self) -> Any:
        if not self.content:
            return None
        try:
            return json.loads(self.content.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None

    def header(self, name: str, default: Optional[str] = None) -> Optional[str]:
        target = name.lower()
        for k, v in self.headers.items():
            if k.lower() == target:
                return v
        return default

    def headers_all(self, name: str) -> list[str]:
        target = name.lower()
        return [v for k, v in self.raw_headers if k.lower() == target]


class ApiClient:
    """Isolated HTTP client supporting bearer, cookie, and unauthenticated modes."""

    def __init__(
        self,
        base_url: str,
        *,
        auth_mode: str = "bearer",
        timeout: float = 15.0,
    ) -> None:
        if auth_mode not in {"bearer", "cookie", "none"}:
            raise ValueError(f"Unsupported auth_mode: {auth_mode!r}")
        self.base_url = base_url.rstrip("/")
        self.auth_mode = auth_mode
        self.timeout = float(timeout)
        self.bearer_token: Optional[str] = None
        self.cookie_jar = http.cookiejar.CookieJar()
        self._rebuild_opener()

    def _rebuild_opener(self) -> None:
        if self.auth_mode == "cookie":
            self._opener = urllib.request.build_opener(
                urllib.request.HTTPCookieProcessor(self.cookie_jar)
            )
        else:
            self._opener = urllib.request.build_opener()

    def set_bearer(self, token: Optional[str]) -> None:
        self.bearer_token = token

    def clear_auth(self) -> None:
        self.bearer_token = None
        self.cookie_jar.clear()

    def clone(self, *, auth_mode: Optional[str] = None) -> "ApiClient":
        target_mode = auth_mode or self.auth_mode
        cloned = ApiClient(self.base_url, auth_mode=target_mode, timeout=self.timeout)
        if target_mode == "bearer" and self.bearer_token:
            cloned.set_bearer(self.bearer_token)
        if target_mode == "cookie":
            for cookie in self.cookie_jar:
                cloned.cookie_jar.set_cookie(cookie)
        return cloned

    def _build_url(self, path: str, params: Optional[Mapping[str, Any]] = None) -> str:
        url = resolve_url(self.base_url, path)
        if not params:
            return url
        parsed = urllib.parse.urlsplit(url)
        existing = urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
        for k, v in params.items():
            if v is None:
                continue
            existing.append((str(k), str(v)))
        new_query = urllib.parse.urlencode(existing)
        return urllib.parse.urlunsplit(
            (parsed.scheme, parsed.netloc, parsed.path, new_query, parsed.fragment)
        )

    def request(
        self,
        method: str,
        path: str,
        *,
        params: Optional[Mapping[str, Any]] = None,
        json_body: Any = None,
        data: Optional[bytes | str] = None,
        headers: Optional[Mapping[str, str]] = None,
        timeout: Optional[float] = None,
    ) -> ApiResponse:
        url = self._build_url(path, params=params)
        req_headers: dict[str, str] = {"Accept": "application/json, */*"}
        if headers:
            req_headers.update(headers)

        if self.auth_mode == "bearer" and self.bearer_token:
            if not any(k.lower() == "authorization" for k in req_headers):
                req_headers["Authorization"] = f"Bearer {self.bearer_token}"

        body_bytes: Optional[bytes] = None
        if json_body is not None:
            body_bytes = json.dumps(json_body).encode("utf-8")
            if not any(k.lower() == "content-type" for k in req_headers):
                req_headers["Content-Type"] = "application/json"
        elif data is not None:
            body_bytes = data.encode("utf-8") if isinstance(data, str) else bytes(data)

        req = urllib.request.Request(
            url,
            data=body_bytes,
            headers=req_headers,
            method=method.upper(),
        )
        req_timeout = self.timeout if timeout is None else float(timeout)
        try:
            with self._opener.open(req, timeout=req_timeout) as resp:
                status = getattr(resp, "status", resp.getcode())
                raw_hdrs = list(resp.headers.items())
                hdr_dict = {k: v for k, v in raw_hdrs}
                content = resp.read()
                final_url = resp.geturl()
                return ApiResponse(
                    status_code=int(status),
                    headers=hdr_dict,
                    content=content,
                    url=final_url,
                    raw_headers=raw_hdrs,
                )
        except urllib.error.HTTPError as exc:
            raw_hdrs = list(exc.headers.items()) if exc.headers else []
            hdr_dict = {k: v for k, v in raw_hdrs}
            content = exc.read() if exc.fp is not None else b""
            return ApiResponse(
                status_code=int(exc.code),
                headers=hdr_dict,
                content=content,
                url=exc.geturl() or url,
                raw_headers=raw_hdrs,
            )

    def get(
        self,
        path: str,
        *,
        params: Optional[Mapping[str, Any]] = None,
        headers: Optional[Mapping[str, str]] = None,
        timeout: Optional[float] = None,
    ) -> ApiResponse:
        return self.request("GET", path, params=params, headers=headers, timeout=timeout)

    def post(
        self,
        path: str,
        *,
        json_body: Any = None,
        data: Optional[bytes | str] = None,
        params: Optional[Mapping[str, Any]] = None,
        headers: Optional[Mapping[str, str]] = None,
        timeout: Optional[float] = None,
    ) -> ApiResponse:
        return self.request(
            "POST",
            path,
            params=params,
            json_body=json_body,
            data=data,
            headers=headers,
            timeout=timeout,
        )

    def put(
        self,
        path: str,
        *,
        json_body: Any = None,
        data: Optional[bytes | str] = None,
        params: Optional[Mapping[str, Any]] = None,
        headers: Optional[Mapping[str, str]] = None,
        timeout: Optional[float] = None,
    ) -> ApiResponse:
        return self.request(
            "PUT",
            path,
            params=params,
            json_body=json_body,
            data=data,
            headers=headers,
            timeout=timeout,
        )

    def delete(
        self,
        path: str,
        *,
        params: Optional[Mapping[str, Any]] = None,
        headers: Optional[Mapping[str, str]] = None,
        timeout: Optional[float] = None,
    ) -> ApiResponse:
        return self.request("DELETE", path, params=params, headers=headers, timeout=timeout)


def resolve_url(base_url: str, path: str) -> str:
    """Resolve a relative or absolute path against `base_url`."""
    if path.startswith("http://") or path.startswith("https://"):
        return path
    base = base_url.rstrip("/")
    if not path.startswith("/"):
        path = "/" + path
    return base + path


def extract_list(data: Any, *keys: str) -> list[Any]:
    """Extract a list from a JSON payload that may be a bare list or wrapped dict."""
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in keys:
            val = data.get(key)
            if isinstance(val, list):
                return val
    return []


def extract_field(obj: Any, *keys: str, default: Any = None) -> Any:
    """Return the first present non-None field matching any alias in `keys`."""
    if not isinstance(obj, Mapping):
        return default
    for key in keys:
        if key in obj and obj[key] is not None:
            return obj[key]
    return default


def extract_error_text(resp: ApiResponse) -> str:
    """Extract a normalized human/code error string from an error ApiResponse."""
    payload = resp.json()
    if isinstance(payload, dict):
        parts: list[str] = []
        for key in ("code", "error_code", "error", "detail", "message", "msg"):
            val = payload.get(key)
            if val is not None:
                if isinstance(val, (dict, list)):
                    parts.append(json.dumps(val, ensure_ascii=False))
                else:
                    parts.append(str(val))
        if parts:
            return " | ".join(parts)
        return json.dumps(payload, ensure_ascii=False)
    return resp.text


def assert_valid_image(resp: ApiResponse) -> dict[str, Any]:
    """Validate that `resp` contains a valid PNG, WEBP, or JPEG image."""
    if resp.status_code != 200:
        raise AssertionError(
            f"Expected 200 image response, got {resp.status_code}: {extract_error_text(resp)}"
        )
    ctype = (resp.header("Content-Type") or "").lower()
    if not ctype.startswith("image/"):
        raise AssertionError(f"Expected image/* Content-Type, got {ctype!r}")
    data = resp.content
    if not data or len(data) < 16:
        raise AssertionError(f"Image payload is empty or too small ({len(data)} bytes)")

    fmt = None
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        fmt = "PNG"
    elif data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        fmt = "WEBP"
    elif data.startswith(b"\xff\xd8\xff"):
        fmt = "JPEG"
    else:
        raise AssertionError(f"Unrecognized image magic bytes: {data[:16]!r}")

    width: Optional[int] = None
    height: Optional[int] = None
    try:
        from PIL import Image  # optional runtime verification

        with Image.open(io.BytesIO(data)) as img:
            img.verify()
        with Image.open(io.BytesIO(data)) as img:
            width, height = img.size
    except ImportError:
        pass
    except Exception as exc:
        raise AssertionError(f"Image failed Pillow integrity verification: {exc}") from exc

    return {
        "format": fmt,
        "content_type": ctype,
        "size_bytes": len(data),
        "width": width,
        "height": height,
    }

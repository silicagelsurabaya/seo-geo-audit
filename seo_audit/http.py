"""Klien HTTP kecil (stdlib saja) yang mencatat TTFB, header, redirect, dan ukuran body."""
from __future__ import annotations

import gzip
import http.client
import re
import ssl
import time
import zlib
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlsplit

# UA browser biasa: sebagian CDN menolak UA kosong/bot mentah.
UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

BASE_HEADERS = {
    "User-Agent": UA,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "id-ID,id;q=0.9,en;q=0.8",
    "Accept-Encoding": "gzip, deflate",
    "Connection": "close",
}

REDIRECTS = (301, 302, 303, 307, 308)


@dataclass
class Response:
    url: str
    status: int = 0
    headers: dict = field(default_factory=dict)
    body: bytes = b""
    history: list = field(default_factory=list)
    ttfb: float = 0.0      # detik: request pertama -> byte pertama respons akhir
    elapsed: float = 0.0   # detik: total termasuk body
    error: str = ""

    @property
    def ok(self) -> bool:
        return 200 <= self.status < 300

    @property
    def text(self) -> str:
        ctype = self.headers.get("content-type", "")
        m = re.search(r"charset=([\w-]+)", ctype)
        enc = (m.group(1) if m else "utf-8").lower()
        try:
            return self.body.decode(enc, errors="replace")
        except LookupError:
            return self.body.decode("utf-8", errors="replace")


def _decode(raw: bytes, encoding: str, status: int) -> bytes:
    if not raw or status in (204, 304):
        return b""
    enc = (encoding or "").lower()
    try:
        if "gzip" in enc:
            return gzip.decompress(raw)
        if "deflate" in enc:
            try:
                return zlib.decompress(raw)
            except zlib.error:
                return zlib.decompress(raw, -zlib.MAX_WBITS)
    except Exception:
        return raw
    return raw


def _request_once(url: str, timeout: float, headers: dict):
    """Satu hop GET. Mengembalikan (status, headers, body, ttfb, elapsed, error)."""
    parts = urlsplit(url)
    scheme = parts.scheme.lower()
    host = parts.hostname or ""
    path = parts.path or "/"
    if parts.query:
        path += "?" + parts.query
    if scheme not in ("http", "https") or not host:
        return 0, {}, b"", 0.0, 0.0, "URL tidak valid"

    t0 = time.perf_counter()
    conn = None
    try:
        if scheme == "https":
            conn = http.client.HTTPSConnection(
                host, parts.port or 443, timeout=timeout,
                context=ssl.create_default_context(),
            )
        else:
            conn = http.client.HTTPConnection(host, parts.port or 80, timeout=timeout)
        conn.request("GET", path, headers=headers)
        resp = conn.getresponse()
        ttfb = time.perf_counter() - t0
        raw = resp.read()
        elapsed = time.perf_counter() - t0
        hdrs = {k.lower(): v for k, v in resp.getheaders()}
        body = _decode(raw, hdrs.get("content-encoding", ""), resp.status)
        return resp.status, hdrs, body, ttfb, elapsed, ""
    except Exception as exc:  # noqa: BLE001 - semua kegagalan jaringan dilaporkan sebagai data
        now = time.perf_counter() - t0
        return 0, {}, b"", now, now, f"{type(exc).__name__}: {exc}"
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def fetch(url: str, *, timeout: float = 20, headers: dict | None = None,
          follow: bool = True, max_redirects: int = 5) -> Response:
    """GET dengan redirect manual; TTFB dihitung dari request pertama sampai byte pertama respons akhir."""
    hdrs = dict(BASE_HEADERS)
    for key, value in (headers or {}).items():
        for existing in list(hdrs):
            if existing.lower() == key.lower():
                del hdrs[existing]
        hdrs[key] = value

    current = url
    history: list = []
    base_elapsed = 0.0
    last_error = ""
    for _ in range(max_redirects + 1):
        status, rh, body, ttfb, elapsed, err = _request_once(current, timeout, hdrs)
        if err:
            last_error = err
            return Response(url=current, status=0, headers=rh, history=history,
                            ttfb=base_elapsed + ttfb, elapsed=base_elapsed + elapsed, error=err)
        loc = rh.get("location", "")
        if follow and status in REDIRECTS and loc:
            nxt = urljoin(current, loc)
            history.append({"status": status, "url": current, "location": nxt})
            base_elapsed += elapsed
            current = nxt
            continue
        return Response(url=current, status=status, headers=rh, body=body, history=history,
                        ttfb=base_elapsed + ttfb, elapsed=base_elapsed + elapsed)
    return Response(url=current, status=0, history=history, error=last_error or "terlalu banyak redirect")


def cache_hint(headers: dict) -> str:
    """Ringkasan header cache/CDN yang umum dipakai hosting Indonesia."""
    found = []
    for key in ("x-litespeed-cache", "x-hcdn-cache-status", "cf-cache-status", "x-cache", "x-proxy-cache"):
        val = headers.get(key)
        if val:
            found.append(f"{key.replace('x-', '')}={val[:20]}")
    age = headers.get("age")
    if age:
        found.append(f"age={age}")
    server = headers.get("server")
    if server:
        found.append(f"server={server[:24]}")
    return " · ".join(found)

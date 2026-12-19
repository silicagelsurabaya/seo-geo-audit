"""Permintaan audit dari form issue GitHub ("Minta audit website").

Dipakai workflow `.github/workflows/audit-request.yml`:

    python3 -m seo_audit.request /tmp/issue.md

Membaca isi issue, mengambil kolom "URL website", memeriksa centang "Konfirmasi",
memvalidasi alamatnya, lalu menulis `valid`, `url`, `host`, `slug`, `error` ke
`$GITHUB_OUTPUT`.
"""
from __future__ import annotations

import ipaddress
import os
import re
import sys
from urllib.parse import urlsplit, urlunsplit

FIELD_URL = "URL website"
FIELD_CONFIRM = "Konfirmasi"
MAX_URL_LEN = 300
_BLOCKED_SUFFIX = (".local", ".localhost", ".internal", ".home.arpa", ".lan")


def slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return slug or "situs"


def parse_body(body: str) -> dict[str, str]:
    """Pecah isi form issue menjadi {judul kolom: isi}. Heading form berbentuk '### Judul'."""
    sections: dict[str, str] = {}
    current: str | None = None
    buf: list[str] = []
    for line in (body or "").splitlines():
        m = re.match(r"^###\s+(.+?)\s*$", line)
        if m:
            if current is not None:
                sections[current] = "\n".join(buf).strip()
            current = m.group(1).strip()
            buf = []
        elif current is not None:
            buf.append(line)
    if current is not None:
        sections[current] = "\n".join(buf).strip()
    return sections


def _first_token(text: str) -> str:
    """Tarik URL (atau nama domain) dari isi kolom; tahan terhadap kalimat pengantar."""
    for line in (text or "").splitlines():
        line = line.strip()
        if not line or line.lower() in ("_no response_", "-"):
            continue
        m = re.search(r"https?://[^\s<>)\"']+", line)
        if m:
            return m.group(0).rstrip(".,;:!?")
        for token in line.split():
            token = token.strip("<>()[]\"',;")
            if "." in token:
                return token
    return ""


def extract_raw_url(body: str) -> str:
    """Ambil URL dari kolom 'URL website'; bila tak ada, URL pertama di seluruh isi."""
    sections = parse_body(body)
    raw = _first_token(sections.get(FIELD_URL, ""))
    if raw:
        return raw
    m = re.search(r"https?://[^\s<>)\"']+", body or "")
    return m.group(0).rstrip(".,;:!?") if m else ""


def is_confirmed(body: str) -> bool:
    """True bila bagian 'Konfirmasi' dari formulir memuat kotak centang yang dicentang."""
    section = parse_body(body).get(FIELD_CONFIRM, "")
    return any(re.match(r"^\s*-\s*\[[xX]\]", line) for line in section.splitlines())


def normalize_url(raw: str) -> tuple[str, str]:
    """Kembalikan (url bersih, host tanpa www). Melempar ValueError bila tidak layak diaudit."""
    value = (raw or "").strip()
    if not value:
        raise ValueError("URL website kosong.")
    if re.match(r"^[a-z][a-z0-9+.-]*:(?!//)", value, re.I):
        raise ValueError("Gunakan alamat http atau https.")
    if not re.match(r"^[a-z][a-z0-9+.-]*://", value, re.I):
        value = "https://" + value
    if len(value) > MAX_URL_LEN:
        raise ValueError("URL terlalu panjang (maksimal 300 karakter).")
    parts = urlsplit(value)
    if parts.scheme.lower() not in ("http", "https"):
        raise ValueError("Hanya alamat http atau https yang bisa diaudit.")
    if parts.username or parts.password:
        raise ValueError("URL tidak boleh memuat nama pengguna atau kata sandi.")
    host = (parts.hostname or "").lower().rstrip(".")
    if not host:
        raise ValueError("Alamat tidak valid. Contoh: https://contoh.com/")

    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ip = None
    if ip is not None:
        raise ValueError("Gunakan nama domain publik, bukan alamat IP.")
    if "." not in host or host.startswith(".") or host.endswith("."):
        raise ValueError("Gunakan nama domain publik, mis. https://contoh.com/")
    if host == "localhost" or host.endswith(_BLOCKED_SUFFIX):
        raise ValueError("Alamat lokal atau internal tidak bisa diaudit.")
    if not re.match(r"^[a-z0-9.-]+$", host) or ".." in host:
        raise ValueError("Nama domain memuat karakter yang tidak valid.")

    port = ""
    if parts.port and not ((parts.scheme.lower() == "http" and parts.port == 80) or (parts.scheme.lower() == "https" and parts.port == 443)):
        port = f":{parts.port}"
    netloc = (parts.hostname or "").lower() + port  # hostname tanpa kurung siku IPv6 (IPv6 sudah ditolak di atas)
    path = parts.path or "/"
    url = urlunsplit((parts.scheme.lower(), netloc, path, parts.query, ""))
    return url, host.removeprefix("www.")


def parse_request(body: str) -> dict:
    """Hasil lengkap untuk satu isi issue: valid, url, host, slug, error."""
    try:
        url, host = normalize_url(extract_raw_url(body))
    except ValueError as exc:
        return {"valid": "false", "url": "", "host": "", "slug": "", "error": str(exc)}
    if not is_confirmed(body):
        return {"valid": "false", "url": "", "host": "", "slug": "",
                "error": "Konfirmasi belum dicentang. Buat permintaan lewat formulir \"Minta audit website\" dan centang kotak konfirmasinya."}
    return {"valid": "true", "url": url, "host": host, "slug": slugify(host), "error": ""}


def write_outputs(result: dict, path: str) -> None:
    with open(path, "a", encoding="utf-8") as fh:
        for key in ("valid", "url", "host", "slug", "error"):
            fh.write(f"{key}={result.get(key, '')}\n")


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print("pemakaian: python3 -m seo_audit.request <isi-issue.md>", file=sys.stderr)
        return 2
    with open(argv[0], encoding="utf-8", errors="replace") as fh:
        result = parse_request(fh.read())
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        write_outputs(result, out)
    if result["valid"] == "true":
        print(f"URL valid: {result['url']} (host {result['host']}, slug {result['slug']})")
    else:
        print(f"URL tidak valid: {result['error']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

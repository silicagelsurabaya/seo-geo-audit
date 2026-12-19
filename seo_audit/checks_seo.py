"""SEO on-page: meta, heading, struktur konten, tautan, gambar."""
from __future__ import annotations

import re
from urllib.parse import urljoin, urlsplit

from .checks import chk
from .dom import word_count

OMIT_HOST = "www."


def _norm_url(url: str) -> str:
    parts = urlsplit(url)
    host = parts.netloc.lower()
    if host.startswith(OMIT_HOST):
        host = host[len(OMIT_HOST):]
    path = parts.path.rstrip("/") or "/"
    return f"{parts.scheme.lower()}://{host}{path}?{parts.query}" if parts.query else f"{parts.scheme.lower()}://{host}{path}"


def run(page) -> list[dict]:
    out: list[dict] = []

    # title -----------------------------------------------------------
    n = len(page.title)
    ratio = 1.0 if 25 <= n <= 65 else (0.5 if n else 0.0)
    note = "ideal 25–65 karakter" if n and not 25 <= n <= 65 else ""
    out.append(chk("seo_title", "Judul halaman (title)", 10, ratio,
                   f"{n} karakter" + (f" — {note}" if note else "") + ("" if page.title else " (tidak ada)")))

    # meta description ------------------------------------------------
    desc = page.meta.get("description", "")
    dlen = len(desc)
    ratio = 1.0 if 70 <= dlen <= 165 else (0.5 if dlen else 0.0)
    note = "ideal 70–165 karakter" if dlen and not 70 <= dlen <= 165 else ""
    out.append(chk("seo_description", "Meta description", 10, ratio,
                   (f"{dlen} karakter" if desc else "tidak ada") + (f" — {note}" if note else "")))

    # canonical -------------------------------------------------------
    if page.canonical:
        canon = urljoin(page.url, page.canonical)
        same = _norm_url(canon) == _norm_url(page.url)
        out.append(chk("seo_canonical", "Canonical menunjuk ke URL ini", 8, 1.0 if same else 0.5,
                       canon[:90] if same else f"berbeda: {canon[:80]}"))
    else:
        out.append(chk("seo_canonical", "Canonical menunjuk ke URL ini", 8, 0.0, "tidak ada <link rel=canonical>"))

    # robots meta -----------------------------------------------------
    robots = page.robots_meta
    blocked = ("noindex" in robots) or ("none" in robots.split(","))
    out.append(chk("seo_indexable", "Halaman boleh diindeks", 5, 0.0 if blocked else 1.0,
                   f"meta robots: {robots[:40]}" if robots else "tidak ada meta robots (boleh diindeks)"))

    # headings --------------------------------------------------------
    h1s = [h for h in page.headings if h["level"] == 1]
    h2s = [h for h in page.headings if h["level"] == 2]
    if len(h1s) == 1:
        ratio, detail = 1.0, f"H1: “{h1s[0]['text'][:60]}”"
    elif not h1s:
        ratio, detail = 0.0, "tidak ada H1"
    else:
        ratio, detail = 0.4, f"{len(h1s)} H1 (idealnya 1)"
    out.append(chk("seo_h1", "Tepat satu H1", 8, ratio, detail))
    out.append(chk("seo_h2", "Struktur subjudul (H2)", 5,
                   1.0 if len(h2s) >= 2 else (0.5 if len(h2s) == 1 else 0.0),
                   f"{len(h2s)} H2"))

    skips = 0
    prev = 0
    for h in page.headings:
        lvl = h["level"]
        if prev and lvl - prev > 1:
            skips += 1
        prev = lvl
    out.append(chk("seo_heading_order", "Urutan heading tanpa lompatan", 4,
                   1.0 if skips == 0 else (0.6 if skips == 1 else 0.3),
                   "rapi" if skips == 0 else f"{skips} lompatan level (mis. H2 langsung ke H4)"))

    # kedalaman konten ------------------------------------------------
    words = word_count(page.text)
    ratio = 1.0 if words >= 800 else (0.8 if words >= 500 else (0.5 if words >= 300 else 0.15))
    out.append(chk("seo_depth", "Kedalaman konten", 15, ratio, f"{words:,} kata di konten utama".replace(",", ".")))

    # teknis dasar ----------------------------------------------------
    out.append(chk("seo_lang", "Atribut bahasa (<html lang>)", 4, 1.0 if page.lang else 0.0,
                   f"lang={page.lang}" if page.lang else "tidak ada"))
    viewport = page.meta.get("viewport", "")
    out.append(chk("seo_viewport", "Meta viewport responsif", 4,
                   1.0 if "width=device-width" in viewport.replace(" ", "").lower() else (0.5 if viewport else 0.0),
                   viewport[:50] or "tidak ada"))

    # gambar ----------------------------------------------------------
    if page.images:
        with_alt = sum(1 for img in page.images if img["has_alt"])
        ratio_alt = with_alt / len(page.images)
        ratio = 1.0 if ratio_alt >= 0.9 else (0.6 if ratio_alt >= 0.7 else (0.3 if ratio_alt >= 0.5 else 0.0))
        out.append(chk("seo_img_alt", "Gambar punya atribut alt", 8, ratio, f"{with_alt}/{len(page.images)} gambar ber-alt"))
    else:
        out.append(chk("seo_img_alt", "Gambar punya atribut alt", 8, 1.0, "tidak ada gambar di konten"))

    # sosial ----------------------------------------------------------
    og_keys = ("og:title", "og:description", "og:image", "og:url")
    og_have = [k for k in og_keys if page.meta.get(k)]
    out.append(chk("seo_og", "Open Graph lengkap", 7, len(og_have) / len(og_keys),
                   f"{len(og_have)}/4 tag" + (f" (kurang: {', '.join(k for k in og_keys if k not in og_have)})" if len(og_have) < 4 else "")))
    out.append(chk("seo_twitter", "Twitter/X card", 4, 1.0 if page.meta.get("twitter:card") else 0.0,
                   page.meta.get("twitter:card", "") or "tidak ada twitter:card"))

    # tautan ----------------------------------------------------------
    internal = page.internal_links()
    out.append(chk("seo_internal_links", "Tautan internal", 5,
                   1.0 if internal >= 5 else (0.7 if internal >= 3 else (0.4 if internal >= 1 else 0.0)),
                   f"{internal} tautan internal"))

    parts = urlsplit(page.url)
    clean = [not parts.query, parts.path == parts.path.lower(), "_" not in parts.path]
    out.append(chk("seo_url_clean", "URL bersih & mudah dibaca", 3, sum(clean) / 3,
                   "tanpa query, huruf kecil, tanpa garis bawah" if all(clean) else "ada query/huruf besar/garis bawah pada URL"))
    return out

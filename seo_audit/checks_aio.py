"""AIO — AI Optimization: seberapa mudah halaman dibaca dan diurai mesin."""
from __future__ import annotations

from .checks import chk
from .checks_geo import bots_ratio, llms_scores
from .dom import word_count


def run(page, site: dict) -> list[dict]:
    out: list[dict] = []
    res = site.get("resources") or {}
    schema = page.schema

    n_types = len(schema.types)
    ratio = 1.0 if n_types >= 3 else (0.7 if n_types == 2 else (0.4 if n_types == 1 else 0.0))
    out.append(chk("aio_schema_rich", "Schema kaya (≥ 3 tipe berbeda)", 15, ratio,
                   f"{n_types} tipe: {', '.join(sorted(schema.types)[:6])}" if n_types else "tidak ada tipe schema"))

    present = [tag for tag in ("header", "nav", "main", "footer", "article") if page.dom.find(tag) is not None]
    ratio = min(1.0, len(present) / 4)
    out.append(chk("aio_semantic", "HTML semantik (header, nav, main, footer/article)", 10, ratio,
                   f"{len(present)}/5: {', '.join(present) or '-'}"))

    llms_ratio, full_ratio = llms_scores(res)
    out.append(chk("aio_llms", "llms.txt + llms-full.txt", 15, 0.7 * llms_ratio + 0.3 * full_ratio,
                   "keduanya ada" if llms_ratio >= 1 and full_ratio >= 1 else (
                       "hanya llms.txt" if llms_ratio > 0 else "tidak ada")))

    md = res.get("markdown") or {}
    ratio = 1.0 if md.get("is_markdown") else (0.5 if page.alternate_markdown else 0.0)
    out.append(chk("aio_markdown", "Konten tersedia dalam markdown", 10, ratio,
                   "negosiasi Accept berhasil" if md.get("is_markdown") else ("ada link alternate markdown" if page.alternate_markdown else "tidak ada")))

    sitemap = res.get("sitemap") or {}
    count = sitemap.get("count", 0) if sitemap.get("found") else 0
    out.append(chk("aio_sitemap", "Sitemap XML valid (≥ 5 URL)", 10,
                   1.0 if count >= 5 else (0.5 if count >= 1 else 0.0),
                   f"{count} URL" if sitemap.get("found") else "tidak ditemukan"))

    bots, _allowed, blocked = bots_ratio(res)
    robots = res.get("robots") or {}
    declared = 1.0 if robots.get("sitemap_declared") else (0.5 if sitemap.get("found") else 0.0)
    out.append(chk("aio_robots", "robots.txt: bot AI diizinkan + sitemap disebut", 10,
                   0.6 * bots + 0.4 * declared,
                   f"bot AI {round(bots * 100)}% · sitemap {'disebut' if robots.get('sitemap_declared') else 'tidak disebut di robots.txt'}"
                   + (f" · diblokir: {', '.join(blocked)}" if blocked else "")))

    og_keys = ("og:title", "og:description", "og:image", "og:url")
    have = sum(1 for k in og_keys if page.meta.get(k))
    out.append(chk("aio_og", "Open Graph lengkap", 5, have / 4, f"{have}/4 tag"))

    out.append(chk("aio_feed", "Feed RSS / Atom / JSON", 5, 1.0 if page.feed else 0.0,
                   page.feed[:70] if page.feed else "tidak ada <link rel=alternate> feed"))

    words = word_count(page.body_text)
    out.append(chk("aio_no_js", "Konten utama ada di HTML (tanpa JS)", 10,
                   1.0 if words >= 500 else (0.6 if words >= 250 else 0.2), f"{words} kata"))

    https_ok = str(site.get("final_url", "")).lower().startswith("https://")
    compressed = bool(site.get("encoding"))
    out.append(chk("aio_transport", "HTTPS + kompresi respons", 5,
                   0.5 * (1.0 if https_ok else 0.0) + 0.5 * (1.0 if compressed else 0.0),
                   ("HTTPS" if https_ok else "HTTP") + " · " + (site.get("encoding") or "tanpa kompresi")))

    consistent = sum([
        bool(page.canonical),
        bool(robots.get("present")),
        bool(sitemap.get("found")),
    ]) / 3
    out.append(chk("aio_consistency", "Canonical + robots.txt + sitemap konsisten ada", 5, consistent,
                   f"canonical {'✓' if page.canonical else '✗'} · robots {'✓' if robots.get('present') else '✗'} · sitemap {'✓' if sitemap.get('found') else '✗'}"))
    return out

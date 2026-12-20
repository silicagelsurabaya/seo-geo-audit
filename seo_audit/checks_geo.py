"""GEO — Generative Engine Optimization: peluang dikutip & diakses mesin AI."""
from __future__ import annotations

import datetime as dt
import re

from .checks import chk
from .dom import word_count
from .site import AI_BOTS, bot_allowed

NUMERIC = re.compile(
    r"\b\d{1,3}(?:\.\d{3})+(?:,\d+)?\b"
    r"|\b\d+(?:[.,]\d+)?\s?(?:%|mm|cm|km|kg|gram|g\b|liter|ml|l\b|°c|rp|idr|jt|juta|ribu|hari|bulan|tahun|x\b)",
    re.I,
)


def bots_ratio(resources: dict) -> tuple[float, list[str], list[str]]:
    robots = resources.get("robots") or {}
    groups = robots.get("groups") or []
    if not robots.get("present"):
        return 1.0, [name for name, _ in AI_BOTS], []
    allowed, blocked = [], []
    for name, _desc in AI_BOTS:
        (allowed if bot_allowed(groups, name, "/") else blocked).append(name)
    return len(allowed) / len(AI_BOTS), allowed, blocked


def llms_scores(resources: dict) -> tuple[float, float]:
    llms = resources.get("llms") or {}
    full = resources.get("llms_full") or {}
    llms_ratio = 0.0
    if llms.get("status") == 200 and llms.get("bytes", 0) > 0 and not llms.get("is_html"):
        ok = llms.get("bytes", 0) >= 200 and llms.get("has_h1")
        llms_ratio = 1.0 if ok else 0.5
    full_ratio = 0.0
    if full.get("status") == 200 and full.get("bytes", 0) > 0 and not full.get("is_html"):
        full_ratio = 1.0 if full.get("bytes", 0) >= 500 else 0.4
    return llms_ratio, full_ratio


def run(page, site: dict) -> list[dict]:
    out: list[dict] = []
    res = site.get("resources") or {}
    ratio, allowed, blocked = bots_ratio(res)
    out.append(chk("geo_ai_bots", "Bot AI diizinkan di robots.txt", 20, ratio,
                   f"{len(allowed)}/{len(AI_BOTS)} bot diizinkan" + (f" · diblokir: {', '.join(blocked)}" if blocked else "")))

    noai = any(tag in page.robots_meta for tag in ("noai", "noimageai"))
    out.append(chk("geo_no_noai", "Tanpa meta noai / noimageai", 5, 0.0 if noai else 1.0,
                   "meta robots memblokir AI" if noai else "tidak ada pemblokiran AI"))

    llms_ratio, full_ratio = llms_scores(res)
    llms = res.get("llms") or {}
    if llms.get("status") == 200 and llms.get("bytes", 0) > 0 and not llms.get("is_html"):
        llms_detail = f"HTTP 200 · {llms.get('bytes', 0)} B" + ("" if llms_ratio >= 1 else " (butuh ≥ 200 B, diawali heading #)")
    else:
        llms_detail = f"HTTP {llms.get('status', 0)} (tidak ada)" if llms.get("status") != 200 else "bukan berkas teks/terlalu kecil"
    out.append(chk("geo_llms", "/llms.txt (peta konten untuk LLM)", 15, llms_ratio, llms_detail))
    full = res.get("llms_full") or {}
    out.append(chk("geo_llms_full", "/llms-full.txt (isi lengkap untuk LLM)", 5, full_ratio,
                   f"HTTP {full.get('status', 0)} · {full.get('bytes', 0)} B" if full.get("status") == 200 else f"HTTP {full.get('status', 0)} (tidak ada)"))

    sitemap = res.get("sitemap") or {}
    sm_ratio = 1.0 if sitemap.get("found") and sitemap.get("count", 0) >= 5 else (0.6 if sitemap.get("found") else 0.0)
    out.append(chk("geo_sitemap", "Sitemap terbaca", 5, sm_ratio,
                   f"{sitemap.get('count', 0)} URL ({sitemap.get('children', 0)} sub-sitemap)" if sitemap.get("found") else "tidak ditemukan"))

    refs = page.external_refs()
    out.append(chk("geo_citations", "Rujukan / tautan keluar (sumber, standar, data)", 8,
                   1.0 if len(refs) >= 3 else (0.6 if refs else 0.0),
                   f"{len(refs)} tautan keluar non-sosial" + (f" (mis. {refs[0]['host']})" if refs else "")))

    modified = page.modified_date()
    if modified:
        age_days = (dt.date.today() - modified).days
        ratio = 1.0 if age_days <= 365 else 0.4
        out.append(chk("geo_freshness", "Kesegaran konten (diperbarui ≤ 1 tahun)", 8, ratio,
                       f"{modified.isoformat()} ({age_days} hari lalu)"))
    else:
        out.append(chk("geo_freshness", "Kesegaran konten (diperbarui ≤ 1 tahun)", 8, 0.0, "tidak ada tanggal modified"))

    same_as = page.schema.same_as()
    if page.schema.has_author():
        ratio, detail = 1.0, "penulis ada di schema"
    elif same_as:
        ratio, detail = 0.7, f"profil entitas: {len(same_as)} sameAs"
    elif page.meta.get("author"):
        ratio, detail = 0.5, "meta author saja"
    else:
        ratio, detail = 0.0, "tidak ada penulis / sameAs"
    out.append(chk("geo_author_entity", "Penulis / identitas entitas jelas", 8, ratio, detail))

    stats = NUMERIC.findall(page.text)
    uniq = list(dict.fromkeys(s.strip() for s in stats))
    detail_stats = f"{len(stats)} data numerik" + (f" (mis. {', '.join(uniq[:4])})" if uniq else "")
    out.append(chk("geo_stats", "Angka, satuan, data konkret", 6,
                   1.0 if len(stats) >= 5 else (0.6 if len(stats) >= 2 else (0.3 if stats else 0.0)), detail_stats))

    if page.forms or page.inputs:
        ratio, detail = 1.0, "ada form / input interaktif"
    elif page.tables or page.details >= 2:
        ratio, detail = 0.6, "ada tabel / elemen <details>"
    else:
        ratio, detail = 0.0, "tidak ada elemen interaktif"
    out.append(chk("geo_interactive", "Nilai unik: tabel / kalkulator / interaksi", 5, ratio, detail))

    # konsistensi entitas: nama di schema muncul di title -----------------
    names = []
    for node in (page.schema.org, page.schema.website):
        if node and isinstance(node.get("name"), str):
            names.append(node["name"])
    title_l = page.title.lower()
    if names and any(n.lower() in title_l for n in names):
        ratio, detail = 1.0, f"nama entitas “{names[0][:40]}” ada di title"
    elif names:
        ratio, detail = 0.4, "nama entitas ada di schema tapi tidak di title"
    else:
        ratio, detail = 0.0, "tidak ada nama entitas di schema"
    out.append(chk("geo_entity", "Nama entitas konsisten (schema & title)", 5, ratio, detail))

    md = res.get("markdown") or {}
    if md.get("is_markdown"):
        ratio, detail = 1.0, f"Accept: text/markdown → {md.get('content_type', '')[:40]}"
    elif page.alternate_markdown:
        ratio, detail = 0.5, f"ada <link rel=alternate type=text/markdown> ({page.alternate_markdown[:50]})"
    else:
        ratio, detail = 0.0, "tidak ada negosiasi markdown"
    out.append(chk("geo_markdown", "Negosiasi konten markdown untuk LLM", 5, ratio, detail))

    # Kebalikannya: cache/proxy tidak boleh menyajikan markdown ke klien yang minta HTML.
    variant = site.get("variant")
    if not variant:
        v_ratio, v_detail = 1.0, "semua permintaan Accept: text/html mendapat HTML"
    else:
        sam = (site.get("ttfb") or {}).get("samples") or []
        bad = sum(1 for x in sam if x.get("ctype") and "html" not in x["ctype"])
        v_detail = (f"{bad}/{len(sam)} permintaan HTML dapat {variant.get('content_type', '')[:40]} "
                    f"({variant.get('bytes', 0)} B)")
        if (site.get("variant_retry") or {}).get("got_html"):
            v_detail += " — konten dinilai dari HTML setelah URL unik (cache-buster)"
        v_ratio = 0.0
    out.append(chk("geo_html_variant", "Beranda menyajikan HTML untuk Accept: text/html", 8, v_ratio, v_detail))

    words = word_count(page.body_text)
    out.append(chk("geo_no_js", "Konten terbaca tanpa JavaScript", 5,
                   1.0 if words >= 500 else (0.6 if words >= 250 else 0.2), f"{words} kata di HTML mentah"))
    return out

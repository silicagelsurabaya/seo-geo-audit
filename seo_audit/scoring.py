"""Definisi kategori, bobot total, dan cara menjumlahkan skor."""
from __future__ import annotations

CATEGORIES = [
    {
        "id": "lighthouse", "label": "Lighthouse", "label_en": "Lighthouse", "short": "Lighthouse", "weight": 0.20,
        "desc": "Skor mobile Lighthouse: Performance, SEO, Accessibility, Best Practices, plus Core Web Vitals lab (LCP, CLS, TBT).",
        "desc_en": "Lighthouse mobile scores: Performance, SEO, Accessibility, Best Practices, plus lab Core Web Vitals (LCP, CLS, TBT).",
    },
    {
        "id": "ttfb", "label": "TTFB", "label_en": "TTFB", "short": "TTFB", "weight": 0.15,
        "desc": "Waktu sampai byte pertama (median 4 permintaan berjeda). Target baik ≤ 800 ms; buruk > 1.800 ms.",
        "desc_en": "Time to first byte (median of 4 spaced requests). Good target ≤ 800 ms; poor > 1,800 ms.",
    },
    {
        "id": "seo", "label": "SEO on-page", "label_en": "On-page SEO", "short": "SEO", "weight": 0.15,
        "desc": "Title, meta description, canonical, heading, kedalaman konten, alt gambar, Open Graph, tautan internal.",
        "desc_en": "Title, meta description, canonical, headings, content depth, image alt text, Open Graph, internal links.",
    },
    {
        "id": "schema", "label": "Structured data", "label_en": "Structured data", "short": "Schema", "weight": 0.10,
        "desc": "JSON-LD yang valid dan lengkap: Organization, WebSite, BreadcrumbList, WebPage, FAQ/HowTo, sameAs, tanggal.",
        "desc_en": "Valid, complete JSON-LD: Organization, WebSite, BreadcrumbList, WebPage, FAQ/HowTo, sameAs, dates.",
    },
    {
        "id": "aeo", "label": "AEO", "label_en": "AEO", "short": "AEO", "weight": 0.10,
        "desc": "Answer Engine Optimization: siap dijadikan jawaban langsung (FAQ, heading pertanyaan, jawaban ringkas, daftar, tabel).",
        "desc_en": "Answer Engine Optimization: ready to be quoted as a direct answer (FAQ, question headings, concise answers, lists, tables).",
    },
    {
        "id": "geo", "label": "GEO", "label_en": "GEO", "short": "GEO", "weight": 0.15,
        "desc": "Generative Engine Optimization: akses bot AI di robots.txt, llms.txt, sumber/rujukan, kesegaran, entitas, data, negosiasi markdown.",
        "desc_en": "Generative Engine Optimization: AI bot access in robots.txt, llms.txt, sources/citations, freshness, entities, data, markdown negotiation.",
    },
    {
        "id": "aio", "label": "AIO", "label_en": "AIO", "short": "AIO", "weight": 0.15,
        "desc": "AI Optimization: keterbacaan mesin — schema kaya, HTML semantik, llms.txt, sitemap, feed, konten tanpa JS.",
        "desc_en": "AI Optimization: machine readability — rich schema, semantic HTML, llms.txt, sitemap, feeds, content without JS.",
    },
]

CATEGORY_IDS = [c["id"] for c in CATEGORIES]


def category_score(checks: list[dict] | None) -> int | None:
    """Skor 0–100 untuk satu kategori; None bila tidak ada data (mis. Lighthouse gagal)."""
    if checks is None:
        return None
    total_w = sum(c["weight"] for c in checks)
    if total_w <= 0:
        return None
    return int(round(100 * sum(c["weight"] * c["ratio"] for c in checks) / total_w))


def overall_score(scores: dict) -> int | None:
    """Rata-rata tertimbang kategori yang punya skor."""
    wsum = 0.0
    total = 0.0
    for cat in CATEGORIES:
        val = scores.get(cat["id"])
        if val is None:
            continue
        total += cat["weight"] * val
        wsum += cat["weight"]
    if wsum <= 0:
        return None
    return int(round(total / wsum))


def status_of(score: int | None) -> str:
    if score is None:
        return "kosong"
    if score >= 80:
        return "kering"
    if score >= 60:
        return "waspada"
    return "lembap"


def status_label(score: int | None) -> str:
    return {"kering": "Baik", "waspada": "Cukup", "lembap": "Perlu perbaikan", "kosong": "Tidak ada data"}[status_of(score)]

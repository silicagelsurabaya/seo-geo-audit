"""Ringkasan laporan JSON Lighthouse (mobile) menjadi skor + butir pemeriksaan."""
from __future__ import annotations

from .checks import chk

CATS = [
    ("performance", "Performance", 30),
    ("seo", "SEO (Lighthouse)", 25),
    ("accessibility", "Accessibility", 15),
    ("best-practices", "Best Practices", 15),
]


def summarize_lhr(lhr: dict) -> dict:
    cats = lhr.get("categories") or {}
    audits = lhr.get("audits") or {}
    scores = {key: int(round((cats.get(key, {}).get("score") or 0) * 100)) for key, _l, _w in CATS}

    metric_keys = [
        ("first-contentful-paint", "FCP"),
        ("largest-contentful-paint", "LCP"),
        ("total-blocking-time", "TBT"),
        ("cumulative-layout-shift", "CLS"),
        ("speed-index", "Speed Index"),
        ("server-response-time", "TTFB (lab)"),
    ]
    metrics = {}
    for key, label in metric_keys:
        audit = audits.get(key, {})
        metrics[key] = {
            "label": label,
            "value": audit.get("numericValue"),
            "display": audit.get("displayValue", ""),
            "score": audit.get("score"),
        }

    opportunities = []
    for aid, audit in audits.items():
        details = audit.get("details") or {}
        if details.get("type") != "opportunity":
            continue
        if audit.get("score") is None or audit.get("score", 1) >= 0.9:
            continue
        savings = details.get("overallSavingsMs") or 0
        opportunities.append({
            "id": aid,
            "title": audit.get("title", aid),
            "score": audit.get("score"),
            "display": audit.get("displayValue", ""),
            "savings_ms": int(round(savings)),
        })
    opportunities.sort(key=lambda x: (-x["savings_ms"], x["title"]))
    return {
        "scores": scores,
        "metrics": metrics,
        "opportunities": opportunities[:5],
        "final_url": lhr.get("finalUrl", ""),
        "fetch_time": lhr.get("fetchTime", ""),
        "form_factor": lhr.get("configSettings", {}).get("formFactor", "mobile"),
        "lighthouse_version": lhr.get("lighthouseVersion", ""),
    }


def checks(lh: dict | None) -> list[dict] | None:
    if not lh:
        return None
    scores = lh.get("scores") or {}
    out: list[dict] = []
    for key, label, weight in CATS:
        out.append(chk(f"lh_{key}", label, weight, (scores.get(key) or 0) / 100.0, f"skor {scores.get(key)}"))
    metrics = lh.get("metrics") or {}
    lcp = (metrics.get("largest-contentful-paint") or {}).get("value")
    cls = (metrics.get("cumulative-layout-shift") or {}).get("value")
    tbt = (metrics.get("total-blocking-time") or {}).get("value")
    parts, detail = [], []
    if lcp is not None:
        parts.append(1.0 if lcp <= 2500 else 0.0)
        detail.append(f"LCP {lcp / 1000:.1f} dtk")
    if cls is not None:
        parts.append(1.0 if cls <= 0.1 else 0.0)
        detail.append(f"CLS {cls:.2f}")
    if tbt is not None:
        parts.append(1.0 if tbt <= 200 else 0.0)
        detail.append(f"TBT {tbt:.0f} ms")
    out.append(chk("lh_cwv", "Core Web Vitals lab (LCP ≤ 2,5 dtk · CLS ≤ 0,1 · TBT ≤ 200 ms)", 15,
                   sum(parts) / len(parts) if parts else 0.0, " · ".join(detail) or "tidak ada metrik"))
    return out

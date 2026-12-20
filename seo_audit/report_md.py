"""Ringkasan Markdown untuk GITHUB_STEP_SUMMARY dan artifact (Indonesia / Inggris)."""
from __future__ import annotations

from .scoring import status_label as _status_id


def _n(v) -> str:
    return "–" if v is None else str(v)


def norm_lang(lang: str | None) -> str:
    """'en' untuk kode bahasa Inggris (en, en-US, ...), selain itu 'id'."""
    return "en" if (lang or "").lower().startswith("en") else "id"


def cat_label(cat: dict, lang: str = "id") -> str:
    return (cat.get("label_en") or cat["label"]) if norm_lang(lang) == "en" else cat["label"]


def cat_desc(cat: dict, lang: str = "id") -> str:
    return (cat.get("desc_en") or cat["desc"]) if norm_lang(lang) == "en" else cat["desc"]


def status_label(score, lang: str = "id") -> str:
    if norm_lang(lang) == "id":
        return _status_id(score)
    from .scoring import status_of
    return {"kering": "Good", "waspada": "Fair", "lembap": "Needs work", "kosong": "No data"}[status_of(score)]


def lighthouse_brief(site: dict) -> str:
    """'Perf 36 · SEO 100 · A11y 72 · BP 71' dari data Lighthouse, atau '' bila tidak ada."""
    lh = site.get("lighthouse") or {}
    sc = lh.get("scores") or {}
    if not sc:
        return ""
    return " · ".join(f"{label} {_n(sc.get(key))}" for key, label in
                      (("performance", "Perf"), ("seo", "SEO"), ("accessibility", "A11y"), ("best-practices", "BP")))


def render(report: dict, lang: str = "id") -> str:
    en = norm_lang(lang) == "en"
    t = (lambda id_text, en_text: en_text if en else id_text)
    meta = report["meta"]
    cats = report["categories"]
    sites = report["sites"]
    # Hanya situs yang benar-benar diberi peringkat; situs tak terakses ditulis sekali di bawah.
    ranked = sorted((s for s in sites if s.get("rank") is not None), key=lambda s: s.get("rank") or 99)

    title = (meta.get("title_en") or meta["title"]) if en else meta["title"]

    lines: list[str] = []
    lines.append(f"## {title}")
    lines.append("")
    lines.append(f"_{meta['generated_label']}_")
    if meta.get("mode") == "sample":
        lines.append("")
        lines.append(t("> **Data sampel dari server uji lokal** — bukan angka live. Jalankan workflow untuk data sebenarnya.",
                       "> **Sample data from a local test server** — not live figures. Run the workflow for real data."))
    if any(s.get("error") for s in sites):
        lines.append("")
        for s in sites:
            if s.get("error") and not s.get("reachable"):
                note = ""
                brief = lighthouse_brief(s)
                if brief:
                    note = t(f" — Lighthouse tetap terukur ({brief}), tidak dihitung ke total",
                             f" — Lighthouse still ran ({brief}), not counted in the total")
                lines.append(f"- ⚠️ **{s['name']}** {t('tidak dapat dinilai', 'could not be scored')}: {s['error'][:140]}{note}")
    for s in sites:
        v = s.get("variant")
        if s.get("reachable") and v:
            tail = ""
            if (s.get("variant_retry") or {}).get("got_html"):
                tail = t(" — konten dinilai dari HTML setelah URL unik", " — content scored from the HTML fetched with a unique URL")
            lines.append(f"- ⚠️ **{s['name']}**: {t('beranda mengirim', 'homepage served')} {v.get('content_type', '')[:40]} "
                         f"({v.get('bytes', 0)} B) {t('ke klien Accept: text/html', 'to an Accept: text/html client')}{tail}")
    lines.append("")
    lines.append(t("| # | Situs | Total | ", "| # | Site | Total | ") + " | ".join(c["short"] for c in cats) + " |")
    lines.append("|---:|---|---:|---:|" + "---:|" * len(cats))
    multi = len(sites) > 1  # label "(kita)" hanya bila ada pembanding
    for s in ranked:
        name = f"**{s['name']}**{t(' (kita)', ' (ours)')}" if s["role"] == "primary" and multi else s["name"]
        row = [_n(s.get("rank")), name, f"**{_n(s.get('overall'))}**"] + [_n(s["scores"].get(c["id"])) for c in cats]
        lines.append("| " + " | ".join(row) + " |")
    unreachable = [s for s in sites if s.get("overall") is None]
    for s in unreachable:
        sc = s.get("scores") or {}
        lines.append("| – | " + s["name"] + " | – | " + " | ".join(_n(sc.get(c["id"])) for c in cats) + " |")
    lines.append("")

    primary = next((s for s in sites if s["role"] == "primary"), None)
    if primary and primary.get("overall") is not None:
        lines.append(t(
            f"**{primary['name']}**: total {primary['overall']}/100 — {status_label(primary['overall'], 'id')}, "
            f"peringkat {primary['rank']} dari {len(ranked)}.",
            f"**{primary['name']}**: overall {primary['overall']}/100 — {status_label(primary['overall'], 'en')}, "
            f"rank {primary['rank']} of {len(ranked)}.",
        ))
        # keunggulan & ketertinggalan per kategori (hanya bila ada pembanding)
        leads, lags = [], []
        for c in cats:
            mine = primary["scores"].get(c["id"])
            others = [s["scores"].get(c["id"]) for s in sites
                      if s is not primary and s.get("reachable") and s["scores"].get(c["id"]) is not None]
            if mine is None or not others:
                continue
            name = cat_label(c, lang)
            if mine >= max(others):
                leads.append(name)
            elif mine < max(others):
                lags.append(f"{name} ({mine} vs {max(others)})")
        if leads:
            lines.append(t(f"- Unggul / setara teratas: {', '.join(leads)}", f"- Leads or ties for top: {', '.join(leads)}"))
        if lags:
            lines.append(t(f"- Tertinggal: {', '.join(lags)}", f"- Trails: {', '.join(lags)}"))
        if leads or lags:
            lines.append("")

        opps = opportunities(primary, sites, cats)
        if opps:
            lines.append(t(f"**Peluang terbesar untuk {primary['name']}:**", f"**Biggest opportunities for {primary['name']}:**"))
            lines.append("")
            for o in opps[:8]:
                if o["competitors_pass"]:
                    extra = t(" · kompetitor sudah: ", " · already done by: ") + ", ".join(o["competitors_pass"])
                else:
                    extra = ""
                pts = t(f"+{o['lost']} poin", f"+{o['lost']} pts")
                cat = cat_label({"label": o["cat"], "label_en": o.get("cat_en")}, lang)
                lines.append(f"- {o['label']} ({cat}, {pts}) — {o['detail']}{extra}")
            lines.append("")
    return "\n".join(lines)


def opportunities(primary: dict, sites: list[dict], cats: list[dict]) -> list[dict]:
    out = []
    for cat in cats:
        for chk in (primary["checks"].get(cat["id"]) or []):
            if chk["ratio"] >= 0.999:
                continue
            passed_by = []
            for s in sites:
                if s is primary or not s.get("reachable"):
                    continue
                for other in (s["checks"].get(cat["id"]) or []):
                    if other["id"] == chk["id"] and other["ratio"] >= 0.999:
                        passed_by.append(s["name"])
                        break
            out.append({
                "cat": cat["label"],
                "cat_en": cat.get("label_en") or cat["label"],
                "label": chk["label"],
                "detail": chk["detail"],
                "ratio": chk["ratio"],
                "lost": round(chk["weight"] * (1 - chk["ratio"])),
                "competitors_pass": passed_by,
            })
    out.sort(key=lambda o: (-o["lost"], o["label"]))
    return out

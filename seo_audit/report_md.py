"""Ringkasan Markdown untuk GITHUB_STEP_SUMMARY dan artifact."""
from __future__ import annotations

from .scoring import status_label


def _n(v) -> str:
    return "–" if v is None else str(v)


def render(report: dict) -> str:
    meta = report["meta"]
    cats = report["categories"]
    sites = report["sites"]
    ranked = sorted(sites, key=lambda s: (s.get("rank") is None, s.get("rank") or 99))

    lines: list[str] = []
    lines.append(f"## {meta['title']}")
    lines.append("")
    lines.append(f"_{meta['generated_label']}_")
    if meta.get("mode") == "sample":
        lines.append("")
        lines.append("> **Data sampel dari server uji lokal** — bukan angka live. Jalankan workflow untuk data sebenarnya.")
    if any(s.get("error") for s in sites):
        lines.append("")
        for s in sites:
            if s.get("error") and not s.get("reachable"):
                lines.append(f"- ⚠️ **{s['name']}** tidak dapat dinilai: {s['error'][:140]}")
    lines.append("")
    lines.append("| # | Situs | Total | " + " | ".join(c["short"] for c in cats) + " |")
    lines.append("|---:|---|---:|" + "---:|" * len(cats))
    for s in ranked:
        name = f"**{s['name']}** (kita)" if s["role"] == "primary" else s["name"]
        row = [_n(s.get("rank")), name, f"**{_n(s.get('overall'))}**"] + [_n(s["scores"].get(c["id"])) for c in cats]
        lines.append("| " + " | ".join(row) + " |")
    unreachable = [s for s in sites if s.get("overall") is None]
    for s in unreachable:
        lines.append("| – | " + s["name"] + " | – | " + " | ".join("–" for _ in cats) + " |")
    lines.append("")

    primary = next((s for s in sites if s["role"] == "primary"), None)
    if primary and primary.get("overall") is not None:
        lines.append(f"**{primary['name']}**: total {primary['overall']}/100 — {status_label(primary['overall'])}, "
                     f"peringkat {primary['rank']} dari {len(ranked)}.")
        # keunggulan & ketertinggalan per kategori
        leads, lags = [], []
        for c in cats:
            mine = primary["scores"].get(c["id"])
            others = [s["scores"].get(c["id"]) for s in sites if s is not primary and s["scores"].get(c["id"]) is not None]
            if mine is None or not others:
                continue
            if mine >= max(others):
                leads.append(c["label"])
            elif mine < max(others):
                lags.append(f"{c['label']} ({mine} vs {max(others)})")
        if leads:
            lines.append(f"- Unggul / setara teratas: {', '.join(leads)}")
        if lags:
            lines.append(f"- Tertinggal: {', '.join(lags)}")
        lines.append("")

        opps = opportunities(primary, sites, cats)
        if opps:
            lines.append("**Peluang terbesar untuk " + primary["name"] + ":**")
            lines.append("")
            for o in opps[:8]:
                extra = f" · kompetitor sudah: {', '.join(o['competitors_pass'])}" if o["competitors_pass"] else ""
                lines.append(f"- {o['label']} ({o['cat']}, +{o['lost']} poin) — {o['detail']}{extra}")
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
                "label": chk["label"],
                "detail": chk["detail"],
                "ratio": chk["ratio"],
                "lost": round(chk["weight"] * (1 - chk["ratio"])),
                "competitors_pass": passed_by,
            })
    out.sort(key=lambda o: (-o["lost"], o["label"]))
    return out

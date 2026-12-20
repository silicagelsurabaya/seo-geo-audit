#!/usr/bin/env python3
"""Audit SEO / GEO / AEO / AIO / Lighthouse / TTFB untuk 1 situs utama + maksimal 4 kompetitor.

Pemakaian:
    node lh_run.mjs --targets targets.json --out out/lighthouse     (opsional, butuh Chrome)
    python3 audit.py --targets targets.json --lighthouse out/lighthouse --out report

Hanya memakai pustaka standar Python (tanpa pip install).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from seo_audit import checks_aeo, checks_aio, checks_geo, checks_seo, checks_schema, checks_ttfb  # noqa: E402
from seo_audit import lighthouse as lh_mod  # noqa: E402
from seo_audit.page import Page  # noqa: E402
from seo_audit.scoring import CATEGORIES, CATEGORY_IDS, overall_score, status_of  # noqa: E402
from seo_audit.site import collect  # noqa: E402

WIB = dt.timezone(dt.timedelta(hours=7))
MAX_COMPETITORS = 4


# --------------------------------------------------------------------------- target
def slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return slug or "situs"


def load_targets(path: Path) -> list[dict]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    primary = raw.get("primary") or {}
    competitors = raw.get("competitors") or []
    if not isinstance(primary, dict) or not primary.get("url"):
        raise SystemExit("targets.json: 'primary' harus berisi minimal {'name': ..., 'url': 'https://...'}")
    if len(competitors) > MAX_COMPETITORS:
        raise SystemExit(f"targets.json: maksimal {MAX_COMPETITORS} kompetitor, sekarang {len(competitors)}")

    targets: list[dict] = []
    seen_slugs: set[str] = set()
    for role, items in (("primary", [primary]), ("competitor", competitors)):
        for item in items:
            if isinstance(item, str):
                item = {"url": item}
            url = str(item.get("url", "")).strip()
            if not re.match(r"^https?://", url):
                raise SystemExit(f"targets.json: URL tidak valid: {url!r}")
            host = re.sub(r"^www\.", "", (urlsplit(url).hostname or "").lower())
            name = str(item.get("name") or host).strip()
            slug = slugify(item.get("slug") or host or name)
            base, n = slug, 2
            while slug in seen_slugs:
                slug = f"{base}-{n}"
                n += 1
            seen_slugs.add(slug)
            targets.append({"role": role, "name": name, "url": url, "host": host, "slug": slug})
    return targets


# --------------------------------------------------------------------------- satu situs
def audit_site(target: dict, args, lh_dir: Path | None) -> dict:
    name = target["name"]
    print(f"[{target['role']}] {name} — {target['url']}", flush=True)
    data, html = collect(target["url"], samples=args.samples, gap=args.gap, timeout=args.timeout,
                         log=lambda line: print(line, flush=True))

    result: dict = {
        "slug": target["slug"],
        "name": name,
        "url": target["url"],
        "host": target["host"],
        "role": target["role"],
        "reachable": False,
        "error": "",
        "http": {
            "final_url": data.get("final_url", target["url"]),
            "status": data.get("status", 0),
            "bytes": data.get("bytes", 0),
            "content_type": data.get("content_type", ""),
            "cache": data.get("cache", ""),
            "encoding": data.get("encoding", ""),
            "server": data.get("server", ""),
            "redirects": data.get("redirects", []),
        },
        # Varian non-HTML yang dikirim server ke klien Accept: text/html (mis. cache yang
        # menyimpan versi markdown) — dicatat terpisah; konten tetap dinilai dari HTML.
        "variant": data.get("variant"),
        "variant_retry": data.get("variant_retry"),
        "ttfb": data.get("ttfb", {}),
        "resources": data.get("resources", {}),
        "page": {},
        "lighthouse": None,
        "checks": {cid: None for cid in CATEGORY_IDS},
        "scores": {cid: None for cid in CATEGORY_IDS},
        "overall": None,
    }

    # Lighthouse JSON (bila ada) --------------------------------------
    lh_path = (lh_dir / f"{target['slug']}.json") if lh_dir else None
    if lh_path and lh_path.exists():
        try:
            lhr = json.loads(lh_path.read_text(encoding="utf-8"))
            result["lighthouse"] = lh_mod.summarize_lhr(lhr)
        except Exception as exc:  # noqa: BLE001
            print(f"  Lighthouse JSON tidak terbaca: {exc}", flush=True)
    elif lh_dir is not None:
        err_file = lh_dir / f"{target['slug']}.error.txt"
        if err_file.exists():
            result["error"] = err_file.read_text(encoding="utf-8").strip()[:300]

    # Konten ------------------------------------------------------------
    if not html:
        status = data.get("status") or 0
        result["error"] = result["error"] or data.get("error") or f"HTTP {status} — halaman tidak dapat diambil"
        # Lighthouse kadang tetap berhasil memuat halaman walau permintaan HTTP langsung gagal.
        # Simpan skor kategori Lighthouse-nya supaya laporan konsisten: yang terukur ditampilkan,
        # sisanya "–", dan situs tetap tanpa peringkat karena total butuh semua kategori.
        if result.get("lighthouse"):
            lh_checks = lh_mod.checks(result["lighthouse"])
            result["checks"]["lighthouse"] = lh_checks
            result["scores"]["lighthouse"] = _score(lh_checks)
            print(f"  Lighthouse tetap terukur: skor kategori {result['scores']['lighthouse']} "
                  "(tidak dihitung ke total)", flush=True)
        print(f"  TIDAK DAPAT DIAKSES: {result['error']}", flush=True)
        return result

    page = Page(html, data.get("final_url") or target["url"])
    result["reachable"] = True
    result["page"] = {
        "title": page.title[:160],
        "description": page.meta.get("description", "")[:220],
        "h1": (next((h["text"] for h in page.headings if h["level"] == 1), ""))[:160],
        "words": len(re.findall(r"[A-Za-zÀ-ÿ0-9]+", page.text)),
        "lang": page.lang,
        "canonical": page.canonical[:160],
        "robots_meta": page.robots_meta[:60],
    }
    checks = {
        "seo": checks_seo.run(page),
        "schema": checks_schema.run(page),
        "aeo": checks_aeo.run(page),
        "geo": checks_geo.run(page, data),
        "aio": checks_aio.run(page, data),
        "ttfb": checks_ttfb.run(data),
        "lighthouse": lh_mod.checks(result["lighthouse"]),
    }
    result["checks"] = checks
    result["scores"] = {cid: _score(checks.get(cid)) for cid in CATEGORY_IDS}
    result["overall"] = overall_score(result["scores"])
    print("  skor: " + " · ".join(f"{cid}={result['scores'][cid]}" for cid in CATEGORY_IDS) +
          f" → total {result['overall']}", flush=True)
    return result


def audit_targets(targets: list[dict], args, lh_dir: Path | None, *, retry_wait: float = 5.0) -> list[dict]:
    """Audit semua target berurutan, lalu ulangi sekali situs yang gagal dihubungi.

    Gangguan jaringan runner (TimeoutError / Errno 101 Network is unreachable) sering hanya
    sesaat; tanpa putaran ulang, situs yang sebenarnya hidup ikut hilang dari laporan.
    """
    sites: list[dict] = []
    for i, target in enumerate(targets):
        if i:
            time.sleep(args.site_gap)
        sites.append(audit_site(target, args, lh_dir))

    retry_idx = [i for i, s in enumerate(sites) if not s.get("reachable")]
    for n, i in enumerate(retry_idx):
        time.sleep(retry_wait if n == 0 else args.site_gap)
        target = targets[i]
        print(f"[ulang {n + 1}/{len(retry_idx)}] {target['name']} — belum bisa diakses, coba sekali lagi", flush=True)
        again = audit_site(target, args, lh_dir)
        if again.get("reachable"):
            sites[i] = again
        else:
            print(f"  tetap tidak dapat diakses: {again.get('error', '')[:90]}", flush=True)
    return sites


def _score(checks: list[dict] | None) -> int | None:
    from seo_audit.scoring import category_score
    return category_score(checks)


# --------------------------------------------------------------------------- laporan
def build_report(targets: list[dict], sites: list[dict], args) -> dict:
    now = dt.datetime.now(WIB)
    generated = dt.datetime.now(dt.timezone.utc)
    # peringkat: hanya situs yang punya skor total
    ranked = sorted([s for s in sites if s["overall"] is not None], key=lambda s: (-s["overall"], s["role"] != "primary"))
    for i, site in enumerate(ranked, 1):
        site["rank"] = i
    for site in sites:
        site.setdefault("rank", None)
        site["status"] = status_of(site["overall"])

    primary = next((s for s in sites if s["role"] == "primary"), None)
    title_id = getattr(args, "title", "") or "Papan skor visibilitas pencarian"
    title_en = getattr(args, "title_en", "") or ("Search visibility scoreboard" if title_id == "Papan skor visibilitas pencarian" else title_id)
    meta = {
        "title": title_id,
        "title_en": title_en,
        "mode": args.mode,
        "generated_at": generated.isoformat(timespec="seconds"),
        "generated_label": now.strftime("%A, %d %B %Y · %H:%M WIB"),
        "lighthouse": bool(any(s.get("lighthouse") for s in sites)),
        "samples": args.samples,
        "gap": args.gap,
        "max_competitors": MAX_COMPETITORS,
        "method": {
            "lighthouse": "Lighthouse mobile (default), 1 kali jalan per situs di runner GitHub Actions.",
            "ttfb": f"{args.samples} permintaan GET berjeda {args.gap} dtk dari lokasi runner; median dipakai untuk skor.",
            "content": "HTML beranda diambil sekali tanpa JavaScript (konten yang dilihat crawler); resource: robots.txt, llms.txt, llms-full.txt, sitemap, negosiasi Accept: text/markdown.",
        },
    }
    return {"meta": meta, "categories": CATEGORIES, "sites": sites}


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--targets", default=str(ROOT / "targets.json"))
    parser.add_argument("--out", default=str(ROOT / "report"), help="folder keluaran (index.html, data.json, summary.md)")
    parser.add_argument("--lighthouse", default="", help="folder berisi <slug>.json dari lh_run.mjs")
    parser.add_argument("--samples", type=int, default=4, help="jumlah permintaan TTFB per situs")
    parser.add_argument("--gap", type=float, default=1.2, help="jeda antar permintaan TTFB (detik)")
    parser.add_argument("--timeout", type=float, default=25.0)
    parser.add_argument("--site-gap", type=float, default=1.5, help="jeda antar situs (detik)")
    parser.add_argument("--mode", choices=["live", "sample", "manual"], default="live")
    parser.add_argument("--title", default="")
    parser.add_argument("--title-en", default="", help="judul versi Inggris (default: terjemahan judul bawaan)")
    parser.add_argument("--no-html", action="store_true", help="hanya tulis data.json + summary.md")
    args = parser.parse_args()

    targets = load_targets(Path(args.targets))
    lh_dir = Path(args.lighthouse) if args.lighthouse else None
    out = Path(args.out)

    sites = audit_targets(targets, args, lh_dir)

    report = build_report(targets, sites, args)
    out.mkdir(parents=True, exist_ok=True)
    _atomic_write(out / "data.json", json.dumps(report, ensure_ascii=False, indent=1))

    from seo_audit import report_html, report_md  # impor di sini supaya --help cepat
    md = report_md.render(report)
    _atomic_write(out / "summary.md", md)
    _atomic_write(out / "summary.en.md", report_md.render(report, lang="en"))

    if not args.no_html:
        _atomic_write(out / "index.html", report_html.render(report, inline=True, lang="id", switch=True))
        _atomic_write(out / "index.en.html", report_html.render(report, inline=True, lang="en", switch=True))

    summary_env = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_env:
        with open(summary_env, "a", encoding="utf-8") as fh:
            fh.write(md + "\n")

    primary = next((s for s in sites if s["role"] == "primary"), None)
    print(f"\nLaporan ditulis ke {out}/ (index.html, index.en.html, data.json, summary.md, summary.en.md)")
    for site in sorted(sites, key=lambda s: (s["rank"] is None, s["rank"] or 0)):
        score = site["overall"] if site["overall"] is not None else "–"
        print(f"  {str(site['rank'] or '–'):>2}. {site['name']:<24} {str(score):>4}  {site['error'][:60]}")
    if not primary or primary["overall"] is None:
        print("PERINGATAN: situs utama tidak bisa dinilai.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

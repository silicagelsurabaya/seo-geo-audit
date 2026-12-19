"""Perakit laporan HTML mandiri (CSS inline, tanpa aset eksternal)."""
from __future__ import annotations

import html
import math
from pathlib import Path

from .report_md import opportunities
from .scoring import status_label
from .checks_ttfb import ttfb_score

CSS_PATH = Path(__file__).with_name("report.css")


def esc(value) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def cls_of(score: int | None) -> str:
    if score is None:
        return "none"
    if score >= 80:
        return "good"
    if score >= 60:
        return "mid"
    return "low"


def n(score) -> str:
    return "–" if score is None else str(int(score))


def _ranked(sites: list[dict]) -> list[dict]:
    return sorted(sites, key=lambda s: (s.get("rank") is None, s.get("rank") or 99))


def _leads_lags(primary: dict, sites: list[dict], cats: list[dict]) -> tuple[list[str], list[str]]:
    leads, lags = [], []
    for cat in cats:
        mine = primary["scores"].get(cat["id"])
        others = [s["scores"].get(cat["id"]) for s in sites if s is not primary and s["scores"].get(cat["id"]) is not None]
        if mine is None or not others:
            continue
        top = max(others)
        if mine >= top:
            leads.append(cat["label"])
        else:
            lags.append(f"{cat['label']} ({mine} vs {top})")
    return leads, lags


# --------------------------------------------------------------------------- bagian
def _hero(report: dict) -> str:
    meta, sites = report["meta"], report["sites"]
    primary = next((s for s in sites if s["role"] == "primary"), None)
    n_comp = sum(1 for s in sites if s["role"] == "competitor")
    name = esc(primary["name"]) if primary else "situs"
    if n_comp:
        dek = (f"{name} dibandingkan dengan {n_comp} kompetitor pada tujuh ukuran: Lighthouse, TTFB, SEO on-page, "
               "structured data, AEO, GEO, dan AIO. Skor 0–100, makin tinggi makin baik.")
    else:
        dek = (f"Audit mandiri {name} pada tujuh ukuran: Lighthouse, TTFB, SEO on-page, structured data, AEO, GEO, dan AIO. "
               "Tambahkan kompetitor di <code>targets.json</code> untuk membandingkan.")
    banner = ""
    if meta.get("mode") == "sample":
        banner = ('<div class="mode"><span><b>Data sampel.</b> Laporan ini dibuat dari server uji lokal untuk menguji '
                  'tampilan — bukan hasil pengukuran situs asli. Jalankan workflow di GitHub untuk data sebenarnya.</span></div>')
    return f"""
<header class="mast">
  <span><strong>seo-geo-audit</strong> · laporan audit visibilitas pencarian</span>
  <span>{esc(meta['generated_label'])}</span>
</header>
<section class="hero">
  <h1>{esc(meta['title'])}</h1>
  <p class="dek">{dek}</p>
  {banner}
</section>"""


def _board(report: dict) -> str:
    sites = report["sites"]
    rows = []
    for i, s in enumerate(_ranked(sites)):
        score = s.get("overall")
        cls = cls_of(score)
        marks = '<span class="mark">situs kita</span>' if s["role"] == "primary" else ""
        extra = ""
        if not s.get("reachable"):
            extra = f'<span class="why">Tidak dapat diakses: {esc((s.get("error") or "tanpa keterangan")[:90])}</span>'
        verdict = status_label(score) if score is not None else ("Tidak dapat diakses" if not s.get("reachable") else "–")
        bar = "" if score is None else f'<span class="meter"><i style="--v:{score}%;--i:{i}"></i></span>'
        if score is None:
            bar = '<span class="meter" aria-hidden="true"></span>'
        rows.append(f"""
  <li class="{cls}{' primary' if s['role'] == 'primary' else ''}">
    <span class="rank">{esc(s.get('rank') or '–')}</span>
    <div class="who">
      <span class="name">{esc(s['name'])}{marks}</span>
      <a class="url" href="{esc(s['url'])}" rel="noopener nofollow">{esc(s['host'])}</a>{extra}
    </div>
    {bar}
    <span class="big">{n(score)}<small>/100</small></span>
    <span class="verdict">{esc(verdict)}</span>
  </li>""")
    return f"""
<section class="section" id="peringkat">
  <h2>Peringkat keseluruhan</h2>
  <p class="lead">Total adalah rata-rata tertimbang tujuh kategori (lihat <a href="#metodologi">cara penilaian</a>): Lighthouse 20%, TTFB 15%, SEO on-page 15%, structured data 10%, AEO 10%, GEO 15%, AIO 15%.</p>
  <ol class="board">{''.join(rows)}
  </ol>
</section>"""


def _matrix(report: dict) -> str:
    cats, sites = report["categories"], report["sites"]
    head = ['<th scope="col">Kategori</th>']
    for s in sites:
        mine = '<br><small>situs kita</small>' if s["role"] == "primary" else ""
        head.append(f'<th scope="col">{esc(s["name"])}{mine}</th>')
    body_rows = []
    for cat in cats:
        vals = [s["scores"].get(cat["id"]) for s in sites]
        numeric = [v for v in vals if v is not None]
        best = max(numeric) if numeric else None
        cells = [f'<th scope="row">{esc(cat["label"])}<small>bobot {round(cat["weight"] * 100)}%</small></th>']
        for s, v in zip(sites, vals):
            if v is None:
                cells.append('<td class="none">–</td>')
                continue
            is_best = best is not None and v == best
            cls = cls_of(v) + (" best" if is_best else "")
            sr = '<span class="sr">terbaik di kategori ini: </span>' if is_best else ""
            dot = '<span class="dot" aria-hidden="true"></span>' if is_best else ""
            cells.append(f'<td class="{cls}"><div class="cell">{sr}{dot}<span class="n">{v}</span>'
                         f'<span class="b" aria-hidden="true"><i style="--v:{v}%"></i></span></div></td>')
        body_rows.append("      <tr>" + "".join(cells) + "</tr>")

    totals = [s.get("overall") for s in sites]
    numeric = [v for v in totals if v is not None]
    best_total = max(numeric) if numeric else None
    total_cells = ['<th scope="row">Skor total</th>']
    for s, v in zip(sites, totals):
        if v is None:
            total_cells.append('<td class="none">–</td>')
        else:
            cls = cls_of(v) + (" best" if best_total is not None and v == best_total else "")
            total_cells.append(f'<td class="{cls}"><div class="cell"><span class="n">{v}</span></div></td>')
    body_rows.append('      <tr class="total">' + "".join(total_cells) + "</tr>")

    return f"""
<section class="section" id="kategori">
  <h2>Skor per kategori</h2>
  <p class="lead">Sel berlatar kobalt dengan titik kecil adalah nilai terbaik pada kategori itu. Tanda “–” berarti data tidak tersedia (mis. Lighthouse gagal atau situs memblokir pengukuran).</p>
  <div class="tablewrap">
    <table class="matrix">
      <thead><tr>{''.join(head)}</tr></thead>
      <tbody>
{chr(10).join(body_rows)}
      </tbody>
    </table>
  </div>
</section>"""


def _opportunities_section(report: dict) -> str:
    sites, cats = report["sites"], report["categories"]
    primary = next((s for s in sites if s["role"] == "primary"), None)
    if not primary or not primary.get("reachable"):
        return ""
    opps = opportunities(primary, sites, cats)
    leads, lags = _leads_lags(primary, sites, cats)

    if primary.get("overall") is None:
        intro = "Situs utama belum bisa dinilai."
    else:
        parts = [f"<strong>{esc(primary['name'])}</strong> berada di peringkat {primary['rank']} dari "
                 f"{sum(1 for s in sites if s.get('rank'))} dengan skor total {primary['overall']} ({status_label(primary['overall']).lower()})."]
        if leads:
            parts.append(f"Unggul atau setara teratas di: {esc(', '.join(leads))}.")
        if lags:
            parts.append(f"Tertinggal di: {esc(', '.join(lags))}.")
        intro = " ".join(parts)

    items = []
    for o in opps[:12]:
        already = (f'<span class="already">Sudah dilakukan kompetitor: {esc(", ".join(o["competitors_pass"]))}</span>'
                   if o["competitors_pass"] else "")
        pts = f'+{o["lost"]} poin' if o["lost"] > 0 else "penyempurnaan"
        items.append(f"""
    <li>
      <span class="t">{esc(o['label'])} <span class="cat">· {esc(o['cat'])}</span></span>
      <span class="pts">{esc(pts)}</span>
      <span class="d">{esc(o['detail'])}</span>
      {already}
    </li>""")
    if not items:
        items.append('<li><span class="t">Tidak ada temuan yang perlu dibenahi</span></li>')

    return f"""
<section class="section" id="peluang">
  <h2>Yang perlu dibenahi</h2>
  <p class="lead">{intro} Urutan berdasarkan poin yang bisa diraih kembali di kategori masing-masing.</p>
  <ol class="opps">{''.join(items)}
  </ol>
</section>"""


def _ttfb_section(report: dict) -> str:
    sites = report["sites"]
    medians = [s["ttfb"]["median_ms"] for s in sites if s["ttfb"].get("median_ms") is not None]
    rows = []
    scale = 2500
    if medians:
        scale = max(2000, int(math.ceil(max(medians) / 500.0) * 500))
    z1, z2 = 800 / scale * 100, 1800 / scale * 100
    for s in sites:
        ttfb = s.get("ttfb") or {}
        med = ttfb.get("median_ms")
        if med is None:
            rows.append(f"""
  <div class="ttfb-row none">
    <div class="who3">{esc(s['name'])}<small>{esc(s['host'])}</small></div>
    <div class="ttfb-track" aria-hidden="true"></div>
    <div class="ttfb-val">–<small>tidak ada respons sukses</small></div>
  </div>""")
            continue
        score = ttfb_score(med)
        cls = cls_of(score)
        width = min(100.0, med / scale * 100)
        samples = [x["ttfb_ms"] for x in ttfb.get("samples", []) if x.get("ttfb_ms") is not None]
        sample_txt = " · ".join(str(v) for v in samples)
        cache = s.get("http", {}).get("cache", "")
        rows.append(f"""
  <div class="ttfb-row {cls}">
    <div class="who3">{esc(s['name'])}<small>{esc(s['host'])}</small></div>
    <div class="ttfb-track" role="img" aria-label="TTFB median {med} milidetik untuk {esc(s['name'])}">
      <span class="zone" style="left:0">baik</span>
      <span class="zone" style="left:{z1:.1f}%">waspada</span>
      <span class="zone" style="left:{z2:.1f}%">perlu perbaikan</span>
      <span class="tick" style="left:{z1:.1f}%"></span>
      <span class="tick" style="left:{z2:.1f}%"></span>
      <span class="bar" style="--v:{width:.1f}%"></span>
    </div>
    <div class="ttfb-val">{med} ms<small>sampel: {sample_txt} ms</small></div>
  </div>""")
    return f"""
<section class="section" id="ttfb">
  <h2>Kecepatan respons (TTFB)</h2>
  <p class="lead">Batang menunjukkan TTFB median dari {report['meta']['samples']} permintaan berjeda {report['meta']['gap']} detik. Batas zona mengikuti anjuran umum: ≤ 0,8 detik baik, 0,8–1,8 detik waspada, di atas 1,8 detik perlu perbaikan.</p>
  <div class="legend" aria-hidden="true">
    <span><i style="background:var(--good-wash)"></i>baik (≤ 0,8 dtk)</span>
    <span><i style="background:var(--mid-wash)"></i>waspada (0,8–1,8 dtk)</span>
    <span><i style="background:var(--low-wash)"></i>perlu perbaikan (&gt; 1,8 dtk)</span>
    <span><i style="background:var(--good)"></i>median situs</span>
  </div>
  {''.join(rows)}
  <p class="note" style="margin-top:14px">Info cache diambil dari header respons terakhir: {esc(', '.join(f"{s['name']}: {s['http'].get('cache') or 'tidak ada header cache'}" for s in sites if s.get('reachable')) or '–')}.</p>
</section>"""


def _lighthouse_section(report: dict) -> str:
    sites = [s for s in report["sites"] if s.get("lighthouse")]
    if not sites:
        return """
<section class="section" id="lighthouse">
  <h2>Lighthouse</h2>
  <p class="empty">Data Lighthouse tidak ada di laporan ini. Jalankan <code>node lh_run.mjs</code> dengan Chrome (atau lewat workflow GitHub Actions) sebelum <code>audit.py</code>.</p>
</section>"""
    rows = []
    details = []
    for s in sites:
        lh = s["lighthouse"]
        sc = lh["scores"]
        m = lh["metrics"]
        def cell(key):
            return f'<td class="num {cls_of(sc.get(key))}">{n(sc.get(key))}</td>'
        lcp = m.get("largest-contentful-paint", {}).get("display", "–")
        cls_v = m.get("cumulative-layout-shift", {}).get("display", "–")
        tbt = m.get("total-blocking-time", {}).get("display", "–")
        rows.append(
            f'<tr><th scope="row">{esc(s["name"])}<small style="display:block;font-weight:400;color:var(--muted)">{esc(s["host"])}</small></th>'
            + cell("performance") + cell("seo") + cell("accessibility") + cell("best-practices")
            + f'<td class="num">{esc(lcp)}</td><td class="num">{esc(cls_v)}</td><td class="num">{esc(tbt)}</td></tr>'
        )
        issues = lh.get("opportunities") or []
        if issues:
            lis = "".join(f"<li>{esc(i['title'])} — <span>{esc(i.get('display') or '')}</span>"
                          + (f" (hemat ±{i['savings_ms']} ms)" if i.get("savings_ms") else "") + "</li>" for i in issues)
        else:
            lis = "<li>Tidak ada peluang optimasi besar yang dilaporkan.</li>"
        details.append(f"""
  <details class="site-det">
    <summary><span class="who2">{esc(s['name'])}</span><span class="sum-score {cls_of(sc.get('performance'))}">Perf {n(sc.get('performance'))}</span></summary>
    <ul class="lh-issues">{lis}</ul>
  </details>""")
    return f"""
<section class="section" id="lighthouse">
  <h2>Lighthouse (mobile)</h2>
  <p class="lead">Empat skor kategori Lighthouse dan tiga metrik Core Web Vitals versi lab. Kolom LCP, CLS, dan TBT diambil langsung dari laporan Lighthouse.</p>
  <div class="tablewrap">
    <table class="data">
      <thead><tr><th scope="col">Situs</th><th scope="col">Performance</th><th scope="col">SEO</th><th scope="col">Accessibility</th><th scope="col">Best Practices</th><th scope="col">LCP</th><th scope="col">CLS</th><th scope="col">TBT</th></tr></thead>
      <tbody>{''.join(rows)}</tbody>
    </table>
  </div>
  {''.join(details)}
</section>"""


def _profile_section(report: dict) -> str:
    cats, sites = report["categories"], report["sites"]
    rows = []
    for s in sites:
        if not s.get("reachable"):
            rows.append(f'<tr><th scope="row">{esc(s["name"])}</th><td class="txt" colspan="6">Tidak dapat diakses — {esc((s.get("error") or "")[:120])}</td></tr>')
            continue
        res = s.get("resources") or {}
        llms = res.get("llms") or {}
        full = res.get("llms_full") or {}
        sm = res.get("sitemap") or {}
        robots = res.get("robots") or {}
        ai_allowed = sum(1 for name in ("GPTBot", "OAI-SearchBot", "ChatGPT-User", "PerplexityBot", "ClaudeBot", "Google-Extended", "Applebot-Extended", "CCBot")
                         if _bot_ok(robots, name))
        def size_str(item):
            if item.get("status") != 200 or not item.get("bytes"):
                return "tidak ada"
            b = item["bytes"]
            return f"{b / 1024:.1f} KB".replace(".", ",") if b >= 1024 else f"{b} B"
        page = s.get("page") or {}
        http = s.get("http") or {}
        rows.append(f"""
      <tr>
        <th scope="row">{esc(s['name'])}{' <span class="mark" style="font-size:.7rem;background:var(--good);color:#fff;padding:1px 7px;border-radius:99px">kita</span>' if s['role'] == 'primary' else ''}
          <small style="display:block;font-weight:400;color:var(--muted)">HTTP {esc(http.get('status'))} · {http.get('bytes', 0) / 1024:.0f} KB · {esc(http.get('cache') or 'tanpa header cache')}</small></th>
        <td class="txt"><b>{esc(page.get('title') or 'tanpa title')}</b><br>{esc(page.get('description') or 'tanpa meta description')}</td>
        <td class="num">{page.get('words', 0)}<br><small>kata</small></td>
        <td class="num">{esc(size_str(llms))}</td>
        <td class="num">{esc(size_str(full))}</td>
        <td class="num">{esc(str(sm.get('count', 0)) + ' URL') if sm.get('found') else 'tidak ada'}</td>
        <td class="num {cls_of(round(ai_allowed / 8 * 100))}">{ai_allowed}/8</td>
      </tr>""")
    return f"""
<section class="section" id="profil">
  <h2>Profil halaman yang diaudit</h2>
  <p class="lead">Ringkasan isi beranda dan berkas pendukung yang dibaca mesin. Teks diambil dari HTML mentah (tanpa JavaScript) — sama seperti yang dilihat crawler.</p>
  <div class="tablewrap">
    <table class="data" style="min-width:820px">
      <thead><tr><th scope="col">Situs</th><th scope="col" style="text-align:left">Title &amp; meta description</th><th scope="col">Konten</th><th scope="col">llms.txt</th><th scope="col">llms-full.txt</th><th scope="col">Sitemap</th><th scope="col">Bot AI diizinkan</th></tr></thead>
      <tbody>{''.join(rows)}</tbody>
    </table>
  </div>
</section>"""


def _bot_ok(robots: dict, bot: str) -> bool:
    from .site import bot_allowed
    if not robots.get("present"):
        return True
    return bot_allowed(robots.get("groups") or [], bot, "/")


STATUS_TEXT = {"lulus": "Lulus", "sebagian": "Sebagian", "gagal": "Gagal"}


def _checks_table(checks: list[dict]) -> str:
    rows = []
    for c in checks:
        st = "lulus" if c["ratio"] >= 0.999 else ("sebagian" if c["ratio"] > 0 else "gagal")
        cls = {"lulus": "good", "sebagian": "mid", "gagal": "low"}[st]
        wt = c["weight"]
        wt_txt = f"{wt:g}"
        rows.append(f'<tr><td class="st {cls}">{STATUS_TEXT[st]}</td><td class="lbl">{esc(c["label"])}</td>'
                    f'<td class="wt">{esc(wt_txt)}</td><td class="dt">{esc(c["detail"] or "–")}</td></tr>')
    return f"""
<table class="checks">
  <thead><tr><th scope="col">Status</th><th scope="col">Pemeriksaan</th><th scope="col" style="text-align:right">Bobot</th><th scope="col">Keterangan</th></tr></thead>
  <tbody>{''.join(rows)}</tbody>
</table>"""


def _details_section(report: dict) -> str:
    sites, cats = report["sites"], report["categories"]
    blocks = []
    for cat in cats:
        cid = cat["id"]
        det = []
        for s in _ranked(sites):
            score = s["scores"].get(cid)
            checks = s["checks"].get(cid)
            if checks is None:
                det.append(f'<details class="site-det"><summary><span class="who2">{esc(s["name"])}</span>'
                           f'<span class="sum-score nodata">tidak ada data</span></summary></details>')
                continue
            det.append(f"""
  <details class="site-det">
    <summary><span class="who2">{esc(s['name'])}{' (kita)' if s['role'] == 'primary' else ''}</span><span class="sum-score {cls_of(score)}">{n(score)} / 100</span></summary>
    {_checks_table(checks)}
  </details>""")
        blocks.append(f"""
<article class="cat" id="detail-{cid}">
  <h3>{esc(cat['label'])} <span class="w">bobot {round(cat['weight'] * 100)}%</span></h3>
  <p>{esc(cat['desc'])}</p>
  {''.join(det)}
</article>""")
    return f"""
<section class="section" id="detail">
  <h2>Detail pemeriksaan</h2>
  <p class="lead">Buka nama situs untuk melihat tiap butir pemeriksaan: status, bobot di dalam kategori, dan keterangan angka yang terbaca. “Sebagian” berarti memenuhi sebagian kriteria (misalnya meta description ada tetapi panjangnya di luar rentang ideal).</p>
  {''.join(blocks)}
</section>"""


def _methodology(report: dict) -> str:
    meta, cats = report["meta"], report["categories"]
    rows = "".join(
        f'<div class="row"><b>{esc(c["label"])}</b><em>{round(c["weight"] * 100)}%</em><span>{esc(c["desc"])}</span></div>'
        for c in cats
    )
    return f"""
<section class="section" id="metodologi">
  <h2>Cara penilaian</h2>
  <p class="lead">Setiap kategori berisi butir pemeriksaan berbobot yang dijumlahkan menjadi skor 0–100. Skor total adalah rata-rata tertimbang kategori yang datanya tersedia; bila Lighthouse tidak jalan untuk sebuah situs, bobotnya dibagi ke kategori lain dan kolomnya ditandai “–”.</p>
  <div class="method">
    {rows}
  </div>
  <ul>
    <li><b>Cakupan:</b> hanya beranda tiap situs (satu URL per situs). Halaman produk/artikel tidak dirayapi.</li>
    <li><b>Pengukuran:</b> Lighthouse mobile {esc('dijalankan oleh Lighthouse ' + (next((s['lighthouse'].get('lighthouse_version') for s in report['sites'] if s.get('lighthouse')), '') or '—'))}. TTFB dari lokasi runner GitHub Actions; lokasi dapat memengaruhi angka absolut, jadi bandingkan tertib antar-situs pada laporan yang sama.</li>
    <li><b>Konten:</b> HTML diambil tanpa mengeksekusi JavaScript. Skor GEO/AEO/AIO adalah heuristik berbasis aturan umum — bukan alat resmi Google atau OpenAI.</li>
    <li><b>Situs yang tidak dapat diakses:</b> bila sebuah situs memblokir runner (403/429), situs ditandai “tidak dapat diakses” dan tidak diberi peringkat. Coba lagi di run berikutnya.</li>
    <li><b>Etika crawl:</b> hanya permintaan GET publik (kurang dari 12 per situs), berurutan, dengan jeda; tidak ada login atau pengiriman form.</li>
  </ul>
</section>"""


def render(report: dict, inline: bool = True) -> str:
    meta = report["meta"]
    css = CSS_PATH.read_text(encoding="utf-8")
    body = "\n".join([
        _hero(report),
        _board(report),
        _matrix(report),
        _opportunities_section(report),
        _ttfb_section(report),
        _lighthouse_section(report),
        _profile_section(report),
        _details_section(report),
        _methodology(report),
    ])
    return f"""<!doctype html>
<html lang="id">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow">
<title>{esc(meta['title'])} — {esc(meta['generated_label'])}</title>
<style>
{css}
</style>
</head>
<body>
<div class="wrap">
{body}
<footer class="foot">
  <span>Dibuat otomatis oleh <strong>seo-geo-audit</strong> · {esc(meta['generated_at'])}</span>
  <span>Laporan interaktif lengkap ada di folder <code>report/</code> dan artifact GitHub Actions.</span>
</footer>
</div>
</body>
</html>
"""

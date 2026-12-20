"""Perakit laporan HTML mandiri (CSS inline, tanpa aset eksternal)."""
from __future__ import annotations

import html
import math
from pathlib import Path

from .report_md import lighthouse_brief, opportunities, norm_lang, cat_label, cat_desc
from .checks_ttfb import ttfb_score

CSS_PATH = Path(__file__).with_name("report.css")

# Bahasa kerangka laporan untuk render yang sedang berjalan ("id" atau "en").
# Label & detail butir pemeriksaan berasal dari mesin audit dan tetap berbahasa Indonesia.
_LANG = "id"

LANG_SWITCH = (
    "<script>(function(){try{var k='sga-lang',p=location.pathname,en=/\\.en\\.html$/.test(p);"
    "var w=localStorage.getItem(k)||((navigator.language||'id').toLowerCase().indexOf('id')===0?'id':'en');"
    "if((w==='en')!==en){location.replace(en?p.replace(/\\.en\\.html$/,'.html')+location.search"
    ":p.replace(/\\.html$/,'.en.html')+location.search);}}catch(e){}})();</script>"
)


def tr(id_text: str, en_text: str) -> str:
    """Teks kerangka laporan sesuai bahasa aktif."""
    return en_text if _LANG == "en" else id_text


def status_label(score) -> str:
    from .scoring import status_of
    return {
        "kering": tr("Baik", "Good"),
        "waspada": tr("Cukup", "Fair"),
        "lembap": tr("Perlu perbaikan", "Needs work"),
        "kosong": tr("Tidak ada data", "No data"),
    }[status_of(score)]


def _lang_switch() -> str:
    cur = _LANG
    cur_id = " aria-current='true'" if cur == "id" else ""
    cur_en = " aria-current='true'" if cur == "en" else ""
    return (
        '<span class="lang">'
        f'<a href="index.html" hreflang="id" lang="id"{cur_id}'
        " onclick=\"try{localStorage.setItem('sga-lang','id')}catch(e){}\">ID</a>"
        f'<a href="index.en.html" hreflang="en" lang="en"{cur_en}'
        " onclick=\"try{localStorage.setItem('sga-lang','en')}catch(e){}\">EN</a>"
        "</span>"
    )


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


def _own(site: dict, sites: list[dict]) -> bool:
    """Tandai situs utama sebagai 'kita' hanya bila laporan membandingkan lebih dari satu situs."""
    return site.get("role") == "primary" and len(sites) > 1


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
        name = cat_label(cat, _LANG)
        if mine >= top:
            leads.append(name)
        else:
            lags.append(f"{name} ({mine} vs {top})")
    return leads, lags


# --------------------------------------------------------------------------- bagian
def _hero(report: dict) -> str:
    meta, sites = report["meta"], report["sites"]
    primary = next((s for s in sites if s["role"] == "primary"), None)
    n_comp = sum(1 for s in sites if s["role"] == "competitor")
    name = esc(primary["name"]) if primary else tr("situs", "site")
    if n_comp:
        dek = tr(
            f"{name} dibandingkan dengan {n_comp} kompetitor pada tujuh ukuran: Lighthouse, TTFB, SEO on-page, "
            "structured data, AEO, GEO, dan AIO. Skor 0–100, makin tinggi makin baik.",
            f"{name} compared with {n_comp} competitor{'s' if n_comp != 1 else ''} across seven measures: Lighthouse, TTFB, "
            "on-page SEO, structured data, AEO, GEO, and AIO. Scores run 0–100; higher is better.",
        )
    else:
        dek = tr(
            f"Audit mandiri {name} pada tujuh ukuran: Lighthouse, TTFB, SEO on-page, structured data, AEO, GEO, dan AIO. "
            "Tambahkan kompetitor di <code>targets.json</code> untuk membandingkan.",
            f"Standalone audit of {name} across seven measures: Lighthouse, TTFB, on-page SEO, structured data, AEO, GEO, and AIO. "
            "Add competitors in <code>targets.json</code> to compare.",
        )
    banner = ""
    if meta.get("mode") == "sample":
        banner = tr(
            '<div class="mode"><span><b>Data sampel.</b> Laporan ini dibuat dari server uji lokal untuk menguji '
            'tampilan — bukan hasil pengukuran situs asli. Jalankan workflow di GitHub untuk data sebenarnya.</span></div>',
            '<div class="mode"><span><b>Sample data.</b> This report was generated from a local test server to check the '
            'layout — it is not a measurement of real sites. Run the workflow on GitHub for real data.</span></div>',
        )
    for s in sites:
        v = s.get("variant")
        if s.get("reachable") and v:
            tail = ""
            if (s.get("variant_retry") or {}).get("got_html"):
                tail = tr(" Konten di bawah dinilai dari HTML yang diambil ulang dengan URL unik (cache-buster).",
                          " The content below is scored from the HTML fetched again with a unique URL (cache-buster).")
            banner += tr(
                f'<div class="mode"><span><b>Varian cache tertukar.</b> {esc(s["name"])} mengirim '
                f'<code>{esc(v.get("content_type", "")[:40])}</code> ({int(v.get("bytes", 0))} B) ke permintaan '
                f'<code>Accept: text/html</code>.{tail} Ini masalah di server/cache situs, bukan di alat audit.</span></div>',
                f'<div class="mode"><span><b>Cache served the wrong variant.</b> {esc(s["name"])} returned '
                f'<code>{esc(v.get("content_type", "")[:40])}</code> ({int(v.get("bytes", 0))} B) for an '
                f'<code>Accept: text/html</code> request.{tail} This is a server/cache issue, not an audit-tool issue.</span></div>',
            )
    return f"""
<header class="mast">
  <span><strong>seo-geo-audit</strong> · {tr("laporan audit visibilitas pencarian", "search visibility audit report")}</span>
  {_lang_switch()}
  <span>{esc(meta['generated_label'])}</span>
</header>
<section class="hero">
  <h1>{esc(report_title(report, _LANG))}</h1>
  <p class="dek">{dek}</p>
  {banner}
</section>"""


def _board(report: dict) -> str:
    sites = report["sites"]
    rows = []
    for i, s in enumerate(_ranked(sites)):
        score = s.get("overall")
        cls = cls_of(score)
        marks = f'<span class="mark">{tr("situs kita", "our site")}</span>' if _own(s, sites) else ""
        extra = ""
        if not s.get("reachable"):
            extra = (f'<span class="why">{tr("Tidak dapat diakses", "Unreachable")}: '
                     f'{esc((s.get("error") or tr("tanpa keterangan", "no details"))[:90])}</span>')
            brief = lighthouse_brief(s)
            if brief:
                extra += (f'<span class="why">{tr("Lighthouse tetap terukur", "Lighthouse still ran")}: '
                          f'{esc(brief)} — {tr("tidak dihitung ke total karena kategori lain tidak tersedia", "not counted in the total because the other categories are unavailable")}</span>')
        verdict = (status_label(score) if score is not None
                   else (tr("Tidak dapat diakses", "Unreachable") if not s.get("reachable") else "–"))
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
  <h2>{tr("Peringkat keseluruhan", "Overall ranking")}</h2>
  <p class="lead">{tr('Total adalah rata-rata tertimbang tujuh kategori (lihat <a href="#metodologi">cara penilaian</a>): Lighthouse 20%, TTFB 15%, SEO on-page 15%, structured data 10%, AEO 10%, GEO 15%, AIO 15%.', 'The total is the weighted average of seven categories (see <a href="#metodologi">how scoring works</a>): Lighthouse 20%, TTFB 15%, on-page SEO 15%, structured data 10%, AEO 10%, GEO 15%, AIO 15%.')}</p>
  <ol class="board">{''.join(rows)}
  </ol>
</section>"""


def _matrix(report: dict) -> str:
    cats, sites = report["categories"], report["sites"]
    head = ['<th scope="col">Kategori</th>']
    for s in sites:
        mine = f'<br><small>{tr("situs kita", "our site")}</small>' if _own(s, sites) else ""
        head.append(f'<th scope="col">{esc(s["name"])}{mine}</th>')
    body_rows = []
    for cat in cats:
        vals = [s["scores"].get(cat["id"]) for s in sites]
        numeric = [v for v in vals if v is not None]
        best = max(numeric) if numeric else None
        cells = [f'<th scope="row">{esc(cat_label(cat, _LANG))}<small>{tr("bobot", "weight")} {round(cat["weight"] * 100)}%</small></th>']
        for s, v in zip(sites, vals):
            if v is None:
                cells.append('<td class="none">–</td>')
                continue
            is_best = best is not None and v == best
            cls = cls_of(v) + (" best" if is_best else "")
            sr = f'<span class="sr">{tr("terbaik di kategori ini", "best in this category")}: </span>' if is_best else ""
            dot = '<span class="dot" aria-hidden="true"></span>' if is_best else ""
            cells.append(f'<td class="{cls}"><div class="cell">{sr}{dot}<span class="n">{v}</span>'
                         f'<span class="b" aria-hidden="true"><i style="--v:{v}%"></i></span></div></td>')
        body_rows.append("      <tr>" + "".join(cells) + "</tr>")

    totals = [s.get("overall") for s in sites]
    numeric = [v for v in totals if v is not None]
    best_total = max(numeric) if numeric else None
    total_cells = [f'<th scope="row">{tr("Skor total", "Overall score")}</th>']
    for s, v in zip(sites, totals):
        if v is None:
            total_cells.append('<td class="none">–</td>')
        else:
            cls = cls_of(v) + (" best" if best_total is not None and v == best_total else "")
            total_cells.append(f'<td class="{cls}"><div class="cell"><span class="n">{v}</span></div></td>')
    body_rows.append('      <tr class="total">' + "".join(total_cells) + "</tr>")

    return f"""
<section class="section" id="kategori">
  <h2>{tr("Skor per kategori", "Scores by category")}</h2>
  <p class="lead">{tr("Sel berlatar kobalt dengan titik kecil adalah nilai terbaik pada kategori itu. Tanda “–” berarti data tidak tersedia (mis. Lighthouse gagal atau situs memblokir pengukuran).", "The cobalt cell with a small dot marks the best value in that category. A dash “–” means data is unavailable (e.g. Lighthouse failed or the site blocked measurement).")}</p>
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
        intro = tr("Situs utama belum bisa dinilai.", "The main site could not be scored yet.")
    else:
        parts = [tr(
            f"<strong>{esc(primary['name'])}</strong> berada di peringkat {primary['rank']} dari "
            f"{sum(1 for s in sites if s.get('rank'))} dengan skor total {primary['overall']} ({status_label(primary['overall']).lower()}).",
            f"<strong>{esc(primary['name'])}</strong> ranks {primary['rank']} of "
            f"{sum(1 for s in sites if s.get('rank'))} with an overall score of {primary['overall']} ({status_label(primary['overall']).lower()}).",
        )]
        if leads:
            parts.append(tr(f"Unggul atau setara teratas di: {esc(', '.join(leads))}.",
                            f"Leads or ties for top in: {esc(', '.join(leads))}."))
        if lags:
            parts.append(tr(f"Tertinggal di: {esc(', '.join(lags))}.", f"Trails in: {esc(', '.join(lags))}."))
        intro = " ".join(parts)

    items = []
    for o in opps[:12]:
        already = (f'<span class="already">{tr("Sudah dilakukan kompetitor", "Already done by competitors")}: '
                   f'{esc(", ".join(o["competitors_pass"]))}</span>' if o["competitors_pass"] else "")
        pts = (tr(f'+{o["lost"]} poin', f'+{o["lost"]} pts') if o["lost"] > 0
               else tr("penyempurnaan", "refinement"))
        cat_name = cat_label({"label": o["cat"], "label_en": o.get("cat_en")}, _LANG)
        items.append(f"""
    <li>
      <span class="t">{esc(o['label'])} <span class="cat">· {esc(cat_name)}</span></span>
      <span class="pts">{esc(pts)}</span>
      <span class="d">{esc(o['detail'])}</span>
      {already}
    </li>""")
    if not items:
        items.append(f'<li><span class="t">{tr("Tidak ada temuan yang perlu dibenahi", "No findings to fix")}</span></li>')

    return f"""
<section class="section" id="peluang">
  <h2>{tr("Yang perlu dibenahi", "What to fix")}</h2>
  <p class="lead">{intro} {tr("Urutan berdasarkan poin yang bisa diraih kembali di kategori masing-masing.", "Ordered by the points that can be recovered in each category.")}</p>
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
    <div class="ttfb-val">–<small>{tr("tidak ada respons sukses", "no successful response")}</small></div>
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
    <div class="ttfb-track" role="img" aria-label="{tr(f'TTFB median {med} milidetik untuk', f'median TTFB {med} milliseconds for')} {esc(s['name'])}">
      <span class="zone" style="left:0">{tr("baik", "good")}</span>
      <span class="zone" style="left:{z1:.1f}%">{tr("waspada", "watch")}</span>
      <span class="zone" style="left:{z2:.1f}%">{tr("perlu perbaikan", "needs work")}</span>
      <span class="tick" style="left:{z1:.1f}%"></span>
      <span class="tick" style="left:{z2:.1f}%"></span>
      <span class="bar" style="--v:{width:.1f}%"></span>
    </div>
    <div class="ttfb-val">{med} ms<small>{tr("sampel", "samples")}: {sample_txt} ms</small></div>
  </div>""")
    n_req, gap = report['meta']['samples'], report['meta']['gap']
    cache_txt = esc(', '.join(
        f"{s['name']}: {s['http'].get('cache') or tr('tidak ada header cache', 'no cache header')}"
        for s in sites if s.get('reachable')) or '–')
    return f"""
<section class="section" id="ttfb">
  <h2>{tr("Kecepatan respons (TTFB)", "Response speed (TTFB)")}</h2>
  <p class="lead">{tr(
      f"Batang menunjukkan TTFB median dari {n_req} permintaan berjeda {gap} detik. Batas zona mengikuti anjuran umum: ≤ 0,8 detik baik, 0,8–1,8 detik waspada, di atas 1,8 detik perlu perbaikan.",
      f"Bars show the median TTFB of {n_req} spaced requests {gap} seconds apart. Zone limits follow common guidance: ≤ 0.8 s good, 0.8–1.8 s watch, above 1.8 s needs work.")}</p>
  <div class="legend" aria-hidden="true">
    <span><i style="background:var(--good-wash)"></i>{tr("baik (≤ 0,8 dtk)", "good (≤ 0.8 s)")}</span>
    <span><i style="background:var(--mid-wash)"></i>{tr("waspada (0,8–1,8 dtk)", "watch (0.8–1.8 s)")}</span>
    <span><i style="background:var(--low-wash)"></i>{tr("perlu perbaikan (&gt; 1,8 dtk)", "needs work (&gt; 1.8 s)")}</span>
    <span><i style="background:var(--good)"></i>{tr("median situs", "site median")}</span>
  </div>
  {''.join(rows)}
  <p class="note" style="margin-top:14px">{tr("Info cache diambil dari header respons terakhir", "Cache info comes from the last response headers")}: {cache_txt}.</p>
</section>"""


def _lighthouse_section(report: dict) -> str:
    sites = [s for s in report["sites"] if s.get("lighthouse")]
    if not sites:
        return """
<section class="section" id="lighthouse">
  <h2>Lighthouse</h2>
  <p class="empty">{tr("Data Lighthouse tidak ada di laporan ini. Jalankan <code>node lh_run.mjs</code> dengan Chrome (atau lewat workflow GitHub Actions) sebelum <code>audit.py</code>.", "This report has no Lighthouse data. Run <code>node lh_run.mjs</code> with Chrome (or via the GitHub Actions workflow) before <code>audit.py</code>.")}</p>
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
        partial = "" if s.get("reachable") else f' <sup title="{esc(tr("tidak dapat diakses", "unreachable"))}">†</sup>'
        rows.append(
            f'<tr><th scope="row">{esc(s["name"])}{partial}<small style="display:block;font-weight:400;color:var(--muted)">{esc(s["host"])}</small></th>'
            + cell("performance") + cell("seo") + cell("accessibility") + cell("best-practices")
            + f'<td class="num">{esc(lcp)}</td><td class="num">{esc(cls_v)}</td><td class="num">{esc(tbt)}</td></tr>'
        )
        issues = lh.get("opportunities") or []
        if issues:
            lis = "".join(f"<li>{esc(i['title'])} — <span>{esc(i.get('display') or '')}</span>"
                          + (tr(f" (hemat ±{i['savings_ms']} ms)", f" (save ≈{i['savings_ms']} ms)") if i.get("savings_ms") else "")
                          + "</li>" for i in issues)
        else:
            lis = f"<li>{tr('Tidak ada peluang optimasi besar yang dilaporkan.', 'No major optimisation opportunities reported.')}</li>"
        details.append(f"""
  <details class="site-det">
    <summary><span class="who2">{esc(s['name'])}</span><span class="sum-score {cls_of(sc.get('performance'))}">Perf {n(sc.get('performance'))}</span></summary>
    <ul class="lh-issues">{lis}</ul>
  </details>""")
    partial_sites = [s for s in sites if not s.get("reachable")]
    partial_note = ""
    if partial_sites:
        names = ", ".join(esc(s["name"]) for s in partial_sites)
        partial_note = (f'<p class="note" style="margin-top:12px">† {tr("Halaman utama situs ini tidak dapat diambil runner untuk pemeriksaan konten, tetapi Lighthouse berhasil memuatnya. Skor Lighthouse-nya tetap ditampilkan di sini dan kolom kategori Lighthouse di matriks terisi; total tidak dihitung karena kategori lain tidak tersedia.", "The runner could not fetch this site’s homepage for the content checks, but Lighthouse did load it. Its Lighthouse scores are still shown here and the Lighthouse column in the matrix is filled; the total is not computed because the other categories are unavailable.")} ({names})</p>')
    return f"""
<section class="section" id="lighthouse">
  <h2>Lighthouse (mobile)</h2>
  <p class="lead">{tr("Empat skor kategori Lighthouse dan tiga metrik Core Web Vitals versi lab. Kolom LCP, CLS, dan TBT diambil langsung dari laporan Lighthouse.", "Four Lighthouse category scores and three lab Core Web Vitals metrics. The LCP, CLS, and TBT columns come straight from the Lighthouse report.")}</p>
  <div class="tablewrap">
    <table class="data">
      <thead><tr><th scope="col">{tr("Situs", "Site")}</th><th scope="col">Performance</th><th scope="col">SEO</th><th scope="col">Accessibility</th><th scope="col">Best Practices</th><th scope="col">LCP</th><th scope="col">CLS</th><th scope="col">TBT</th></tr></thead>
      <tbody>{''.join(rows)}</tbody>
    </table>
  </div>
  {partial_note}
  {''.join(details)}
</section>"""


def _profile_section(report: dict) -> str:
    cats, sites = report["categories"], report["sites"]
    rows = []
    for s in sites:
        if not s.get("reachable"):
            rows.append(f'<tr><th scope="row">{esc(s["name"])}</th><td class="txt" colspan="6">{tr("Tidak dapat diakses", "Unreachable")} — {esc((s.get("error") or "")[:120])}</td></tr>')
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
                return tr("tidak ada", "none")
            b = item["bytes"]
            return f"{b / 1024:.1f} KB".replace(".", ",") if b >= 1024 else f"{b} B"
        page = s.get("page") or {}
        http = s.get("http") or {}
        rows.append(f"""
      <tr>
        <th scope="row">{esc(s['name'])}{f' <span class="mark" style="font-size:.7rem;background:var(--good);color:#fff;padding:1px 7px;border-radius:99px">{tr("kita", "ours")}</span>' if _own(s, sites) else ''}
          <small style="display:block;font-weight:400;color:var(--muted)">HTTP {esc(http.get('status'))} · {esc(http.get('content_type') or '–')} · {http.get('bytes', 0) / 1024:.0f} KB · {esc(http.get('cache') or tr('tanpa header cache', 'no cache header'))}</small></th>
        <td class="txt"><b>{esc(page.get('title') or tr('tanpa title', 'no title'))}</b><br>{esc(page.get('description') or tr('tanpa meta description', 'no meta description'))}</td>
        <td class="num">{page.get('words', 0)}<br><small>{tr("kata", "words")}</small></td>
        <td class="num">{esc(size_str(llms))}</td>
        <td class="num">{esc(size_str(full))}</td>
        <td class="num">{esc(str(sm.get('count', 0)) + ' URL') if sm.get('found') else tr('tidak ada', 'none')}</td>
        <td class="num {cls_of(round(ai_allowed / 8 * 100))}">{ai_allowed}/8</td>
      </tr>""")
    return f"""
<section class="section" id="profil">
  <h2>{tr("Profil halaman yang diaudit", "Profile of the audited page")}</h2>
  <p class="lead">{tr("Ringkasan isi beranda dan berkas pendukung yang dibaca mesin. Teks diambil dari HTML mentah (tanpa JavaScript) — sama seperti yang dilihat crawler.", "Summary of the homepage content and the supporting files machines read. Text is taken from raw HTML (no JavaScript) — the same view a crawler gets.")}</p>
  <div class="tablewrap">
    <table class="data" style="min-width:820px">
      <thead><tr><th scope="col">{tr("Situs", "Site")}</th><th scope="col" style="text-align:left">Title &amp; meta description</th><th scope="col">{tr("Konten", "Content")}</th><th scope="col">llms.txt</th><th scope="col">llms-full.txt</th><th scope="col">Sitemap</th><th scope="col">{tr("Bot AI diizinkan", "AI bots allowed")}</th></tr></thead>
      <tbody>{''.join(rows)}</tbody>
    </table>
  </div>
</section>"""


def _bot_ok(robots: dict, bot: str) -> bool:
    from .site import bot_allowed
    if not robots.get("present"):
        return True
    return bot_allowed(robots.get("groups") or [], bot, "/")


def _status_text(st: str) -> str:
    return {"lulus": tr("Lulus", "Pass"), "sebagian": tr("Sebagian", "Partial"), "gagal": tr("Gagal", "Fail")}[st]


def _checks_table(checks: list[dict]) -> str:
    rows = []
    for c in checks:
        st = "lulus" if c["ratio"] >= 0.999 else ("sebagian" if c["ratio"] > 0 else "gagal")
        cls = {"lulus": "good", "sebagian": "mid", "gagal": "low"}[st]
        wt = c["weight"]
        wt_txt = f"{wt:g}"
        rows.append(f'<tr><td class="st {cls}">{_status_text(st)}</td><td class="lbl">{esc(c["label"])}</td>'
                    f'<td class="wt">{esc(wt_txt)}</td><td class="dt">{esc(c["detail"] or "–")}</td></tr>')
    return f"""
<table class="checks">
  <thead><tr><th scope="col">Status</th><th scope="col">{tr("Pemeriksaan", "Check")}</th><th scope="col" style="text-align:right">{tr("Bobot", "Weight")}</th><th scope="col">{tr("Keterangan", "Detail")}</th></tr></thead>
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
                           f'<span class="sum-score nodata">{tr("tidak ada data", "no data")}</span></summary></details>')
                continue
            det.append(f"""
  <details class="site-det">
    <summary><span class="who2">{esc(s['name'])}{tr(' (kita)', ' (ours)') if _own(s, sites) else ''}</span><span class="sum-score {cls_of(score)}">{n(score)} / 100</span></summary>
    {_checks_table(checks)}
  </details>""")
        blocks.append(f"""
<article class="cat" id="detail-{cid}">
  <h3>{esc(cat_label(cat, _LANG))} <span class="w">{tr("bobot", "weight")} {round(cat['weight'] * 100)}%</span></h3>
  <p>{esc(cat_desc(cat, _LANG))}</p>
  {''.join(det)}
</article>""")
    return f"""
<section class="section" id="detail">
  <h2>{tr("Detail pemeriksaan", "Check details")}</h2>
  <p class="lead">{tr("Buka nama situs untuk melihat tiap butir pemeriksaan: status, bobot di dalam kategori, dan keterangan angka yang terbaca. “Sebagian” berarti memenuhi sebagian kriteria (misalnya meta description ada tetapi panjangnya di luar rentang ideal).", "Open a site name to see every check: status, weight within the category, and the measured figures. “Partial” means some criteria are met (for example a meta description exists but its length is outside the ideal range).")}</p>
  {''.join(blocks)}
</section>"""


def _methodology(report: dict) -> str:
    meta, cats = report["meta"], report["categories"]
    rows = "".join(
        f'<div class="row"><b>{esc(cat_label(c, _LANG))}</b><em>{round(c["weight"] * 100)}%</em><span>{esc(cat_desc(c, _LANG))}</span></div>'
        for c in cats
    )
    lh_ver = esc('Lighthouse ' + (next((s['lighthouse'].get('lighthouse_version') for s in report['sites'] if s.get('lighthouse')), '') or '—'))
    return f"""
<section class="section" id="metodologi">
  <h2>{tr("Cara penilaian", "How scoring works")}</h2>
  <p class="lead">{tr("Setiap kategori berisi butir pemeriksaan berbobot yang dijumlahkan menjadi skor 0–100. Skor total adalah rata-rata tertimbang kategori yang datanya tersedia; bila Lighthouse tidak jalan untuk sebuah situs, bobotnya dibagi ke kategori lain dan kolomnya ditandai “–”.", "Each category holds weighted checks that add up to a 0–100 score. The overall score is the weighted average of the categories with data; if Lighthouse did not run for a site, its weight is shared across the other categories and its column is marked “–”.")}</p>
  <div class="method">
    {rows}
  </div>
  <ul>
    <li><b>{tr("Cakupan", "Scope")}:</b> {tr("hanya beranda tiap situs (satu URL per situs). Halaman produk/artikel tidak dirayapi.", "each site's homepage only (one URL per site). Product or article pages are not crawled.")}</li>
    <li><b>{tr("Pengukuran", "Measurement")}:</b> {tr("Lighthouse mobile", "Mobile Lighthouse")} ({lh_ver}). {tr("TTFB dari lokasi runner GitHub Actions; lokasi dapat memengaruhi angka absolut, jadi bandingkan tertib antar-situs pada laporan yang sama.", "TTFB is measured from the GitHub Actions runner's location; location can affect absolute numbers, so compare sites consistently within the same report.")}</li>
    <li><b>{tr("Konten", "Content")}:</b> {tr("HTML diambil tanpa mengeksekusi JavaScript. Skor GEO/AEO/AIO adalah heuristik berbasis aturan umum — bukan alat resmi Google atau OpenAI.", "HTML is fetched without executing JavaScript. GEO/AEO/AIO scores are rule-based heuristics — not official Google or OpenAI tools.")}</li>
    <li><b>{tr("Situs yang tidak dapat diakses", "Unreachable sites")}:</b> {tr("bila sebuah situs memblokir runner (403/429) atau permintaan HTTP gagal/timeout, situs ditandai “tidak dapat diakses” dan tidak diberi peringkat. Bila Lighthouse kebetulan masih berhasil memuat situs itu, skor Lighthouse-nya tetap ditampilkan (kategori Lighthouse terisi) tetapi tidak dihitung ke total. Coba lagi di run berikutnya.", "if a site blocks the runner (403/429) or the HTTP request fails/times out, it is marked “unreachable” and left unranked. If Lighthouse still managed to load it, its Lighthouse scores are shown (Lighthouse category filled) but not counted in the total. Try again on the next run.")}</li>
    <li><b>{tr("Etika crawl", "Crawl etiquette")}:</b> {tr("hanya permintaan GET publik (kurang dari 12 per situs), berurutan, dengan jeda; tidak ada login atau pengiriman form.", "public GET requests only (fewer than 12 per site), sequential, with pauses; no logins and no form submissions.")}</li>
  </ul>
</section>"""


def render(report: dict, inline: bool = True, lang: str = "id", switch: bool = False) -> str:
    """Rakit laporan HTML mandiri.

    lang="id" atau "en" memilih bahasa kerangka laporan. switch=True menambahkan
    tombol ID/EN dan skrip yang mengarahkan pengunjung ke index.html /
    index.en.html sesuai bahasa browser (dipakai bila kedua berkas tersedia).
    """
    global _LANG
    _LANG = norm_lang(lang)
    meta = report["meta"]
    title = report_title(report, _LANG)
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
    head_script = LANG_SWITCH if switch else ""
    return f"""<!doctype html>
<html lang="{_LANG}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow">
<title>{esc(title)} — {esc(meta['generated_label'])}</title>
{head_script}
<style>
{css}
</style>
</head>
<body>
<div class="wrap">
{body}
<footer class="foot">
  <span>{tr("Dibuat otomatis oleh", "Generated automatically by")} <strong>seo-geo-audit</strong> · {esc(meta['generated_at'])}</span>
  <span>{tr('Laporan interaktif lengkap ada di folder <code>report/</code> dan artifact GitHub Actions.', 'The full interactive report lives in the <code>report/</code> folder and the GitHub Actions artifact.')}</span>
</footer>
</div>
</body>
</html>
"""


def report_title(report: dict, lang: str = "id") -> str:
    """Judul laporan dalam bahasa yang diminta (meta.title_en bila ada)."""
    meta = report["meta"]
    return (meta.get("title_en") or meta["title"]) if norm_lang(lang) == "en" else meta["title"]

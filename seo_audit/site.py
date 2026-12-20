"""Pengumpulan data satu situs: sampel TTFB, HTML beranda, robots.txt, llms.txt, sitemap."""
from __future__ import annotations

import re
import statistics
import time
import xml.etree.ElementTree as ET
from urllib.parse import urljoin, urlsplit

from .http import cache_hint, fetch

# Bot AI / mesin jawaban yang relevan untuk visibilitas di ChatGPT, Perplexity,
# Google AI Overviews (Google-Extended), Claude, Bing/Copilot, Apple.
AI_BOTS = [
    ("GPTBot", "OpenAI (pelatihan & crawl)"),
    ("OAI-SearchBot", "ChatGPT Search"),
    ("ChatGPT-User", "ChatGPT saat pengguna meminta halaman"),
    ("PerplexityBot", "Perplexity"),
    ("ClaudeBot", "Claude / Anthropic"),
    ("Google-Extended", "Google AI (Gemini / AI Overviews)"),
    ("Applebot-Extended", "Apple Intelligence"),
    ("CCBot", "Common Crawl"),
]


def parse_robots(text: str):
    """Kembalikan (groups, sitemaps). groups = [{'agents': [...], 'rules': [('allow'|'disallow', path)]}]."""
    groups: list[dict] = []
    sitemaps: list[str] = []
    current = {"agents": [], "rules": []}
    in_rules = False

    def flush():
        nonlocal current
        if current["agents"]:
            groups.append(current)
        current = {"agents": [], "rules": []}

    for raw in (text or "").splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        key, value = (part.strip() for part in line.split(":", 1))
        key = key.lower()
        if key == "user-agent":
            if in_rules:
                flush()
                in_rules = False
            current["agents"].append(value.lower())
        elif key in ("allow", "disallow"):
            in_rules = True
            if value:
                current["rules"].append((key, value))
        elif key == "sitemap" and value:
            sitemaps.append(value)
    flush()
    return groups, sitemaps


def _rule_matches(pattern: str, path: str) -> bool:
    regex = re.escape(pattern).replace(r"\*", ".*")
    if regex.endswith(r"\$"):
        regex = regex[:-2] + "$"
    else:
        regex += ".*"
    try:
        return re.match("^" + regex, path) is not None
    except re.error:
        return False


def bot_allowed(groups: list[dict], bot: str, path: str = "/") -> bool:
    name = bot.lower()
    specific = [
        g for g in groups
        if any(agent != "*" and (name.startswith(agent) or agent in name) for agent in g["agents"])
    ]
    chosen = specific or [g for g in groups if "*" in g["agents"]]
    if not chosen:
        return True
    best: tuple[int, bool] | None = None
    for group in chosen:
        for kind, value in group["rules"]:
            if _rule_matches(value, path):
                score = len(value)
                allow = kind == "allow"
                if best is None or score > best[0] or (score == best[0] and allow):
                    best = (score, allow)
    return True if best is None else best[1]


def _local(tag: str) -> str:
    return tag.split("}", 1)[1] if "}" in tag else tag


def _extract_locs(xml_text: str) -> tuple[list[str], list[str]]:
    """Kembalikan (sitemap_children, page_urls)."""
    children: list[str] = []
    pages: list[str] = []
    try:
        root = ET.fromstring(xml_text.strip().encode("utf-8"))
    except Exception:
        return children, pages
    for elem in root.iter():
        if _local(elem.tag) == "sitemap":
            for child in elem:
                if _local(child.tag) == "loc" and child.text:
                    children.append(child.text.strip())
        elif _local(elem.tag) == "url":
            for child in elem:
                if _local(child.tag) == "loc" and child.text:
                    pages.append(child.text.strip())
    return children, pages


def _looks_like_sitemap(text: str) -> bool:
    head = text[:600].lower()
    return "<urlset" in head or "<sitemapindex" in head


def _is_html(resp) -> bool:
    """True bila respons adalah dokumen HTML (2xx, ada isi, content-type HTML atau isi diawali tag)."""
    if not resp or not resp.ok or not resp.body:
        return False
    ctype = (resp.headers.get("content-type") or "").lower()
    if "html" in ctype:
        return True
    if ctype:
        return False
    return resp.text.lstrip()[:200].lower().startswith(("<!doctype", "<html"))


def _cache_buster(url: str) -> str:
    """URL yang sama dengan satu parameter unik agar melewati cache halaman (seperti ?cb=...)."""
    parts = urlsplit(url)
    token = f"_sgaudit={int(time.time() * 1000)}"
    query = f"{parts.query}&{token}" if parts.query else token
    return parts._replace(query=query).geturl()


def collect(url: str, *, samples: int = 4, gap: float = 1.2, timeout: float = 25, log=None) -> tuple[dict, str]:
    """Ukur TTFB beberapa kali lalu ambil resource pendukung. Mengembalikan (data, html).

    Bila server menyajikan varian non-HTML (mis. cache LiteSpeed yang menyimpan versi
    text/markdown untuk URL beranda) ke klien ber-Accept: text/html, varian itu dicatat
    di "variant", lalu HTML diambil ulang sekali dengan URL ber-parameter unik supaya
    konten dinilai dari HTML sebenarnya, bukan dari varian yang tertukar.
    """
    ttfb_samples: list[dict] = []
    html_resp = None
    variant: dict | None = None
    for i in range(samples):
        if i:
            time.sleep(gap)
        resp = fetch(url, timeout=timeout)
        ctype = (resp.headers.get("content-type") or "").lower()
        ttfb_samples.append({
            "ttfb_ms": round(resp.ttfb * 1000) if resp.status else None,
            "status": resp.status,
            "bytes": len(resp.body),
            "ctype": ctype.split(";")[0][:40],
            "cache": cache_hint(resp.headers),
            "error": resp.error,
        })
        if _is_html(resp):
            html_resp = resp
        elif resp.ok and resp.body and variant is None:
            variant = {"content_type": ctype[:60], "bytes": len(resp.body), "sample": i + 1,
                       "cache": cache_hint(resp.headers)}
        if log:
            taken = f"{round(resp.ttfb * 1000)} ms" if resp.status else f"gagal ({resp.error[:60]})"
            log(f"  TTFB {i + 1}/{samples}: HTTP {resp.status or '-'} · {taken}"
                + (f" · {ctype.split(';')[0]}" if ctype else ""))

    retried = False
    retry_url = None
    if html_resp is None and variant is None and any(s["status"] for s in ttfb_samples):
        # Sukses HTTP tetapi tanpa content-type HTML — tetap coba sekali dengan URL unik.
        variant = {"content_type": ttfb_samples[0].get("ctype") or "(tanpa content-type)",
                   "bytes": ttfb_samples[0].get("bytes") or 0, "sample": 1, "cache": ttfb_samples[0].get("cache", "")}
    if variant is not None and (html_resp is None or not _is_html(html_resp)):
        retry_url = _cache_buster(url)
        if log:
            log(f"  varian non-HTML dari {url}: {variant['content_type']} {variant['bytes']} B — ambil ulang HTML dengan URL unik")
        r2 = fetch(retry_url, timeout=timeout,
                   headers={"Cache-Control": "no-cache", "Pragma": "no-cache"})
        retried = True
        if _is_html(r2):
            html_resp = r2
        else:
            if log:
                log(f"  HTML tetap tidak didapat ({r2.status or r2.error[:50]})")
    served_html = bool(html_resp is not None and _is_html(html_resp))
    good_ms = [s["ttfb_ms"] for s in ttfb_samples if s["status"] and s["ttfb_ms"] is not None]
    html = html_resp.text if served_html else ""
    # URL final untuk laporan: pakai URL asli bila HTML hanya didapat lewat parameter cache-buster.
    final_url = url if (not served_html or (retried and html_resp.url == retry_url)) else html_resp.url
    data: dict = {
        "url": url,
        "final_url": final_url,
        "content_type": ((html_resp.headers.get("content-type") or "") if served_html else "").split(";")[0][:60],
        "variant": variant,
        "variant_retry": {"used": retried, "got_html": bool(retried and served_html)},
        "status": html_resp.status if served_html else (ttfb_samples[-1]["status"] if ttfb_samples else 0),
        "error": "" if served_html else (ttfb_samples[-1]["error"] if ttfb_samples else "tidak ada respons"),
        "bytes": len(html_resp.body) if served_html else 0,
        "cache": cache_hint(html_resp.headers) if served_html else "",
        "encoding": html_resp.headers.get("content-encoding", "") if served_html else "",
        "server": html_resp.headers.get("server", "") if served_html else "",
        "redirects": html_resp.history if served_html else [],
        "ttfb": {
            "samples": ttfb_samples,
            "first_ms": ttfb_samples[0]["ttfb_ms"] if ttfb_samples else None,
            "median_ms": round(statistics.median(good_ms)) if good_ms else None,
            "min_ms": min(good_ms) if good_ms else None,
            "max_ms": max(good_ms) if good_ms else None,
        },
        "resources": {},
    }

    if not html_resp:
        return data, ""

    parts = urlsplit(final_url)
    origin = f"{parts.scheme}://{parts.netloc}"
    res = data["resources"]

    # robots.txt ------------------------------------------------------
    robots = fetch(origin + "/robots.txt", timeout=15)
    robots_text = robots.text if robots.ok else ""
    groups, sitemaps = parse_robots(robots_text)
    res["robots"] = {
        "url": origin + "/robots.txt",
        "status": robots.status,
        "bytes": len(robots.body),
        "groups": groups,
        "sitemaps": sitemaps,
        "present": robots.ok and bool(robots_text.strip()),
        "sitemap_declared": bool(sitemaps),
    }

    # llms.txt & llms-full.txt ---------------------------------------
    for key, fname in (("llms", "llms.txt"), ("llms_full", "llms-full.txt")):
        r = fetch(origin + "/" + fname, timeout=15, headers={
            "Accept": "text/plain, text/markdown;q=0.9, */*;q=0.5",
        })
        text = r.text if r.ok else ""
        res[key] = {
            "url": origin + "/" + fname,
            "status": r.status,
            "bytes": len(r.body),
            "is_html": text.lstrip()[:200].lower().startswith(("<!doctype", "<html")),
            "has_h1": bool(re.search(r"(?m)^#\s+\S", text[:2000])),
            "link_count": len(re.findall(r"\]\(https?://", text)),
        }

    # markdown negotiation --------------------------------------------
    md = fetch(final_url, timeout=20, headers={
        "Accept": "text/markdown, text/plain;q=0.9, text/html;q=0.2",
    })
    md_ctype = md.headers.get("content-type", "").lower()
    md_text = md.text if md.ok else ""
    md_is_markdown = bool(md.ok) and (
        "markdown" in md_ctype
        or (md_text and not md_text.lstrip().startswith("<") and re.search(r"(?m)^#\s+\S", md_text[:400]) is not None)
    )
    res["markdown"] = {
        "status": md.status,
        "content_type": md_ctype[:80],
        "bytes": len(md.body),
        "is_markdown": md_is_markdown,
        "vary": md.headers.get("vary", ""),
    }

    # sitemap ---------------------------------------------------------
    candidates: list[str] = list(sitemaps)
    for path in ("/sitemaps.xml", "/sitemap_index.xml", "/sitemap.xml", "/wp-sitemap.xml"):
        u = origin + path
        if u not in candidates:
            candidates.append(u)
    sitemap_info = {"found": False, "url": "", "count": 0, "sample": [], "status": 0, "children": 0}
    for cand in candidates[:6]:
        r = fetch(cand, timeout=20)
        if not r.ok or not r.body:
            continue
        text = r.text
        if not _looks_like_sitemap(text):
            continue
        children, pages = _extract_locs(text)
        for child_url in children[:6]:
            cr = fetch(child_url, timeout=20)
            if cr.ok and _looks_like_sitemap(cr.text):
                sitemap_info["children"] += 1
                _, child_pages = _extract_locs(cr.text)
                pages.extend(child_pages)
        pages = list(dict.fromkeys(pages))
        sitemap_info = {
            "found": True, "url": r.url, "status": r.status, "count": len(pages),
            "sample": pages[:5], "children": sitemap_info["children"],
        }
        break
    res["sitemap"] = sitemap_info
    return data, html

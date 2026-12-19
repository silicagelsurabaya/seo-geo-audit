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


def collect(url: str, *, samples: int = 4, gap: float = 1.2, timeout: float = 25, log=None) -> tuple[dict, str]:
    """Ukur TTFB beberapa kali lalu ambil resource pendukung. Mengembalikan (data, html)."""
    ttfb_samples: list[dict] = []
    html_resp = None
    for i in range(samples):
        if i:
            time.sleep(gap)
        resp = fetch(url, timeout=timeout)
        ttfb_samples.append({
            "ttfb_ms": round(resp.ttfb * 1000) if resp.status else None,
            "status": resp.status,
            "bytes": len(resp.body),
            "cache": cache_hint(resp.headers),
            "error": resp.error,
        })
        ctype = resp.headers.get("content-type", "").lower()
        if resp.ok and resp.body and ("html" in ctype or html_resp is None):
            html_resp = resp
        if log:
            taken = f"{round(resp.ttfb * 1000)} ms" if resp.status else f"gagal ({resp.error[:60]})"
            log(f"  TTFB {i + 1}/{samples}: HTTP {resp.status or '-'} · {taken}")

    good_ms = [s["ttfb_ms"] for s in ttfb_samples if s["status"] and s["ttfb_ms"] is not None]
    html = html_resp.text if html_resp else ""
    final_url = html_resp.url if html_resp else url
    data: dict = {
        "url": url,
        "final_url": final_url,
        "status": html_resp.status if html_resp else (ttfb_samples[-1]["status"] if ttfb_samples else 0),
        "error": "" if html_resp else (ttfb_samples[-1]["error"] if ttfb_samples else "tidak ada respons"),
        "bytes": len(html_resp.body) if html_resp else 0,
        "cache": cache_hint(html_resp.headers) if html_resp else "",
        "encoding": html_resp.headers.get("content-encoding", "") if html_resp else "",
        "server": html_resp.headers.get("server", "") if html_resp else "",
        "redirects": html_resp.history if html_resp else [],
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

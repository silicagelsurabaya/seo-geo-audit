"""Ringkasan satu halaman HTML: metadata, heading, tautan, gambar, dan JSON-LD."""
from __future__ import annotations

import datetime as _dt
import json
import re
from urllib.parse import urlsplit

from .dom import Node, norm_text, parse_html, word_count

ORG_TYPES = {"Organization", "LocalBusiness", "Corporation", "OnlineBusiness"}
WEBPAGE_TYPES = {
    "WebPage", "CollectionPage", "ItemPage", "AboutPage", "ContactPage",
    "ProfilePage", "SearchResultsPage", "FAQPage", "QAPage",
}
SKIP_FLOW = {"script", "style", "noscript", "template", "svg", "nav", "footer", "aside", "form"}
SOCIAL_HOSTS = (
    "facebook.com", "instagram.com", "twitter.com", "x.com", "youtube.com",
    "linkedin.com", "tiktok.com", "pinterest.com", "wa.me", "whatsapp.com",
)


def _types(value) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [v for v in value if isinstance(v, str)]
    return []


def _parse_date(value) -> _dt.date | None:
    if not isinstance(value, str):
        return None
    s = value.strip().replace("Z", "+00:00")
    try:
        return _dt.datetime.fromisoformat(s).date()
    except ValueError:
        m = re.match(r"(\d{4})-(\d{2})-(\d{2})", s)
        if m:
            try:
                return _dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            except ValueError:
                return None
    return None


class SchemaInfo:
    """Semua blok JSON-LD di satu halaman, sudah diurai dan dirapikan."""

    def __init__(self, dom: Node):
        self.blocks: list[dict] = []
        self.nodes: list[dict] = []
        self.types: set[str] = set()
        self.errors: list[str] = []
        self.blocks_total = 0
        self.blocks_valid = 0
        self.has_microdata = any(n.has("itemscope") for n in dom.find_all("div", "span", "li", "article", "section", "body", "td", "p"))

        for script in dom.find_all("script"):
            if "ld+json" not in script.get("type", "").lower():
                continue
            self.blocks_total += 1
            raw = script.raw().strip().lstrip("\ufeff")
            if not raw:
                self.errors.append("blok kosong")
                continue
            data = None
            repaired = False
            try:
                data = json.loads(raw)
            except Exception:
                try:
                    data = json.loads(re.sub(r",\s*([}\]])", r"\1", raw))
                    repaired = True
                except Exception as exc:  # noqa: BLE001
                    self.errors.append(str(exc)[:90])
                    continue
            self.blocks_valid += 1
            bidx = len(self.blocks)
            candidates = data if isinstance(data, list) else (
                data.get("@graph") if isinstance(data, dict) and isinstance(data.get("@graph"), list) else [data]
            )
            types_here: set[str] = set()
            for node in candidates:
                if not isinstance(node, dict):
                    continue
                copy = dict(node)
                copy["__block"] = bidx
                self.nodes.append(copy)
                types_here.update(_types(node.get("@type")))
            self.blocks.append({"index": bidx, "types": sorted(types_here), "repaired": repaired})
            self.types |= types_here

    # ---- helper -------------------------------------------------------
    def has(self, *wanted: str) -> bool:
        return bool(self.types & set(wanted))

    def node_of(self, wanted: set[str]) -> dict | None:
        for node in self.nodes:
            if set(_types(node.get("@type"))) & wanted:
                return node
        return None

    @property
    def org(self) -> dict | None:
        return self.node_of(ORG_TYPES)

    @property
    def website(self) -> dict | None:
        return self.node_of({"WebSite"})

    @property
    def has_breadcrumb(self) -> bool:
        return "BreadcrumbList" in self.types

    @property
    def has_webpage(self) -> bool:
        return bool(self.types & WEBPAGE_TYPES)

    @property
    def has_faq(self) -> bool:
        return bool(self.types & {"FAQPage", "QAPage", "HowTo"})

    @property
    def duplicates(self) -> dict[str, int]:
        """Tipe yang muncul di lebih dari satu blok <script> terpisah."""
        counts: dict[str, int] = {}
        for block in self.blocks:
            for t in block["types"]:
                counts[t] = counts.get(t, 0) + 1
        return {t: c for t, c in counts.items() if c > 1}

    def same_as(self) -> list[str]:
        out: list[str] = []
        for node in (self.org, self.website):
            if not node:
                continue
            val = node.get("sameAs")
            if isinstance(val, str):
                out.append(val)
            elif isinstance(val, list):
                out.extend(v for v in val if isinstance(v, str))
        return out

    def dates(self) -> tuple[_dt.date | None, _dt.date | None]:
        """(modified, published) paling baru dari seluruh node."""
        modified = None
        published = None
        for node in self.nodes:
            for key in ("dateModified", "datePublished", "dateCreated"):
                d = _parse_date(node.get(key))
                if not d:
                    continue
                if key == "dateModified":
                    modified = max(modified, d) if modified else d
                else:
                    published = max(published, d) if published else d
        return modified, published

    def has_author(self) -> bool:
        return any(isinstance(n.get("author"), (dict, list, str)) for n in self.nodes)


class Page:
    """Hasil analisis satu dokumen HTML."""

    def __init__(self, html: str, url: str):
        self.html = html or ""
        self.url = url
        self.dom = parse_html(self.html)
        self.raw_words = word_count(self.html)

        title_node = self.dom.find("title")
        self.title = norm_text(title_node.text()) if title_node else ""
        self.meta: dict[str, str] = {}
        for meta in self.dom.find_all("meta"):
            key = (meta.get("name") or meta.get("property") or meta.get("itemprop")).strip().lower()
            if key and key not in self.meta:
                self.meta[key] = meta.get("content", "").strip()
        self.robots_meta = self.meta.get("robots", "").lower()

        self.canonical = ""
        self.alternate_markdown = ""
        self.feed = ""
        for link in self.dom.find_all("link"):
            rel = (link.get("rel") + " ").lower()
            href = link.get("href", "").strip()
            typ = link.get("type", "").lower()
            if not href:
                continue
            if "canonical" in rel and not self.canonical:
                self.canonical = href
            elif "alternate" in rel:
                if "markdown" in typ and not self.alternate_markdown:
                    self.alternate_markdown = href
                if ("rss" in typ or "atom" in typ) and not self.feed:
                    self.feed = href
                if "json" in typ and "oembed" not in typ and not self.feed:
                    self.feed = href

        html_node = self.dom.find("html")
        self.lang = html_node.get("lang").strip() if html_node else ""
        self.body = self.dom.find("body") or self.dom
        self.main = self.dom.find("main") or self.dom.find("article") or self.body

        self.text = norm_text(self.main.text())
        self.body_text = norm_text(self.body.text())

        self.headings: list[dict] = []
        for node in self.dom.find_all("h1", "h2", "h3", "h4", "h5", "h6"):
            self.headings.append({
                "level": int(node.tag[1]),
                "text": norm_text(node.text()),
            })

        self.schema = SchemaInfo(self.dom)
        self.links = self._collect_links(url)
        self.images = [
            {"src": img.get("src", "")[:160], "has_alt": img.has("alt")}
            for img in self.dom.find_all("img")
        ]
        self.flow = self._flow(self.main if self.main is not self.body else self.body)
        self.lists = len([n for n in self.main.find_all("ul", "ol")])
        self.ordered_lists = len(self.main.find_all("ol"))
        self.tables = len(self.main.find_all("table"))
        self.details = len(self.main.find_all("details"))
        self.forms = len(self.main.find_all("form"))
        self.inputs = len(self.main.find_all("input", "select", "textarea"))
        self.iframes = len(self.main.find_all("iframe"))
        self.paragraphs = [f for f in self.flow if f["type"] == "p" and f["words"] >= 20]

    # ---- helper kecil --------------------------------------------------
    def _collect_links(self, url: str) -> list[dict]:
        host = urlsplit(url).hostname or ""
        host = re.sub(r"^www\.", "", host.lower())
        out = []
        for a in self.dom.find_all("a"):
            href = a.get("href", "").strip()
            if not href or href.startswith(("#", "mailto:", "tel:", "javascript:")):
                continue
            parts = urlsplit(href)
            if parts.scheme in ("http", "https") and parts.hostname:
                target_host = re.sub(r"^www\.", "", parts.hostname.lower())
                external = target_host != host
            elif href.startswith("//") and parts.hostname:
                target_host = re.sub(r"^www\.", "", parts.hostname.lower())
                external = target_host != host
            else:
                target_host = host
                external = False
            out.append({
                "href": href[:200],
                "text": norm_text(a.text())[:80],
                "rel": a.get("rel", "").lower(),
                "host": target_host,
                "external": external,
            })
        return out

    def internal_links(self) -> int:
        return sum(1 for l in self.links if not l["external"])

    def external_refs(self) -> list[dict]:
        refs = []
        for l in self.links:
            if not l["external"]:
                continue
            if any(l["host"] == h or l["host"].endswith("." + h) for h in SOCIAL_HOSTS):
                continue
            if any(tag in l["rel"] for tag in ("nofollow", "ugc", "sponsored")):
                continue
            refs.append(l)
        return refs

    def _flow(self, root: Node) -> list[dict]:
        """Heading dan paragraf dalam urutan dokumen (tanpa nav/footer/aside)."""
        flow: list[dict] = []

        def walk(node: Node):
            for child in node.children:
                if not isinstance(child, Node) or child.tag in SKIP_FLOW:
                    continue
                if child.tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
                    flow.append({"type": "h", "level": int(child.tag[1]), "text": norm_text(child.text())})
                elif child.tag == "p":
                    text = norm_text(child.text())
                    if text:
                        flow.append({"type": "p", "words": word_count(text), "text": text})
                else:
                    walk(child)

        walk(root)
        return flow

    def modified_date(self) -> _dt.date | None:
        modified, _ = self.schema.dates()
        for key in ("article:modified_time", "og:updated_time", "dateModified", "last-modified"):
            d = _parse_date(self.meta.get(key, ""))
            if d and (modified is None or d > modified):
                modified = d
        if modified is None:
            for time_node in self.dom.find_all("time"):
                d = _parse_date(time_node.get("datetime", ""))
                if d and (modified is None or d > modified):
                    modified = d
        return modified

"""Parser HTML minimal berbasis html.parser (stdlib) menjadi pohon Node."""
from __future__ import annotations

import re
from html.parser import HTMLParser

VOID = {
    "area", "base", "br", "col", "embed", "hr", "img", "input", "link",
    "meta", "param", "source", "track", "wbr",
}
# Tag blok yang menutup <p> yang masih terbuka (HTML mengizinkan <p> tanpa penutup).
CLOSES_P = {
    "address", "article", "aside", "blockquote", "details", "div", "dl", "fieldset",
    "figcaption", "figure", "footer", "form", "h1", "h2", "h3", "h4", "h5", "h6",
    "header", "hgroup", "hr", "main", "menu", "nav", "ol", "p", "pre", "section",
    "table", "ul",
}
SKIP_TEXT = {"script", "style", "noscript", "template", "svg"}


class Node:
    __slots__ = ("tag", "attrs", "children", "parent")

    def __init__(self, tag: str, attrs: dict | None = None, parent: "Node | None" = None):
        self.tag = tag
        self.attrs = attrs or {}
        self.children: list = []
        self.parent = parent

    def get(self, name: str, default: str = "") -> str:
        val = self.attrs.get(name)
        return default if val is None else val

    def has(self, name: str) -> bool:
        return name in self.attrs

    def classes(self) -> str:
        return (self.get("class") + " " + self.get("id")).lower()

    def text(self) -> str:
        """Teks terlihat (tanpa isi script/style)."""
        parts = []
        for child in self.children:
            if isinstance(child, str):
                parts.append(child)
            elif child.tag not in SKIP_TEXT:
                parts.append(child.text())
        return "".join(parts)

    def raw(self) -> str:
        """Teks mentah termasuk isi script/style (untuk JSON-LD)."""
        parts = []
        for child in self.children:
            if isinstance(child, str):
                parts.append(child)
            else:
                parts.append(child.raw())
        return "".join(parts)

    def iter(self):
        yield self
        for child in self.children:
            if isinstance(child, Node):
                yield from child.iter()

    def find_all(self, *tags: str) -> list["Node"]:
        wanted = set(tags)
        return [n for n in self.iter() if n.tag in wanted]

    def find(self, *tags: str) -> "Node | None":
        for node in self.iter():
            if node.tag in tags:
                return node
        return None


class _Builder(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("#document")
        self.stack = [self.root]

    def _open(self, tag: str, attrs, push: bool):
        tag = tag.lower()
        top = self.stack[-1].tag
        if tag == "li" and top == "li":
            self.stack.pop()
        elif tag in CLOSES_P and top == "p":
            self.stack.pop()
        elif tag in ("dt", "dd") and top in ("dt", "dd"):
            self.stack.pop()
        elif tag in ("td", "th") and top in ("td", "th"):
            self.stack.pop()
        elif tag == "tr" and top == "tr":
            self.stack.pop()
        elif tag == "option" and top == "option":
            self.stack.pop()
        attr_map = {}
        for key, value in attrs:
            attr_map[key.lower()] = "" if value is None else value
        node = Node(tag, attr_map, self.stack[-1])
        self.stack[-1].children.append(node)
        if push and tag not in VOID:
            self.stack.append(node)

    def handle_starttag(self, tag, attrs):
        self._open(tag, attrs, push=True)

    def handle_startendtag(self, tag, attrs):
        self._open(tag, attrs, push=False)

    def handle_endtag(self, tag):
        tag = tag.lower()
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                return

    def handle_data(self, data):
        if data:
            self.stack[-1].children.append(data)


def parse_html(html: str) -> Node:
    builder = _Builder()
    try:
        builder.feed(html or "")
        builder.close()
    except Exception:  # HTML rusak: pakai pohon yang sudah terbentuk
        pass
    return builder.root


_WS = re.compile(r"\s+")


def norm_text(text: str) -> str:
    return _WS.sub(" ", text or "").strip()


_WORD = re.compile(r"[A-Za-zÀ-ÿ0-9]+(?:[-'’][A-Za-zÀ-ÿ0-9]+)*")


def word_count(text: str) -> int:
    return len(_WORD.findall(text or ""))

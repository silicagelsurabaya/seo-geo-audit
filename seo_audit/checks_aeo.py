"""AEO — Answer Engine Optimization: seberapa siap halaman dijadikan jawaban langsung."""
from __future__ import annotations

import re

from .checks import chk

QUESTION_START = re.compile(
    r"^(apa|apakah|bagaimana|berapa|mengapa|kenapa|kapan|dimana|di mana|siapa|bisakah|bolehkah|"
    r"manakah|kapankah|what|how|why|when|where|who|which|can|does|do|is|are)\b",
    re.I,
)
DEFINITION = re.compile(r"\b(adalah|merupakan|yaitu|ialah|yakni|is a|refers to|means)\b", re.I)


def is_question(text: str) -> bool:
    t = (text or "").strip()
    return t.endswith("?") or bool(QUESTION_START.match(t))


def _answer_after(flow: list[dict], idx: int) -> dict | None:
    for j in range(idx + 1, len(flow)):
        item = flow[j]
        if item["type"] == "p":
            if item["words"] >= 3:
                return item
        elif item["type"] == "h":
            return None
    return None


def run(page) -> list[dict]:
    out: list[dict] = []
    flow = page.flow

    question_headings = [(i, f) for i, f in enumerate(flow)
                         if f["type"] == "h" and f["level"] in (2, 3, 4) and is_question(f["text"])]

    # FAQ -------------------------------------------------------------
    has_faq_markup = any("faq" in n.classes() or "accordion" in n.classes() for n in page.dom.iter())
    faq = page.schema.has_faq or page.details >= 2 or has_faq_markup
    out.append(chk("aeo_faq", "Blok FAQ (schema FAQPage / <details> / kelas faq)", 15, 1.0 if faq else 0.0,
                   "ada" if faq else "tidak ditemukan di beranda"))

    # heading pertanyaan ----------------------------------------------
    n_q = len(question_headings)
    ratio = 1.0 if n_q >= 3 else (0.7 if n_q == 2 else (0.4 if n_q == 1 else 0.0))
    out.append(chk("aeo_question_headings", "Heading berbentuk pertanyaan (H2/H3)", 15, ratio,
                   f"{n_q} heading pertanyaan" + (f" (mis. “{question_headings[0][1]['text'][:50]}”)" if n_q else "")))

    # jawaban langsung setelah pertanyaan -----------------------------
    good_answers = 0
    for idx, _ in question_headings:
        ans = _answer_after(flow, idx)
        if ans and 15 <= ans["words"] <= 90:
            good_answers += 1
    ratio = min(1.0, good_answers / 3) if question_headings else 0.0
    out.append(chk("aeo_direct_answers", "Jawaban ringkas (15–90 kata) tepat setelah pertanyaan", 15, ratio,
                   f"{good_answers} dari {n_q} heading pertanyaan punya jawaban ringkas" if n_q else "tidak ada heading pertanyaan"))

    # daftar, tabel, langkah ------------------------------------------
    out.append(chk("aeo_lists", "Daftar poin (bullet / bernomor)", 8,
                   1.0 if page.lists >= 2 else (0.5 if page.lists == 1 else 0.0), f"{page.lists} daftar"))
    out.append(chk("aeo_tables", "Tabel perbandingan / data", 8, 1.0 if page.tables >= 1 else 0.0,
                   f"{page.tables} tabel"))

    howto_markup = any(f["type"] == "h" and re.search(r"\b(cara|langkah|tahap|how to|steps)\b", f["text"], re.I) for f in flow)
    ol_items = 0
    ol = page.main.find("ol")
    if ol is not None:
        ol_items = len([li for li in ol.iter() if li.tag == "li"])
    ratio = 1.0 if ("HowTo" in page.schema.types or (howto_markup and ol_items >= 3)) else (0.5 if ol_items >= 3 else 0.0)
    out.append(chk("aeo_howto", "Langkah-langkah (HowTo / daftar bernomor)", 10, ratio,
                   "HowTo schema" if "HowTo" in page.schema.types else (f"daftar bernomor {ol_items} langkah" if ol_items >= 3 else "tidak ada")))

    # paragraf ringkas -------------------------------------------------
    paras = page.paragraphs
    if paras:
        concise = sum(1 for p in paras if p["words"] <= 80)
        share = concise / len(paras)
        ratio = 1.0 if share >= 0.9 else (0.7 if share >= 0.75 else (0.4 if share >= 0.6 else 0.1))
        out.append(chk("aeo_concise", "Paragraf ringkas (≤ 80 kata)", 8, ratio, f"{concise}/{len(paras)} paragraf ringkas"))
    else:
        out.append(chk("aeo_concise", "Paragraf ringkas (≤ 80 kata)", 8, 0.0, "tidak ada paragraf ≥ 20 kata"))

    # pembuka yang bisa jadi cuplikan ----------------------------------
    h1_idx = next((i for i, f in enumerate(flow) if f["type"] == "h" and f["level"] == 1), None)
    intro = _answer_after(flow, h1_idx) if h1_idx is not None else None
    if intro and 30 <= intro["words"] <= 80:
        ratio, detail = 1.0, f"paragraf pembuka {intro['words']} kata"
    elif intro:
        ratio, detail = 0.5, f"paragraf pembuka {intro['words']} kata (ideal 30–80)"
    else:
        ratio, detail = 0.0, "tidak ada paragraf setelah H1"
    out.append(chk("aeo_snippet_intro", "Pembuka setelah H1 siap jadi cuplikan (30–80 kata)", 8, ratio, detail))

    # kalimat definisi -------------------------------------------------
    defs = len(DEFINITION.findall(page.text))
    out.append(chk("aeo_definitions", "Kalimat definisi (“X adalah …”)", 8,
                   1.0 if defs >= 2 else (0.6 if defs == 1 else 0.0), f"{defs} kalimat definisi"))

    # speakable ---------------------------------------------------------
    has_speakable = bool(page.schema.has("speakable")) if hasattr(page.schema, "has") else False
    if not has_speakable:
        has_speakable = any("speakable" in n.classes() for n in page.dom.iter())
    out.append(chk("aeo_speakable", "Penanda speakable", 5, 1.0 if has_speakable else 0.0,
                   "ada" if has_speakable else "tidak ada (opsional)"))
    return out

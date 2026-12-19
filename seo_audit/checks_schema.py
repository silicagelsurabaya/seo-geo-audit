"""Structured data (JSON-LD, microdata) di halaman."""
from __future__ import annotations

from .checks import chk
from .page import WEBPAGE_TYPES


def _type_str(node: dict) -> str:
    t = node.get("@type")
    if isinstance(t, list):
        return ", ".join(str(x) for x in t[:3])
    return str(t or "?")


def run(page) -> list[dict]:
    schema = page.schema
    out: list[dict] = []

    total = schema.blocks_total
    out.append(chk("schema_present", "JSON-LD ada di halaman", 10, 1.0 if total else 0.0,
                   f"{total} blok <script type=application/ld+json>" if total else "tidak ada JSON-LD"))

    if total:
        valid_ratio = schema.blocks_valid / total
        bad = f" — {len(schema.errors)} gagal diurai: {schema.errors[0]}" if schema.errors else ""
        out.append(chk("schema_valid", "Semua blok JSON-LD valid", 10, valid_ratio,
                       f"{schema.blocks_valid}/{total} blok valid{bad}"))
    else:
        out.append(chk("schema_valid", "Semua blok JSON-LD valid", 10, 0.0, "tidak ada blok"))

    types = sorted(schema.types)
    out.append(chk("schema_org", "Organization / LocalBusiness", 12, 1.0 if schema.org else 0.0,
                   "ada: " + _type_str(schema.org) if schema.org else "tidak ada — mesin pencari sulit mengenali entitas bisnis"))
    out.append(chk("schema_website", "WebSite", 8, 1.0 if schema.website else 0.0,
                   "ada" if schema.website else "tidak ada"))
    out.append(chk("schema_breadcrumb", "BreadcrumbList", 10, 1.0 if schema.has_breadcrumb else 0.0,
                   "ada" if schema.has_breadcrumb else "tidak ada"))
    page_node = schema.node_of(WEBPAGE_TYPES)
    out.append(chk("schema_webpage", "WebPage / CollectionPage", 8, 1.0 if page_node else 0.0,
                   _type_str(page_node) if page_node else "tidak ada"))
    out.append(chk("schema_faq", "FAQPage / HowTo (tanya-jawab)", 6, 1.0 if schema.has_faq else 0.0,
                   "ada" if schema.has_faq else "tidak ada di beranda"))

    # @id pada node utama --------------------------------------------
    with_id = sum(1 for n in schema.nodes if n.get("@id"))
    ratio_id = 1.0 if with_id and schema.org and schema.org.get("@id") else (0.5 if with_id else 0.0)
    out.append(chk("schema_id", "@id dipakai untuk node utama", 6, ratio_id,
                   f"{with_id}/{len(schema.nodes)} node punya @id"))

    # kelengkapan Organization -----------------------------------------
    if schema.org:
        fields = ["name", "url", "logo", "sameAs"]
        have = [f for f in fields if schema.org.get(f)]
        out.append(chk("schema_org_complete", "Organization lengkap (name, url, logo, sameAs)", 8,
                       len(have) / len(fields),
                       f"{len(have)}/4: {', '.join(have) or '-'}" + (f" — kurang: {', '.join(f for f in fields if f not in have)}" if len(have) < 4 else "")))
    else:
        out.append(chk("schema_org_complete", "Organization lengkap (name, url, logo, sameAs)", 8, 0.0, "tidak ada Organization"))

    dups = schema.duplicates
    out.append(chk("schema_no_dupes", "Tidak ada tipe ganda di blok terpisah", 6,
                   1.0 if not dups else 0.5,
                   "tidak ada duplikat" if not dups else "ganda: " + ", ".join(sorted(dups))))

    out.append(chk("schema_microdata", "Microdata / RDFa", 3, 1.0 if schema.has_microdata else 0.0,
                   "itemscope ditemukan" if schema.has_microdata else "tidak dipakai (cukup JSON-LD bila lengkap)"))

    n_blocks = len(schema.blocks)
    if n_blocks == 0:
        ratio_blocks, detail_blocks = 0.0, "tidak ada blok"
    elif n_blocks <= 6:
        ratio_blocks, detail_blocks = 1.0, f"{n_blocks} blok"
    else:
        ratio_blocks, detail_blocks = 0.5, f"{n_blocks} blok (banyak; sulit dirawat)"
    out.append(chk("schema_block_count", "Jumlah blok wajar (1–6)", 3, ratio_blocks, detail_blocks))

    same_as = schema.same_as()
    out.append(chk("schema_sameas", "sameAs (profil sosial / entitas)", 5, 1.0 if len(same_as) >= 2 else (0.5 if same_as else 0.0),
                   f"{len(same_as)} tautan sameAs" if same_as else "tidak ada sameAs"))

    modified, published = schema.dates()
    out.append(chk("schema_dates", "Tanggal modified / published di schema", 5, 1.0 if (modified or published) else 0.0,
                   f"modified {modified or '-'} · published {published or '-'}" if (modified or published) else "tidak ada tanggal"))

    return out

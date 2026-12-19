#!/usr/bin/env python3
"""Server situs palsu untuk menguji seo-geo-audit secara lokal (tanpa internet).

    python3 tests/fixture_server.py --ports 8801,8802,8803
    # 8801 = profil "kuat", 8802 = "sedang", 8803 = "lemah"
"""
from __future__ import annotations

import argparse
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PROFILES = ["kuat", "sedang", "lemah"]

PARA = (
    "Silica gel adalah butiran silikon dioksida berpori yang menyerap uap air dari udara di sekitarnya. "
    "Setiap butiran memiliki luas permukaan sangat besar sehingga mampu menahan uap air hingga sekitar 40 persen "
    "dari bobot keringnya. Pada penyimpanan barang ekspor, kelembapan berlebih dapat memicu jamur, karat, dan "
    "kerusakan label kemasan. Pemilihan jumlah desiccant bergantung pada volume ruang kosong, lama penyimpanan, "
    "suhu, serta jenis komoditas. "
)
PARA2 = (
    "Hasil pengujian laboratorium menunjukkan kapasitas serap silica gel putih sekitar 25 persen pada kelembapan "
    "relatif 40 persen, sedangkan pada kelembapan 90 persen kapasitasnya dapat mencapai 38 persen. Masterdry "
    "container desiccant dengan laju 500 gram per meter kubik per 30 hari dipakai untuk pengiriman kontainer "
    "laut yang melewati empat zona iklim. "
)
PARA3 = (
    "Tim teknis kami membantu menghitung kebutuhan desiccant untuk lebih dari 120 pelanggan industri di Indonesia. "
    "Konsultasi mencakup pemilihan material media, jumlah media, dan jadwal penggantian selama masa penyimpanan. "
)


def page_kuat(base: str) -> str:
    ld = {
        "@context": "https://schema.org",
        "@graph": [
            {"@type": "Organization", "@id": f"{base}/#org", "name": "CV Contoh Kuat", "url": f"{base}/",
             "logo": f"{base}/logo.png", "sameAs": ["https://facebook.com/contohkuat", "https://instagram.com/contohkuat"]},
            {"@type": "WebSite", "@id": f"{base}/#website", "name": "Contoh Kuat", "url": f"{base}/",
             "publisher": {"@id": f"{base}/#org"}},
            {"@type": "WebPage", "@id": f"{base}/#webpage", "url": f"{base}/", "name": "Contoh Kuat — Silica Gel",
             "dateModified": "2026-12-15T08:00:00+07:00", "isPartOf": {"@id": f"{base}/#website"}},
            {"@type": "BreadcrumbList", "@id": f"{base}/#breadcrumb", "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "Beranda", "item": f"{base}/"}]},
            {"@type": "FAQPage", "@id": f"{base}/#faq", "mainEntity": [
                {"@type": "Question", "name": "Apa itu silica gel?",
                 "acceptedAnswer": {"@type": "Answer", "text": "Silica gel adalah butiran silikon dioksida berpori yang menyerap uap air."}}]},
        ],
    }
    return f"""<!doctype html>
<html lang="id">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Contoh Kuat — Silica Gel untuk Industri</title>
<meta name="description" content="Panduan silica gel untuk industri: cara kerja, kapasitas serap, dosis desiccant, dan tanya jawab teknis singkat dari CV Contoh Kuat.">
<link rel="canonical" href="{base}/">
<link rel="alternate" type="application/rss+xml" href="{base}/feed.xml">
<meta property="og:title" content="Contoh Kuat — Silica Gel untuk Industri">
<meta property="og:description" content="Panduan silica gel untuk industri.">
<meta property="og:image" content="{base}/og.png">
<meta property="og:url" content="{base}/">
<meta name="twitter:card" content="summary_large_image">
<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>
</head>
<body>
<header><nav><a href="/">Beranda</a> <a href="/produk/">Produk</a> <a href="/kontak/">Kontak</a></nav></header>
<main>
<article>
<h1>Panduan silica gel untuk penyimpanan industri</h1>
<p>{PARA} {PARA2}</p>
<h2>Apa itu silica gel?</h2>
<p>Silica gel adalah butiran silikon dioksida berpori yang menyerap uap air dari udara sekitarnya dan mampu menahan uap air hingga 40 persen bobot keringnya.</p>
<h2>Berapa kapasitas serap silica gel putih?</h2>
<p>Kapasitas serap silica gel putih sekitar 25 persen pada kelembapan relatif 40 persen dan mencapai 38 persen pada kelembapan 90 persen.</p>
<h2>Bagaimana cara menghitung kebutuhan desiccant?</h2>
<p>Hitung volume ruang kosong dalam liter, kalikan dengan faktor keamanan, lalu bagi dengan kapasitas serap per satuan bobot. Untuk kontainer, gunakan dosis 500 gram per meter kubik.</p>
<ol>
<li>Ukur volume ruang kosong kemasan.</li>
<li>Tentukan lama penyimpanan dan zona iklim.</li>
<li>Kalikan kebutuhan dasar dengan faktor keamanan 2 kali.</li>
</ol>
<h2>Perbandingan jenis desiccant</h2>
<table>
<thead><tr><th>Jenis</th><th>Kapasitas</th><th>Penggunaan</th></tr></thead>
<tbody>
<tr><td>Silica gel putih</td><td>25%</td><td>Makanan kering dan elektronik</td></tr>
<tr><td>Silica gel biru</td><td>30%</td><td>Peralatan mesin</td></tr>
<tr><td>Masterdry</td><td>500 g/m3</td><td>Kontainer ekspor</td></tr>
</tbody>
</table>
<p>{PARA2}</p>
<h2>Mengapa desiccant penting untuk ekspor?</h2>
<p>Kelembapan berlebih di dalam kontainer memicu jamur dan karat pada barang. Desiccant menurunkan kelembapan relatif sehingga barang tiba dalam kondisi kering.</p>
<h2>Kapan desiccant harus diganti?</h2>
<p>Ganti desiccant setelah masa pakai 30 hingga 90 hari tergantung jenisnya, atau ketika indikator warna berubah.</p>
<p>{PARA3} {PARA2} {PARA}</p>
<ul>
<li>Pelanggan industri lebih dari 120 perusahaan.</li>
<li>Layanan konsultasi teknis tanpa biaya tambahan.</li>
</ul>
<details><summary>Apa itu silica gel?</summary><p>Silica gel adalah butiran silikon dioksida berpori.</p></details>
<details><summary>Berapa lama masa pakainya?</summary><p>Sekitar 30 sampai 90 hari.</p></details>
<p>Sumber: <a href="https://www.iso.org/standard/1234.html" rel="noopener">ISO 1234</a>, <a href="https://www.astm.org/standard" rel="noopener">ASTM</a>, <a href="https://www.nist.gov/data" rel="noopener">NIST</a>.</p>
</article>
</main>
<footer><p>CV Contoh Kuat, Surabaya.</p></footer>
</body>
</html>"""


def page_sedang(base: str) -> str:
    ld = {"@context": "https://schema.org", "@graph": [
        {"@type": "Organization", "@id": f"{base}/#org", "name": "Toko Contoh Sedang", "url": f"{base}/"},
        {"@type": "WebPage", "@id": f"{base}/#webpage", "url": f"{base}/", "name": "Toko Contoh Sedang"},
    ]}
    return f"""<!doctype html>
<html lang="id">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Toko Contoh Sedang — Jual Silica Gel dan Desiccant Murah untuk Semua Kebutuhan Penyimpanan Barang Industri Anda</title>
<link rel="canonical" href="{base}/">
<meta property="og:title" content="Toko Contoh Sedang">
<meta property="og:description" content="Jual silica gel.">
<meta property="og:image" content="{base}/og.png">
<meta property="og:url" content="{base}/">
<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>
</head>
<body>
<header><nav><a href="/">Beranda</a> <a href="/produk/">Produk</a> <a href="/kontak/">Kontak</a></nav></header>
<main>
<h1>Jual silica gel dan desiccant</h1>
<p>{PARA} {PARA2}</p>
<h2>Apa itu silica gel?</h2>
<p>Silica gel adalah butiran silikon dioksida berpori yang menyerap uap air. Kapasitas serapnya mencapai 25 persen pada kelembapan relatif 40 persen.</p>
<h2>Berapa harga desiccant?</h2>
<p>Harga desiccant mulai dari 30.000 rupiah per kantong satu kilogram. Harga berubah mengikuti jumlah pesanan dan jenis material.</p>
<h2>Produk kami</h2>
<ul>
<li>Silica gel putih sachet 1 gram</li>
<li>Silica gel biru kemasan 1 kilogram</li>
<li>Masterdry container desiccant</li>
</ul>
<p>{PARA3} {PARA}</p>
</main>
<footer><p>Toko Contoh Sedang.</p></footer>
</body>
</html>"""


def page_lemah(base: str) -> str:
    return f"""<!doctype html>
<html>
<head>
<meta charset="utf-8">
<title>Jual</title>
</head>
<body>
<h1>Jual silica gel</h1>
<h1>Desiccant murah</h1>
<div><p>Silica gel adalah pengering. Hubungi kami untuk harga.</p><p>Gambar <img src="/a.png"></p></div>
</body>
</html>"""


PAGES = {"kuat": page_kuat, "sedang": page_sedang, "lemah": page_lemah}

ROBOTS = {
    "kuat": "User-agent: *\nAllow: /\n\nSitemap: {base}/sitemap.xml\n",
    "sedang": (
        "User-agent: *\nDisallow: /wp-admin/\nAllow: /wp-admin/admin-ajax.php\n\n"
        "User-agent: GPTBot\nDisallow: /\n\nUser-agent: CCBot\nDisallow: /\n\nSitemap: {base}/sitemap.xml\n"
    ),
    "lemah": "User-agent: *\nDisallow: /\n",
}

LLMS = {
    "kuat": "# CV Contoh Kuat\n\n> Panduan silica gel dan desiccant untuk industri.\n\n## Halaman\n- [Beranda]({base}/)\n- [Produk]({base}/produk/)\n- [Kontak]({base}/kontak/)\n\n## Catatan\nKapasitas serap 25 persen pada kelembapan 40 persen.\n",
    "sedang": "# Toko\n- [Beranda]({base}/)\n",
}


def make_handler(profile: str):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):  # senyapkan log
            pass

        def _send(self, status: int, body: bytes, ctype: str, extra: dict | None = None):
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "public, max-age=3600")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def do_HEAD(self):
            self.do_GET()

        def do_GET(self):
            base = f"http://{self.headers.get('Host', '127.0.0.1')}"
            path = self.path.split("?", 1)[0]
            accept = (self.headers.get("Accept") or "").lower()

            if path == "/robots.txt":
                if profile in ROBOTS:
                    self._send(200, ROBOTS[profile].format(base=base).encode(), "text/plain; charset=utf-8")
                else:
                    self._send(404, b"not found", "text/plain")
                return
            if path == "/llms.txt":
                if profile in LLMS:
                    self._send(200, LLMS[profile].format(base=base).encode(), "text/plain; charset=utf-8")
                else:
                    self._send(404, b"not found", "text/plain")
                return
            if path == "/llms-full.txt":
                if profile == "kuat":
                    body = ("# Panduan lengkap\n\n" + (PARA + PARA2 + PARA3) * 4).encode()
                    self._send(200, body, "text/plain; charset=utf-8")
                else:
                    self._send(404, b"not found", "text/plain")
                return
            if path == "/sitemap.xml":
                counts = {"kuat": 8, "sedang": 6}
                if profile not in counts:
                    self._send(404, b"not found", "text/plain")
                    return
                urls = "".join(f"<url><loc>{base}/halaman-{i}/</loc></url>" for i in range(counts[profile]))
                body = f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>'
                self._send(200, body.encode(), "application/xml; charset=utf-8")
                return
            if path == "/a.png":
                self._send(200, b"\x89PNG\r\n\x1a\n", "image/png")
                return
            if path == "/" and profile == "kuat" and "text/markdown" in accept:
                md = "# CV Contoh Kuat\n\nPanduan silica gel untuk industri.\n\n- [Produk]({}/produk/)\n".format(base)
                self._send(200, md.encode(), "text/markdown; charset=utf-8", {"Vary": "Accept"})
                return
            if path in ("/", "/index.html"):
                html = PAGES[profile](base)
                self._send(200, html.encode("utf-8"), "text/html; charset=utf-8")
                return
            self._send(404, b"not found", "text/plain")

    return Handler


def serve(port: int, profile: str) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(profile))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ports", default="8801,8802,8803")
    ap.add_argument("--profiles", default="kuat,sedang,lemah")
    args = ap.parse_args()
    ports = [int(p) for p in args.ports.split(",")]
    profiles = args.profiles.split(",")
    for port, profile in zip(ports, profiles):
        serve(port, profile)
        print(f"http://127.0.0.1:{port}/  ({profile})", flush=True)
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()

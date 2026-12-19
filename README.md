# seo-geo-audit

Audit **SEO modern, GEO, AEO, AIO, Lighthouse, dan TTFB** untuk satu situs utama + maksimal **4 kompetitor**, berjalan otomatis di GitHub Actions dan menghasilkan satu halaman laporan HTML yang bisa dibuka lewat GitHub Pages.

- Tanpa API key, tanpa secret, tanpa database.
- Engine Python hanya memakai pustaka standar (tanpa `pip install`); Lighthouse memakai Node.
- **Buat repo sebagai repo publik.** Di repo publik, menit GitHub Actions untuk runner standar gratis tanpa batas bulanan, dan GitHub Pages juga gratis. Aman: tool ini tidak menyimpan kredensial apa pun, dan workflow hanya berjalan lewat jadwal atau tombol *Run workflow* (bukan dari push/PR), jadi tidak ada kode dari luar yang ikut dieksekusi. Konsekuensinya, `targets.json` dan laporan di GitHub Pages bisa dilihat siapa pun (`noindex` hanya mencegah mesin pencari mengindeks halamannya, bukan membatasi akses).
- Semua permintaan ke situs publik berupa GET biasa, berurutan, dengan jeda (kurang dari 12 permintaan per situs).

## Tujuh kategori dan bobotnya

| Kategori | Bobot | Yang diukur |
| --- | ---: | --- |
| Lighthouse | 20% | Skor mobile Performance, SEO, Accessibility, Best Practices + LCP, CLS, TBT |
| TTFB | 15% | Median 4 permintaan berjeda; ≤ 200 ms sempurna, ≤ 800 ms baik, > 1.800 ms buruk |
| SEO on-page | 15% | Title, meta description, canonical, H1/H2, kedalaman konten, alt gambar, Open Graph, tautan internal, URL bersih |
| Structured data | 10% | JSON-LD valid: Organization/LocalBusiness, WebSite, BreadcrumbList, WebPage, FAQ/HowTo, `@id`, sameAs, tanggal |
| AEO | 10% | *Answer Engine Optimization*: FAQ, heading pertanyaan, jawaban ringkas 15–90 kata, daftar, tabel, langkah, pembuka cuplikan, kalimat definisi |
| GEO | 15% | *Generative Engine Optimization*: bot AI di robots.txt (GPTBot, OAI-SearchBot, ChatGPT-User, PerplexityBot, ClaudeBot, Google-Extended, Applebot-Extended, CCBot), `noai`, `/llms.txt`, `/llms-full.txt`, sitemap, rujukan keluar, kesegaran, penulis/entitas, angka konkret, interaksi, negosiasi `Accept: text/markdown` |
| AIO | 15% | *AI Optimization*: schema kaya, HTML semantik, llms.txt, markdown, sitemap, robots + sitemap, Open Graph, feed, konten tanpa JS, HTTPS + kompresi |

Skor total = rata-rata tertimbang kategori yang datanya tersedia. Setiap butir pemeriksaan punya bobot sendiri di dalam kategorinya; buka nama situs di bagian “Detail pemeriksaan” untuk melihat status, bobot, dan angka yang terbaca.

## Cara memakai di GitHub

1. Buat repo baru (misalnya `seo-geo-audit`) lalu unggah semua file di folder ini, **kecuali** `node_modules/`, `out/`, `report/`, `sample-report/`.
2. Isi `targets.json`:

   ```json
   {
     "primary": { "name": "silicagel.id", "url": "https://silicagel.id/" },
     "competitors": [
       { "name": "Kompetitor A", "url": "https://kompetitor-a.co.id/" },
       { "name": "Kompetitor B", "url": "https://kompetitor-b.co.id/" },
       { "name": "Kompetitor C", "url": "https://kompetitor-c.co.id/" },
       { "name": "Kompetitor D", "url": "https://kompetitor-d.co.id/" }
     ]
   }
   ```

   Maksimal 4 kompetitor (lebih dari itu ditolak). Nama bebas; bila `name` tidak diisi, dipakai nama host.
3. Di repo → **Settings → Pages** → *Build and deployment* → *Deploy from a branch* → branch `main`, folder `/docs` → Save.
4. Tab **Actions** → **SEO GEO Audit (5 situs)** → **Run workflow**.
5. Setelah selesai (± 4–8 menit):
   - Laporan interaktif: `https://<username>.github.io/<repo>/` (folder `docs/index.html` diperbarui otomatis).
   - Ringkasan tabel: tab **Summary** run + file `docs/summary.md`.
   - Artifact `seo-audit-report`: `index.html`, `data.json`, `summary.md`.
   - Data mentah (`data.json`) berisi semua butir, sampel TTFB, resource, dan metrik Lighthouse.

Jadwal harian: 02:00 UTC (09:00 WIB). Ubah di `.github/workflows/seo-audit.yml`. GitHub menonaktifkan workflow terjadwal bila repo 60 hari tanpa aktivitas; karena tiap run meng-commit `docs/`, jadwal tetap hidup — kalau suatu saat berhenti, cukup buka tab Actions → **Run workflow** untuk mengaktifkannya lagi.

> Situs yang memblokir runner GitHub (403/429) atau gagal dimuat akan ditandai **“tidak dapat diakses”** dan tidak diberi peringkat; situs lain tetap dinilai. Bila situs utama tidak dapat dinilai, langkah audit keluar dengan status gagal tetapi laporan tetap diunggah.

## Menjalankan lokal

```bash
npm install                      # Lighthouse + chrome-launcher (butuh Chrome/Chromium)
npm run run                      # Lighthouse lalu audit → folder report/
# atau tanpa Lighthouse (cukup Python 3.10+):
python3 audit.py --targets targets.json --out report --no-html
```

Berguna untuk uji cepat tanpa menyentuh internet (server fixture lokal):

```bash
python3 tests/fixture_server.py --ports 8801,8802,8803 &
python3 -m unittest discover -s tests -v
```

## Struktur

```
audit.py                         orkestrator: target → data → skor → laporan
lh_run.mjs                       Lighthouse mobile via Node (tulis out/lighthouse/<slug>.json)
targets.json                     1 situs utama + maks 4 kompetitor
seo_audit/
  http.py                        klien HTTP (TTFB, redirect, gzip/deflate)
  dom.py                         parser HTML -> pohon Node
  page.py                        ringkasan halaman + SchemaInfo (JSON-LD)
  site.py                        sampel TTFB, robots.txt, llms.txt, sitemap, negosiasi markdown
  checks_seo.py / checks_schema.py / checks_aeo.py / checks_geo.py / checks_aio.py / checks_ttfb.py
  lighthouse.py                  ringkasan laporan Lighthouse -> skor + butir
  scoring.py                     kategori, bobot, skor total
  report_html.py + report.css    laporan HTML mandiri (CSS inline, tanpa aset luar)
  report_md.py                   ringkasan Markdown untuk GITHUB_STEP_SUMMARY
tests/                           tes unit + fixture 3 profil situs (kuat / sedang / lemah)
docs/                            lokasi laporan yang dipublikasikan GitHub Pages
.github/workflows/seo-audit.yml  jadwal harian + workflow_dispatch
```

## Catatan dan batasan

- Cakupan audit: **beranda** tiap situs (satu URL per situs). Halaman produk/artikel tidak dirayapi.
- HTML diambil tanpa mengeksekusi JavaScript — sama seperti yang pertama kali dilihat crawler.
- TTFB diukur dari lokasi runner GitHub Actions, jadi bandingkan angka antar-situs dalam laporan yang sama.
- Skor GEO/AEO/AIO adalah heuristik berbasis aturan umum (bukan alat resmi Google/OpenAI) dan bobotnya mudah diubah di `seo_audit/scoring.py`.
- Laporan memakai `<meta name="robots" content="noindex">` supaya halaman laporan di GitHub Pages tidak ikut terindeks.

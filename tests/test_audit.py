"""Tes unit + uji ujung-ke-ujung memakai server fixture lokal (tanpa internet)."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import fixture_server  # noqa: E402
from seo_audit import checks_aeo, checks_aio, checks_geo, checks_seo, checks_schema, checks_ttfb  # noqa: E402
from seo_audit import report_html, report_md  # noqa: E402
from seo_audit.dom import parse_html, word_count  # noqa: E402
from seo_audit.page import Page, SchemaInfo  # noqa: E402
from seo_audit.scoring import CATEGORY_IDS, category_score, overall_score  # noqa: E402
from seo_audit.site import AI_BOTS, bot_allowed, collect, parse_robots  # noqa: E402
import audit  # noqa: E402


class UnitTests(unittest.TestCase):
    def test_dom_autoclose_and_text(self):
        dom = parse_html("<html><head><title>Halo</title><script>var x='<p>';</script></head>"
                         "<body><p>satu<p>dua<ul><li>a<li>b</ul></body></html>")
        self.assertEqual(dom.find("title").text(), "Halo")
        ps = dom.find_all("p")
        self.assertEqual([p.text() for p in ps], ["satu", "dua"])
        self.assertEqual([li.text() for li in dom.find_all("li")], ["a", "b"])
        self.assertEqual(len(dom.find_all("script")), 1)
        self.assertNotIn("var x", dom.find("body").text())

    def test_word_count(self):
        self.assertEqual(word_count("Silica gel 25% menyerap uap-air."), 5)

    def test_robots_specific_group_wins_and_wildcard(self):
        groups, sitemaps = parse_robots(
            "User-agent: *\nDisallow: /wp-admin/\n\nUser-agent: GPTBot\nDisallow: /\n\n"
            "User-agent: ClaudeBot\nAllow: /\n\nSitemap: https://x.test/sitemap.xml\n"
        )
        self.assertEqual(sitemaps, ["https://x.test/sitemap.xml"])
        self.assertFalse(bot_allowed(groups, "GPTBot"))
        self.assertTrue(bot_allowed(groups, "ClaudeBot"))
        self.assertTrue(bot_allowed(groups, "CCBot"))  # ikut grup *
        groups2, _ = parse_robots("User-agent: *\nDisallow: /\n")
        self.assertFalse(bot_allowed(groups2, "GPTBot"))
        self.assertTrue(bot_allowed([], "GPTBot"))

    def test_schema_single_graph_and_duplicates(self):
        ld1 = {"@context": "https://schema.org", "@graph": [
            {"@type": "Organization", "@id": "https://x/#org", "name": "X"},
            {"@type": "BreadcrumbList", "itemListElement": []},
        ]}
        ld2 = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": []}
        dom = parse_html(
            f'<script type="application/ld+json">{json.dumps(ld1)}</script>'
            f'<script type="application/ld+json">{json.dumps(ld2)}</script>'
            '<script type="application/ld+json">{rusak</script>'
        )
        info = SchemaInfo(dom)
        self.assertEqual(info.blocks_total, 3)
        self.assertEqual(info.blocks_valid, 2)
        self.assertEqual(len(info.errors), 1)
        self.assertEqual(info.duplicates, {"BreadcrumbList": 2})
        self.assertIsNotNone(info.org)
        self.assertTrue(info.has_breadcrumb)
        self.assertEqual(info.blocks[0]["types"], ["BreadcrumbList", "Organization"])

    def test_aeo_question_detection(self):
        for q in ("Apa itu silica gel?", "Bagaimana cara menghitung kebutuhan", "Berapa harga desiccant", "How to store"):
            self.assertTrue(checks_aeo.is_question(q), q)
        for s in ("Produk kami", "Tentang perusahaan"):
            self.assertFalse(checks_aeo.is_question(s), s)

    def test_targets_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "targets.json"
            five = {"primary": {"url": "https://a.test/"}, "competitors": [{"url": f"https://b{i}.test/"} for i in range(5)]}
            p.write_text(json.dumps(five), encoding="utf-8")
            with self.assertRaises(SystemExit):
                audit.load_targets(p)
            four = {"primary": {"url": "https://www.a.test/"}, "competitors": [{"url": "https://b.test/"}, "https://c.test/", {"url": "https://d.test/"}, {"url": "https://e.test/"}]}
            p.write_text(json.dumps(four), encoding="utf-8")
            targets = audit.load_targets(p)
            self.assertEqual([t["role"] for t in targets], ["primary"] + ["competitor"] * 4)
            self.assertEqual(targets[0]["host"], "a.test")
            self.assertEqual(len({t["slug"] for t in targets}), 5)


class EndToEndTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.servers = []
        cls.bases = {}
        for profile in ("kuat", "sedang", "lemah"):
            server = fixture_server.ThreadingHTTPServer(("127.0.0.1", 0), fixture_server.make_handler(profile))
            import threading
            threading.Thread(target=server.serve_forever, daemon=True).start()
            cls.servers.append(server)
            cls.bases[profile] = f"http://127.0.0.1:{server.server_address[1]}/"
        cls.results = {}
        for profile, base in cls.bases.items():
            data, html = collect(base, samples=2, gap=0.05, timeout=10)
            page = Page(html, data["final_url"])
            checks = {
                "seo": checks_seo.run(page),
                "schema": checks_schema.run(page),
                "aeo": checks_aeo.run(page),
                "geo": checks_geo.run(page, data),
                "aio": checks_aio.run(page, data),
                "ttfb": checks_ttfb.run(data),
            }
            scores = {cid: category_score(checks[cid]) for cid in ("seo", "schema", "aeo", "geo", "aio", "ttfb")}
            cls.results[profile] = {"data": data, "page": page, "checks": checks, "scores": scores}

    @classmethod
    def tearDownClass(cls):
        for server in cls.servers:
            server.shutdown()
            server.server_close()

    def test_strong_site_scores_high(self):
        s = self.results["kuat"]
        for cid, minimum in (("seo", 85), ("schema", 85), ("aeo", 85), ("geo", 90), ("aio", 90), ("ttfb", 80)):
            self.assertGreaterEqual(s["scores"][cid], minimum, f"kuat.{cid}={s['scores'][cid]}")

    def test_strong_resources_detected(self):
        res = self.results["kuat"]["data"]["resources"]
        self.assertTrue(res["robots"]["present"])
        self.assertEqual(res["llms"]["status"], 200)
        self.assertTrue(res["llms"]["has_h1"])
        self.assertEqual(res["llms_full"]["status"], 200)
        self.assertTrue(res["sitemap"]["found"])
        self.assertEqual(res["sitemap"]["count"], 8)
        self.assertTrue(res["markdown"]["is_markdown"])
        self.assertEqual(res["markdown"]["content_type"].split(";")[0], "text/markdown")

    def test_medium_and_weak_detect_problems(self):
        mid = self.results["sedang"]
        weak = self.results["lemah"]
        self.assertTrue(mid["data"]["resources"]["robots"]["present"])
        self.assertEqual(mid["data"]["resources"]["llms_full"]["status"], 404)
        self.assertFalse(mid["data"]["resources"]["markdown"]["is_markdown"])
        self.assertFalse(weak["data"]["resources"]["sitemap"]["found"])
        self.assertEqual(weak["data"]["resources"]["llms"]["status"], 404)
        blocked_mid = [name for name, _ in AI_BOTS if not bot_allowed(mid["data"]["resources"]["robots"]["groups"], name)]
        self.assertEqual(sorted(blocked_mid), ["CCBot", "GPTBot"])
        blocked_weak = [name for name, _ in AI_BOTS if not bot_allowed(weak["data"]["resources"]["robots"]["groups"], name)]
        self.assertEqual(len(blocked_weak), len(AI_BOTS))

    def test_score_ordering(self):
        for cid in ("seo", "schema", "aeo", "geo", "aio"):
            strong = self.results["kuat"]["scores"][cid]
            mid = self.results["sedang"]["scores"][cid]
            weak = self.results["lemah"]["scores"][cid]
            self.assertGreaterEqual(strong, mid, f"{cid}: kuat {strong} < sedang {mid}")
            self.assertGreater(mid, weak, f"{cid}: sedang {mid} <= lemah {weak}")

    def test_report_renders(self):
        targets = [
            {"slug": "kuat", "name": "Situs Kuat", "url": self.bases["kuat"], "host": "127.0.0.1", "role": "primary"},
            {"slug": "sedang", "name": "Situs Sedang", "url": self.bases["sedang"], "host": "127.0.0.1", "role": "competitor"},
            {"slug": "lemah", "name": "Situs <Lemah>", "url": self.bases["lemah"], "host": "127.0.0.1", "role": "competitor"},
        ]
        sites = []
        for t in targets:
            r = self.results[t["slug"]]
            scores = dict(r["scores"])
            scores["lighthouse"] = None
            sites.append({
                "slug": t["slug"], "name": t["name"], "url": t["url"], "host": t["host"], "role": t["role"],
                "reachable": True, "error": "", "http": {"final_url": t["url"], "status": 200, "bytes": r["data"]["bytes"],
                "cache": r["data"]["cache"], "encoding": r["data"]["encoding"], "server": "", "redirects": []},
                "ttfb": r["data"]["ttfb"], "resources": r["data"]["resources"],
                "page": {"title": r["page"].title, "description": r["page"].meta.get("description", ""), "h1": "", "words": 700, "lang": "id", "canonical": "", "robots_meta": ""},
                "lighthouse": None, "checks": {**r["checks"], "lighthouse": None},
                "scores": scores, "overall": overall_score(scores),
            })
        args = SimpleNamespace(title="Uji", mode="sample", samples=2, gap=0.05)
        report = audit.build_report(targets, sites, args)
        self.assertEqual(report["sites"][0]["rank"], 1)
        self.assertIsNotNone(report["sites"][0]["overall"])
        md = report_md.render(report)
        self.assertIn("| # | Situs | Total |", md)
        self.assertIn("Situs Kuat", md)
        self.assertIn("Data sampel", md)
        html = report_html.render(report)
        self.assertTrue(html.startswith("<!doctype html>"))
        self.assertIn("Peringkat keseluruhan", html)
        self.assertIn("Situs &lt;Lemah&gt;", html)   # di-escape
        self.assertNotIn("Situs <Lemah>", html)
        self.assertIn("Yang perlu dibenahi", html)
        self.assertIn("Lighthouse", html)
        self.assertNotIn("None</", html)
        self.assertNotIn(">None<", html)
        # versi Inggris + tombol bahasa
        report["meta"]["title_en"] = "Scoreboard for test"
        en = report_html.render(report, lang="en", switch=True)
        self.assertIn('<html lang="en">', en)
        self.assertIn("Scoreboard for test", en)
        self.assertIn("(ours)", en)
        self.assertNotIn("(kita)", en)
        self.assertIn("sga-lang", en)
        self.assertIn("index.en.html", en)
        for txt in ("Good", "Fair", "Needs work", "Overall ranking", "How scoring works", "What to fix"):
            if txt in ("Good", "Fair", "Needs work"):
                report["sites"][0]["overall"] = 50
                en2 = report_html.render(report, lang="en", switch=True)
                self.assertTrue(any(w in en2 for w in ("Good", "Fair", "Needs work")), txt)
            else:
                self.assertIn(txt, en)
        en_md = report_md.render(report, lang="en")
        self.assertIn("Scoreboard for test", en_md)
        self.assertIn("(ours)", en_md)
        self.assertIn("Needs work", en_md)
        self.assertIn("Biggest opportunities", en_md)
        # situs tak terakses muncul sekali di tabel dan tidak dihitung di "rank X of Y"
        report["sites"].append({**report["sites"][1], "slug": "mati", "name": "Situs Mati", "role": "competitor",
                                "reachable": False, "error": "TimeoutError: timed out", "scores": {}, "overall": None, "rank": None})
        report["sites"][0]["rank"] = 1
        md2 = report_md.render(report)
        self.assertEqual(md2.count("| – | Situs Mati |"), 1)
        self.assertEqual(md2.count("Situs Mati"), 2)  # peringatan + satu baris tabel
        self.assertIn("peringkat 1 dari 3", md2)


class RetryTests(unittest.TestCase):
    """Situs yang gagal dihubungi karena gangguan sesaat dicoba sekali lagi di akhir."""

    def test_unreachable_site_is_retried_once(self):
        targets = [
            {"slug": "utama", "name": "Utama", "url": "https://utama.test/", "host": "utama.test", "role": "primary"},
            {"slug": "mati", "name": "Mati", "url": "https://mati.test/", "host": "mati.test", "role": "competitor"},
        ]
        args = SimpleNamespace(site_gap=0)
        calls = []

        def fake_audit_site(target, args, lh_dir):
            calls.append(target["slug"])
            fail = target["slug"] == "mati" and calls.count("mati") == 1
            return {"slug": target["slug"], "name": target["name"], "role": target["role"],
                    "reachable": not fail, "error": "TimeoutError: timed out" if fail else "",
                    "overall": None if fail else 70}

        sleeps = []
        real_audit, real_sleep = audit.audit_site, audit.time.sleep
        audit.audit_site, audit.time.sleep = fake_audit_site, sleeps.append
        try:
            sites = audit.audit_targets(targets, args, None)
        finally:
            audit.audit_site, audit.time.sleep = real_audit, real_sleep
        self.assertEqual(calls, ["utama", "mati", "mati"])
        self.assertEqual([s["reachable"] for s in sites], [True, True])
        self.assertEqual(sleeps[-1], 5.0)  # jeda sebelum putaran ulang
        self.assertEqual(sleeps.count(5.0), 1)  # sekali saja, tidak berulang

    def test_retry_gives_up_for_really_dead_site(self):
        targets = [{"slug": "mati", "name": "Mati", "url": "https://mati.test/", "host": "mati.test", "role": "primary"}]
        calls = []

        def fake_audit_site(target, args, lh_dir):
            calls.append(target["slug"])
            return {"slug": "mati", "name": "Mati", "role": "primary", "reachable": False,
                    "error": "TimeoutError: timed out", "overall": None}

        real_audit, real_sleep = audit.audit_site, audit.time.sleep
        audit.audit_site, audit.time.sleep = fake_audit_site, (lambda s: None)
        try:
            sites = audit.audit_targets(targets, SimpleNamespace(site_gap=0), None)
        finally:
            audit.audit_site, audit.time.sleep = real_audit, real_sleep
        self.assertEqual(calls, ["mati", "mati"])  # hanya sekali diulang
        self.assertFalse(sites[0]["reachable"])


class PartialLighthouseTests(unittest.TestCase):
    """Halaman gagal diambil (timeout) tetapi Lighthouse berhasil: skor Lighthouse tetap dipakai."""

    LHR = {
        "categories": {
            "performance": {"score": 0.36}, "seo": {"score": 1.0},
            "accessibility": {"score": 0.72}, "best-practices": {"score": 0.71},
        },
        "audits": {
            "largest-contentful-paint": {"numericValue": 6700, "displayValue": "6.7 s", "score": 0.08},
            "cumulative-layout-shift": {"numericValue": 0.67, "displayValue": "0.67", "score": 0.08},
            "total-blocking-time": {"numericValue": 10, "displayValue": "10 ms", "score": 1},
        },
    }

    def test_unreachable_site_with_lighthouse_keeps_lighthouse_score(self):
        with tempfile.TemporaryDirectory() as tmp:
            lh_dir = Path(tmp)
            (lh_dir / "mati.json").write_text(json.dumps(self.LHR), encoding="utf-8")
            target = {"slug": "mati", "name": "Mati", "url": "https://mati.test/", "host": "mati.test", "role": "primary"}
            args = SimpleNamespace(samples=2, gap=0.05, timeout=1)
            empty = ({"url": target["url"], "final_url": target["url"], "status": 0, "bytes": 0,
                      "error": "TimeoutError: timed out", "cache": "", "encoding": "", "server": "", "redirects": [],
                      "ttfb": {"samples": [], "median_ms": None}, "resources": {}}, "")
            real_collect = audit.collect
            audit.collect = lambda *a, **k: empty
            try:
                site = audit.audit_site(target, args, lh_dir)
            finally:
                audit.collect = real_collect
        self.assertFalse(site["reachable"])
        self.assertEqual(site["error"], "TimeoutError: timed out")
        self.assertIsNone(site["overall"])
        self.assertIsNotNone(site["scores"]["lighthouse"])
        for cid in ("ttfb", "seo", "schema", "aeo", "geo", "aio"):
            self.assertIsNone(site["scores"][cid], cid)
        self.assertTrue(site["checks"]["lighthouse"])

        report = audit.build_report([target], [site], SimpleNamespace(title="Uji", mode="live", samples=2, gap=0.05))
        md = report_md.render(report)
        self.assertIn("Lighthouse tetap terukur (Perf 36 · SEO 100 · A11y 72 · BP 71)", md)
        self.assertNotIn("peringkat", md)  # tidak diberi peringkat
        htm = report_html.render(report, lang="id")
        self.assertIn("Lighthouse tetap terukur", htm)
        self.assertIn("†", htm)
        htm_en = report_html.render(report, lang="en")
        self.assertIn("Lighthouse still ran", htm_en)


class CacheVariantTests(unittest.TestCase):
    """Cache yang menyajikan markdown untuk Accept: text/html harus terdeteksi, bukan dinilai sebagai halaman.

    Mode "sekali": URL / tanpa parameter menyajikan text/markdown (cache tertukar), URL dengan
    parameter unik (_sgaudit=...) menyajikan HTML — persis kasus cache LiteSpeed silicagel.id.
    Mode "selalu": semua permintaan ke / menyajikan markdown, termasuk setelah cache-buster.
    """

    HTML = (
        "<!doctype html><html lang=\"id\"><head><meta charset=\"utf-8\">"
        "<title>Contoh — Silica Gel</title>"
        "<meta name=\"description\" content=\"Panduan silica gel untuk industri dan ekspor.\">"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
        "<link rel=\"canonical\" href=\"/\">"
        "</head><body><h1>Panduan silica gel</h1>"
        "<p>Isi halaman HTML yang sebenarnya, bukan varian markdown.</p></body></html>"
    )
    MD = "# Silica Gel\n\nVarian markdown yang tertukar dari cache.\n"

    @classmethod
    def setUpClass(cls):
        import threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        html_body, md_body = cls.HTML.encode(), cls.MD.encode()

        def make(mode: str):
            class Handler(BaseHTTPRequestHandler):
                protocol_version = "HTTP/1.1"

                def log_message(self, *args):
                    pass

                def _send(self, status: int, body: bytes, ctype: str):
                    self.send_response(status)
                    self.send_header("Content-Type", ctype)
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    if self.command != "HEAD":
                        self.wfile.write(body)

                def do_HEAD(self):
                    self.do_GET()

                def do_GET(self):
                    path, _, query = self.path.partition("?")
                    accept = (self.headers.get("Accept") or "").lower()
                    if path == "/":
                        if "text/markdown" in accept:
                            return self._send(200, md_body, "text/markdown; charset=utf-8")
                        if mode == "always" or "_sgaudit=" not in query:
                            return self._send(200, md_body, "text/markdown; charset=utf-8")
                        return self._send(200, html_body, "text/html; charset=UTF-8")
                    return self._send(404, b"not found", "text/plain; charset=utf-8")

            server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            cls.servers.append(server)
            return f"http://127.0.0.1:{server.server_address[1]}/"

        cls.servers = []
        cls.once_base = make("once")
        cls.always_base = make("always")

    @classmethod
    def tearDownClass(cls):
        for server in cls.servers:
            server.shutdown()
            server.server_close()

    def test_markdown_variant_is_recorded_and_html_refetched(self):
        target = {"slug": "varian", "name": "Varian", "url": self.once_base, "host": "127.0.0.1", "role": "primary"}
        args = SimpleNamespace(samples=2, gap=0.05, timeout=5)
        site = audit.audit_site(target, args, None)

        self.assertTrue(site["reachable"])
        self.assertEqual(site["page"]["h1"], "Panduan silica gel")
        self.assertIn("Contoh", site["page"]["title"])
        # Varian non-HTML dicatat terpisah, konten dinilai dari HTML hasil ambil ulang.
        self.assertTrue(site["variant"]["content_type"].startswith("text/markdown"))
        self.assertGreater(site["variant"]["bytes"], 0)
        self.assertTrue(site["variant_retry"]["used"])
        self.assertTrue(site["variant_retry"]["got_html"])
        self.assertEqual(site["http"]["content_type"], "text/html")
        self.assertEqual(site["http"]["final_url"], self.once_base)  # tanpa parameter cache-buster
        self.assertTrue(all("markdown" in (s.get("ctype") or "") for s in site["ttfb"]["samples"]))

        geo = {c["id"]: c for c in site["checks"]["geo"]}
        self.assertIn("geo_html_variant", geo)
        self.assertEqual(geo["geo_html_variant"]["ratio"], 0.0)
        self.assertIn("2/2 permintaan HTML dapat text/markdown", geo["geo_html_variant"]["detail"])
        self.assertIn("cache-buster", geo["geo_html_variant"]["detail"])

        report = audit.build_report([target], [site], SimpleNamespace(title="Uji varian", mode="live", samples=2, gap=0.05))
        md = report_md.render(report)
        self.assertIn("⚠️", md)
        self.assertIn("beranda mengirim text/markdown", md)
        self.assertIn("HTML setelah URL unik", md)
        md_en = report_md.render(report, lang="en")
        self.assertIn("homepage served text/markdown", md_en)
        self.assertIn("unique URL", md_en)
        htm = report_html.render(report, lang="id")
        self.assertIn("Varian cache tertukar", htm)
        self.assertIn("text/markdown", htm)
        self.assertIn("text/html", htm)
        self.assertIn("Cache served the wrong variant", report_html.render(report, lang="en"))

    def test_always_markdown_site_is_not_scored_as_a_page(self):
        target = {"slug": "selalu", "name": "Selalu", "url": self.always_base, "host": "127.0.0.1", "role": "primary"}
        args = SimpleNamespace(samples=2, gap=0.05, timeout=5)
        data, html = collect(self.always_base, samples=2, gap=0.05, timeout=5)
        self.assertEqual(html, "")
        self.assertTrue(data["variant"]["content_type"].startswith("text/markdown"))
        self.assertTrue(data["variant_retry"]["used"])
        self.assertFalse(data["variant_retry"]["got_html"])
        self.assertEqual(data["final_url"], self.always_base)

        site = audit.audit_site(target, args, None)
        self.assertFalse(site["reachable"])
        self.assertIn("HTTP 200", site["error"])
        self.assertIsNone(site["overall"])
        self.assertTrue(site["variant"])


if __name__ == "__main__":
    unittest.main()

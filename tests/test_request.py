"""Tes validasi permintaan audit dari form issue (tanpa internet)."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from seo_audit import request as req  # noqa: E402

FORM_BODY = """### URL website

https://Contoh.co.id/produk?utm=1#bagian

### Konfirmasi

- [X] Website ini milik saya atau saya punya izin untuk mengauditnya, dan saya paham batas satu permintaan per akun.
"""


class RequestTests(unittest.TestCase):
    def test_parse_form_body(self):
        sections = req.parse_body(FORM_BODY)
        self.assertIn(req.FIELD_URL, sections)
        self.assertEqual(sections[req.FIELD_URL], "https://Contoh.co.id/produk?utm=1#bagian")

    def test_extract_prefers_url_field_then_first_url(self):
        self.assertEqual(req.extract_raw_url(FORM_BODY), "https://Contoh.co.id/produk?utm=1#bagian")
        plain = "Tolong audit situs saya https://toko.example.com/ ya, terima kasih"
        self.assertEqual(req.extract_raw_url(plain), "https://toko.example.com/")
        self.assertEqual(req.extract_raw_url("tanpa url sama sekali"), "")
        # kalimat pengantar di kolom URL tetap terbaca
        self.assertEqual(req.extract_raw_url("### URL website\n\nwebsite saya yang mau diaudit: contoh.com\n"), "contoh.com")
        self.assertEqual(req.extract_raw_url("### URL website\n\nhttps://contoh.com/.\n"), "https://contoh.com/")

    def test_confirmation_must_be_checked(self):
        self.assertTrue(req.is_confirmed(FORM_BODY))
        unchecked = "### URL website\n\ncontoh.com\n\n### Konfirmasi\n\n- [ ] Website ini milik saya\n"
        self.assertFalse(req.is_confirmed(unchecked))
        self.assertFalse(req.is_confirmed("### URL website\n\ncontoh.com\n"))
        result = req.parse_request(unchecked)
        self.assertEqual(result["valid"], "false")
        self.assertIn("Konfirmasi", result["error"])
        self.assertEqual(result["url"], "")
        manual = req.parse_request("Tolong audit https://contoh.com/ ya")
        self.assertEqual(manual["valid"], "false")
        self.assertIn("Konfirmasi", manual["error"])

    def test_normalize_valid(self):
        self.assertEqual(req.normalize_url("contoh.com"), ("https://contoh.com/", "contoh.com"))
        self.assertEqual(req.normalize_url("https://www.Contoh.com/a?b=1#x"), ("https://www.contoh.com/a?b=1", "contoh.com"))
        self.assertEqual(req.normalize_url("http://contoh.com:80"), ("http://contoh.com/", "contoh.com"))
        self.assertEqual(req.normalize_url("https://contoh.com:8443/x"), ("https://contoh.com:8443/x", "contoh.com"))
        self.assertEqual(req.normalize_url("HTTPS://Contoh.COM"), ("https://contoh.com/", "contoh.com"))

    def test_normalize_rejects(self):
        bad = [
            "", "_No response_", "ftp://contoh.com/", "mailto:a@contoh.com", "javascript:alert(1)",
            "localhost", "http://localhost:8080/", "http://127.0.0.1/", "http://192.168.1.5/",
            "http://[::1]/", "http://intranet/", "http://printer.local/", "http://user:pass@contoh.com/",
            "http://contoh..com/", "http://con toh.com/", "https://contoh.com/" + "a" * 300,
        ]
        for raw in bad:
            with self.subTest(raw=raw[:40]):
                with self.assertRaises(ValueError):
                    req.normalize_url(raw)

    def test_parse_request_results_and_slug(self):
        ok = req.parse_request(FORM_BODY)
        self.assertEqual(ok["valid"], "true")
        self.assertEqual(ok["url"], "https://contoh.co.id/produk?utm=1")
        self.assertEqual(ok["host"], "contoh.co.id")
        self.assertEqual(ok["slug"], "contoh-co-id")
        bad = req.parse_request("### URL website\n\n_No response_\n\n### Konfirmasi\n\n- [X] ok")
        self.assertEqual(bad["valid"], "false")
        self.assertTrue(bad["error"])
        self.assertEqual(bad["url"], "")

    def test_cli_writes_github_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            body = Path(tmp) / "issue.md"
            body.write_text(FORM_BODY, encoding="utf-8")
            out = Path(tmp) / "out.txt"
            old = os.environ.get("GITHUB_OUTPUT")
            os.environ["GITHUB_OUTPUT"] = str(out)
            try:
                self.assertEqual(req.main([str(body)]), 0)
            finally:
                if old is None:
                    os.environ.pop("GITHUB_OUTPUT", None)
                else:
                    os.environ["GITHUB_OUTPUT"] = old
            lines = out.read_text(encoding="utf-8").splitlines()
            self.assertIn("valid=true", lines)
            self.assertIn("url=https://contoh.co.id/produk?utm=1", lines)
            self.assertIn("slug=contoh-co-id", lines)
            self.assertIn("error=", lines)


if __name__ == "__main__":
    unittest.main()

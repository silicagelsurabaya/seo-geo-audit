"""Tes catatan akun yang sudah memakai jatah audit (1× per akun)."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from seo_audit import ledger  # noqa: E402

ENTRY = {"issue": 7, "url": "https://contoh.com/", "slug": "contoh-com", "report": "requests/contoh-com/", "at": "2026-12-19T13:00:00+00:00"}


class LedgerTests(unittest.TestCase):
    def test_missing_file_is_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = ledger.load(Path(tmp) / "requests.json")
            self.assertEqual(data, {"accounts": {}})
            self.assertIsNone(ledger.lookup(data, "budi"))

    def test_record_and_lookup_case_insensitive(self):
        data = {"accounts": {}}
        self.assertTrue(ledger.record(data, "Budi", ENTRY))
        self.assertEqual(data["accounts"]["budi"]["login"], "Budi")
        self.assertIsNotNone(ledger.lookup(data, "BUDI"))
        self.assertIsNotNone(ledger.lookup(data, " budi "))
        self.assertIsNone(ledger.lookup(data, "siti"))
        self.assertIsNone(ledger.lookup(data, ""))
        # kedua kalinya ditolak
        self.assertFalse(ledger.record(data, "budi", ENTRY))
        self.assertEqual(len(data["accounts"]), 1)

    def test_record_rejects_empty_login(self):
        with self.assertRaises(ValueError):
            ledger.record({"accounts": {}}, "  ", ENTRY)

    def test_save_load_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "requests.json"
            data = {"accounts": {}}
            ledger.record(data, "Budi", ENTRY)
            ledger.save(path, data)
            again = ledger.load(path)
            self.assertEqual(again["accounts"]["budi"]["issue"], 7)
            self.assertTrue(path.read_text(encoding="utf-8").endswith("\n"))
            self.assertFalse((Path(tmp) / "requests.json.tmp").exists())

    def test_load_rejects_wrong_shape(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "requests.json"
            path.write_text("[1, 2, 3]", encoding="utf-8")
            with self.assertRaises(ValueError):
                ledger.load(path)

    def _env(self, out: Path):
        old = os.environ.get("GITHUB_OUTPUT")
        os.environ["GITHUB_OUTPUT"] = str(out)
        return old

    def test_cli_check_and_record(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger_path = Path(tmp) / "requests.json"
            out = Path(tmp) / "out.txt"
            old = self._env(out)
            try:
                self.assertEqual(ledger.main(["check", str(ledger_path), "Budi"]), 0)
                self.assertIn("used=false", out.read_text(encoding="utf-8").splitlines())
                self.assertEqual(
                    ledger.main(["record", str(ledger_path), "Budi", "7", "https://contoh.com/", "contoh-com", "requests/contoh-com/"]), 0
                )
                self.assertEqual(ledger.main(["check", str(ledger_path), "budi"]), 0)
                lines = out.read_text(encoding="utf-8").splitlines()
                self.assertIn("used=true", lines)
                self.assertIn("issue=7", lines)
                self.assertIn("report=requests/contoh-com/", lines)
                # akun yang sama tidak bisa dicatat dua kali
                self.assertEqual(
                    ledger.main(["record", str(ledger_path), "BUDI", "8", "https://lain.com/", "lain-com", "requests/lain-com/"]), 3
                )
                saved = json.loads(ledger_path.read_text(encoding="utf-8"))
                self.assertEqual(list(saved["accounts"]), ["budi"])
                self.assertEqual(saved["accounts"]["budi"]["issue"], 7)
            finally:
                if old is None:
                    os.environ.pop("GITHUB_OUTPUT", None)
                else:
                    os.environ["GITHUB_OUTPUT"] = old

    def test_cli_usage_errors(self):
        self.assertEqual(ledger.main(["check"]), 2)
        self.assertEqual(ledger.main(["record", "x"]), 2)
        self.assertEqual(ledger.main(["unknown", "a", "b"]), 2)


if __name__ == "__main__":
    unittest.main()

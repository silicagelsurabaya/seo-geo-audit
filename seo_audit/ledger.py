"""Catatan akun GitHub yang sudah memakai jatah audit (batas 1× per akun).

Disimpan di `requests.json` pada root repo:

    {
      "accounts": {
        "login": {
          "login": "Login", "issue": 12, "url": "https://contoh.com/",
          "slug": "contoh-com", "report": "requests/contoh-com/",
          "at": "2026-12-19T13:00:00+00:00"
        }
      }
    }

Dipakai workflow `.github/workflows/audit-request.yml`:

    python3 -m seo_audit.ledger check requests.json <login>
        -> $GITHUB_OUTPUT: used=true|false, issue=, report=, when=

    python3 -m seo_audit.ledger record requests.json <login> <issue> <url> <slug> <report>
        -> $GITHUB_OUTPUT: recorded=true|false (kode keluar 3 bila akun sudah tercatat)
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys
from pathlib import Path

KEYS_CHECK = ("used", "issue", "report", "when")
KEYS_RECORD = ("recorded",)


def load(path: str | os.PathLike) -> dict:
    """Baca catatan; berkas yang belum ada dianggap kosong."""
    p = Path(path)
    if not p.exists():
        return {"accounts": {}}
    data = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("accounts"), dict):
        raise ValueError(f"{p}: format catatan tidak dikenali (harus {{'accounts': {{...}}}})")
    return data


def lookup(ledger: dict, login: str) -> dict | None:
    """Entri milik akun (tanpa membedakan huruf besar/kecil), atau None."""
    key = (login or "").strip().lower()
    if not key:
        return None
    hit = ledger.get("accounts", {}).get(key)
    return hit if isinstance(hit, dict) else None


def record(ledger: dict, login: str, entry: dict) -> bool:
    """Catat akun bila belum ada. True bila ditambahkan, False bila sudah tercatat."""
    key = (login or "").strip().lower()
    if not key:
        raise ValueError("login kosong")
    accounts = ledger.setdefault("accounts", {})
    if key in accounts:
        return False
    accounts[key] = {"login": (login or "").strip(), **entry}
    return True


def save(path: str | os.PathLike, ledger: dict) -> None:
    p = Path(path)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(ledger, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(p)


def write_outputs(result: dict, path: str | None = None) -> None:
    out = path if path is not None else os.environ.get("GITHUB_OUTPUT")
    if not out:
        return
    with open(out, "a", encoding="utf-8") as fh:
        for key, value in result.items():
            fh.write(f"{key}={value}\n")


def _usage() -> int:
    print(
        "pemakaian:\n"
        "  python3 -m seo_audit.ledger check <requests.json> <login>\n"
        "  python3 -m seo_audit.ledger record <requests.json> <login> <issue> <url> <slug> <report>",
        file=sys.stderr,
    )
    return 2


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) == 3 and argv[0] == "check":
        path, login = argv[1], argv[2]
        if not login.strip():
            return _usage()
        hit = lookup(load(path), login)
        result = {
            "used": "true" if hit else "false",
            "issue": str(hit.get("issue", "")) if hit else "",
            "report": str(hit.get("report", "")) if hit else "",
            "when": str(hit.get("at", "")) if hit else "",
        }
        write_outputs(result)
        if hit:
            print(f"Akun {login} sudah memakai jatah: issue #{hit.get('issue')} ({hit.get('report') or 'tanpa laporan'})")
        else:
            print(f"Akun {login} belum pernah memakai jatah.")
        return 0

    if len(argv) == 7 and argv[0] == "record":
        path, login, issue, url, slug, report = argv[1:7]
        if not login.strip():
            return _usage()
        try:
            issue_no = int(issue)
        except ValueError:
            return _usage()
        ledger = load(path)
        entry = {
            "issue": issue_no,
            "url": url,
            "slug": slug,
            "report": report,
            "at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        }
        if record(ledger, login, entry):
            save(path, ledger)
            write_outputs({"recorded": "true"})
            print(f"Tercatat: {login} → {report} (issue #{issue_no})")
            return 0
        write_outputs({"recorded": "false"})
        print(f"Tidak dicatat: akun {login} sudah ada di catatan.", file=sys.stderr)
        return 3

    return _usage()


if __name__ == "__main__":
    raise SystemExit(main())

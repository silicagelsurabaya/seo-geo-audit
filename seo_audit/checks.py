"""Struktur satu butir pemeriksaan dan fungsi skor kategori."""
from __future__ import annotations

from .scoring import category_score


def chk(check_id: str, label: str, weight: float, ratio: float, detail: str = "") -> dict:
    ratio = max(0.0, min(1.0, float(ratio)))
    return {
        "id": check_id,
        "label": label,
        "weight": weight,
        "ratio": round(ratio, 3),
        "detail": detail,
    }


def status_of(ratio: float) -> str:
    if ratio >= 0.999:
        return "lulus"
    if ratio > 0:
        return "sebagian"
    return "gagal"


def summarize(checks: list[dict]) -> float:
    """Skor 0–100 dari daftar butir (bobot x rasio)."""
    return category_score(checks)

"""TTFB — waktu byte pertama (median beberapa permintaan)."""
from __future__ import annotations

from .checks import chk


def ttfb_score(ms: float) -> float:
    """Skor 0–100 dari TTFB (ms). Ambang: ≤200 ms sempurna, ≤800 ms baik, >1.800 ms buruk."""
    t = ms / 1000.0
    if t <= 0.2:
        return 100.0
    if t <= 0.8:
        return 100.0 - (t - 0.2) / 0.6 * 40.0
    if t <= 1.8:
        return 60.0 - (t - 0.8) / 1.0 * 40.0
    if t <= 4.0:
        return 20.0 - (t - 1.8) / 2.2 * 20.0
    return 0.0


def run(site: dict) -> list[dict]:
    ttfb = site.get("ttfb") or {}
    med = ttfb.get("median_ms")
    first = ttfb.get("first_ms")
    if med is None:
        return [chk("ttfb_median", "TTFB median", 70, 0.0, "tidak ada respons sukses"),
                chk("ttfb_stability", "Konsistensi antar-permintaan", 20, 0.0, "-"),
                chk("ttfb_first", "Permintaan pertama (cache dingin)", 10, 0.0, "-")]

    lo, hi = ttfb.get("min_ms") or med, ttfb.get("max_ms") or med
    spread = hi - lo
    stability = 1.0 if spread <= 200 else (0.6 if spread <= 600 else (0.3 if spread <= 1500 else 0.0))
    cache = site.get("cache") or ""
    return [
        chk("ttfb_median", "TTFB median", 70, ttfb_score(med) / 100.0,
            f"{med} ms (skor {round(ttfb_score(med))}) — target baik ≤ 800 ms" + (f" · {cache}" if cache else "")),
        chk("ttfb_stability", "Konsistensi antar-permintaan", 20, stability,
            f"min {lo} ms · maks {hi} ms · selisih {spread} ms"),
        chk("ttfb_first", "Permintaan pertama (cache dingin)", 10, ttfb_score(first or med) / 100.0,
            f"{first} ms" if first else "-"),
    ]

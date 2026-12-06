"""
metricas.py — Embudo web → Telegram (contadores agregados, sin PII).
"""
from __future__ import annotations

import storage

EVENTOS_VALIDOS = frozenset({
    "cta_click",
    "share",
    "telegram_start",
    "telegram_start_deeplink",
})


def registrar(evento: str, delta: int = 1) -> None:
    storage.incrementar_metrica(evento, delta=delta)


def resumen() -> dict[str, int]:
    return storage.resumen_metricas()

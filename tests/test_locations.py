"""Cobertura de ciudades monitoreadas."""
from __future__ import annotations

from locations import DEFAULT_LUGAR, LUGARES
from telegram_handlers import resolver_lugar


def test_hay_al_menos_25_ciudades():
    assert len(LUGARES) >= 25
    assert DEFAULT_LUGAR in LUGARES


def test_ciudades_nuevas_resolubles():
    for cid in (
        "armenia", "neiva", "popayan", "valledupar", "sincelejo",
        "tunja", "riohacha", "quibdo", "yopal", "florencia", "arauca",
    ):
        assert cid in LUGARES
        assert resolver_lugar(cid) == cid
        nombre = LUGARES[cid]["nombre"].split(",")[0]
        assert resolver_lugar(nombre) == cid


def test_cada_lugar_tiene_bbox_y_coords():
    for cid, datos in LUGARES.items():
        assert "lat" in datos and "lon" in datos
        assert "bbox" in datos and len(datos["bbox"]) == 4
        assert datos["zona_electricidad"] == "CO"

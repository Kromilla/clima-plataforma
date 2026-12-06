"""Cobertura de ciudades monitoreadas."""
from __future__ import annotations

from locations import (
    DEFAULT_LUGAR,
    LUGARES,
    REGIONES,
    ciudades_de_region,
    lugar_mas_cercano,
)
from telegram_handlers import resolver_lugar


def test_todas_las_capitales_departamentales():
    assert len(LUGARES) == 32
    assert DEFAULT_LUGAR in LUGARES
    for cid in (
        "leticia", "mitu", "inirida", "puerto-carreno",
        "san-andres", "mocoa", "san-jose-del-guaviare",
    ):
        assert cid in LUGARES


def test_regiones_cubren_todas_las_ciudades():
    cubiertas: set[str] = set()
    for rid in REGIONES:
        cubiertas.update(ciudades_de_region(rid))
    assert cubiertas == set(LUGARES.keys())


def test_ciudades_nuevas_resolubles():
    for cid in (
        "armenia", "neiva", "popayan", "valledupar", "sincelejo",
        "tunja", "riohacha", "quibdo", "yopal", "florencia", "arauca",
        "leticia", "mitu", "san-andres", "mocoa",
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


def test_lugar_mas_cercano_bogota():
    cid, km = lugar_mas_cercano(4.71, -74.07)
    assert cid == "bogota"
    assert km < 5


def test_lugar_mas_cercano_leticia():
    cid, km = lugar_mas_cercano(-4.21, -69.94)
    assert cid == "leticia"
    assert km < 5

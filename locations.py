# Ciudades monitoreadas: las 32 capitales departamentales de Colombia + Bogotá.
# Agregar/quitar = editar la lista; cero cambios en el resto del código (el
# collector itera LUGARES, la API expone lugar_id, el dashboard lo pasa siempre).
#
# El bbox (para FIRMS) se calcula del lat/lon: menos propenso a errores que
# escribir 33 recuadros a mano.
# zona_electricidad = "CO": XM publica la intensidad de la red NACIONAL, así que
# la energía es la misma para todas; el aire, el clima y los incendios sí son
# locales (dependen del lat/lon y el bbox).


def _bbox(lat: float, lon: float, dlat: float = 0.15, dlon: float = 0.20) -> tuple:
    return (round(lon - dlon, 3), round(lat - dlat, 3), round(lon + dlon, 3), round(lat + dlat, 3))


# (id, nombre, lat, lon). Santa Marta primero: default histórico.
# Las 32 capitales departamentales (Bogotá cubre DC / Cundinamarca).
# El collector va secuencial con pausa corta entre ciudades para no saturar Open-Meteo.
_CIUDADES = [
    ("santa-marta", "Santa Marta", 11.2408, -74.1990),
    ("bogota", "Bogotá", 4.7110, -74.0721),
    ("medellin", "Medellín", 6.2442, -75.5812),
    ("cali", "Cali", 3.4516, -76.5320),
    ("barranquilla", "Barranquilla", 10.9685, -74.7813),
    ("cartagena", "Cartagena", 10.3910, -75.4794),
    ("cucuta", "Cúcuta", 7.8939, -72.5078),
    ("bucaramanga", "Bucaramanga", 7.1193, -73.1227),
    ("pereira", "Pereira", 4.8133, -75.6961),
    ("ibague", "Ibagué", 4.4389, -75.2322),
    ("manizales", "Manizales", 5.0703, -75.5138),
    ("villavicencio", "Villavicencio", 4.1420, -73.6266),
    ("pasto", "Pasto", 1.2136, -77.2811),
    ("monteria", "Montería", 8.7479, -75.8814),
    ("armenia", "Armenia", 4.5339, -75.6811),
    ("neiva", "Neiva", 2.9273, -75.2819),
    ("popayan", "Popayán", 2.4448, -76.6147),
    ("valledupar", "Valledupar", 10.4631, -73.2532),
    ("sincelejo", "Sincelejo", 9.3047, -75.3978),
    ("tunja", "Tunja", 5.5353, -73.3678),
    ("riohacha", "Riohacha", 11.5444, -72.9072),
    ("quibdo", "Quibdó", 5.6947, -76.6611),
    ("yopal", "Yopal", 5.3378, -72.3958),
    ("florencia", "Florencia", 1.6144, -75.6062),
    ("arauca", "Arauca", 7.0762, -70.7105),
    ("mocoa", "Mocoa", 1.1522, -76.6513),
    ("san-jose-del-guaviare", "San José del Guaviare", 2.5729, -72.6459),
    ("leticia", "Leticia", -4.2153, -69.9406),
    ("mitu", "Mitú", 1.1983, -70.1733),
    ("inirida", "Inírida", 3.8653, -67.9239),
    ("puerto-carreno", "Puerto Carreño", 6.1870, -67.4859),
    ("san-andres", "San Andrés", 12.5847, -81.7006),
]

LUGARES = {
    cid: {
        "nombre": f"{nombre}, Colombia",
        "lat": lat,
        "lon": lon,
        "bbox": _bbox(lat, lon),
        "zona_electricidad": "CO",
    }
    for cid, nombre, lat, lon in _CIUDADES
}

DEFAULT_LUGAR = "santa-marta"

# Regiones para el teclado del bot (callback `region:<id>`).
REGIONES: dict[str, dict[str, object]] = {
    "caribe": {
        "etiqueta": "Caribe",
        "ciudades": (
            "santa-marta", "barranquilla", "cartagena", "monteria",
            "valledupar", "sincelejo", "riohacha", "san-andres",
        ),
    },
    "andina": {
        "etiqueta": "Andina",
        "ciudades": (
            "bogota", "medellin", "cali", "cucuta", "bucaramanga",
            "pereira", "ibague", "manizales", "pasto", "armenia",
            "neiva", "popayan", "tunja",
        ),
    },
    "orinoquia": {
        "etiqueta": "Orinoquia",
        "ciudades": ("villavicencio", "yopal", "arauca", "puerto-carreno"),
    },
    "pacifico": {
        "etiqueta": "Pacífico",
        "ciudades": ("quibdo",),
    },
    "amazonia": {
        "etiqueta": "Amazonía",
        "ciudades": (
            "florencia", "mocoa", "san-jose-del-guaviare",
            "leticia", "mitu", "inirida",
        ),
    },
}


def ciudades_de_region(region_id: str) -> list[str]:
    datos = REGIONES.get(region_id)
    if not datos:
        return []
    return [cid for cid in datos["ciudades"] if cid in LUGARES]  # type: ignore[index]


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distancia en km entre dos puntos WGS84."""
    from math import asin, cos, radians, sin, sqrt

    r = 6371.0
    dlat = radians(lat2 - lat1)
    dlon = radians(lon2 - lon1)
    a = (
        sin(dlat / 2) ** 2
        + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon / 2) ** 2
    )
    return 2 * r * asin(sqrt(a))


def lugar_mas_cercano(lat: float, lon: float) -> tuple[str, float]:
    """
    Id de la capital monitoreada más cercana y distancia en km.
    Útil para GPS del navegador → ciudad del bot/dashboard.
    """
    mejor_id = DEFAULT_LUGAR
    mejor_km = float("inf")
    for cid, datos in LUGARES.items():
        km = _haversine_km(lat, lon, float(datos["lat"]), float(datos["lon"]))
        if km < mejor_km:
            mejor_km = km
            mejor_id = cid
    return mejor_id, round(mejor_km, 1)

# Vista nacional del mapa de incendios (FIRMS): recuadro que cubre todo el país.
# El centro es el centroide aproximado del bbox, para encuadrar el mapa.
COLOMBIA = {
    "nombre": "Colombia",
    "lat": 4.35,
    "lon": -72.9,
    "bbox": (-79.0, -4.3, -66.8, 13.0),
    "pais": "COL",  # activa el filtro por contorno (excluye países vecinos del bbox)
}

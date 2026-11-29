"""
ica.py — Cálculo normativo del Índice de Calidad del Aire (ICA) oficial de Colombia.

Basado en la Resolución 2254 de 2017 del Ministerio de Ambiente y Desarrollo Sostenible
y el Subsistema de Información sobre Calidad del Aire (SISAIRE).

Fórmula de interpolación lineal por tramos:
    I = ((I_hi - I_lo) / (BP_hi - BP_lo)) * (C - BP_lo) + I_lo
"""
from __future__ import annotations

from dataclasses import asdict, dataclass


# Puntos de corte oficiales Resolución 2254 de 2017 para PM2.5 (24h promedio, µg/m³)
# Formato: (C_low, C_high, I_low, I_high, clave, nombre, color_hex, semaforo)
_TRAMOS_PM25 = [
    (0.0, 12.0, 0, 50, "buena", "Buena", "#10b981", "verde"),
    (12.1, 37.4, 51, 100, "aceptable", "Aceptable", "#f59e0b", "amarillo"),
    (37.5, 55.4, 101, 150, "grupos_sensibles", "Dañina a grupos sensibles", "#f97316", "naranja"),
    (55.5, 150.4, 151, 200, "danina", "Dañina a la salud", "#ef4444", "rojo"),
    (150.5, 250.4, 201, 300, "muy_danina", "Muy dañina a la salud", "#8b5cf6", "morado"),
    (250.5, 500.4, 301, 500, "peligrosa", "Peligrosa", "#78350f", "marron"),
]

_RECOMENDACIONES = {
    "buena": {
        "poblacion_general": "La calidad del aire es satisfactoria y el riesgo es nulo o casi nulo. Disfruta de actividades al aire libre.",
        "grupos_sensibles": "Sin restricciones. Condiciones óptimas para cualquier actividad física en exteriores.",
        "tips": [
            "Excelente momento para ventilar tu hogar y practicar deporte al aire libre.",
            "Condiciones ideales para niños, adultos mayores y personas con asma.",
        ],
    },
    "aceptable": {
        "poblacion_general": "Calidad del aire aceptable. La mayoría de las personas pueden realizar actividades cotidianas al aire libre.",
        "grupos_sensibles": "Personas extraordinariamente sensibles o con afecciones respiratorias severas deben considerar reducir esfuerzos prolongados al aire libre.",
        "tips": [
            "Si sufres de rinitis o asma, mantén a la mano tus medicamentos de rescate.",
            "Mantén ventilados los espacios interiores temprano en la mañana.",
        ],
    },
    "grupos_sensibles": {
        "poblacion_general": "El público general no suele verse afectado de inmediato, pero se recomienda evitar esfuerzos intensos prolongados.",
        "grupos_sensibles": "Niños, mujeres embarazadas, adultos mayores y personas con enfermedades respiratorias (asma, EPOC) o cardíacas deben reducir actividades físicas al aire libre.",
        "tips": [
            "Grupos de riesgo: traslada ejercicios intensos a espacios cerrados bien ventilados.",
            "Cierra ventanas si vives cerca de avenidas de alto tráfico o fuentes de humo.",
            "Considera usar tapabocas convencional o N95 si debes caminar por corredores con alto flujo vehicular.",
        ],
    },
    "danina": {
        "poblacion_general": "Todos los habitantes pueden comenzar a experimentar efectos sobre la salud (irritación ocular, tos, fatiga). Limitar actividades deportivas intensas en exteriores.",
        "grupos_sensibles": "Evitar por completo cualquier esfuerzo físico al aire libre. Permanecer en interiores tanto como sea posible.",
        "tips": [
            "Se recomienda a toda la población reducir el tiempo en exteriores.",
            "Uso sugerido de mascarilla N95 en exteriores para personas vulnerables y trabajadores expuestos.",
            "Mantén puertas y ventanas cerradas para evitar la intrusión de material particulado.",
        ],
    },
    "muy_danina": {
        "poblacion_general": "Advertencia sanitaria activa. Afectación generalizada. Evitar cualquier esfuerzo al aire libre; mantenerse en interiores.",
        "grupos_sensibles": "Riesgo alto de descompensación respiratoria y cardiovascular. Confinamiento preventivo en interiores.",
        "tips": [
            "Evita totalmente la práctica deportiva al aire libre.",
            "Uso mandatorio de mascarilla N95/KN95 si es indispensable salir.",
            "Utiliza purificadores de aire o mantén habitaciones selladas con ventilación indirecta.",
        ],
    },
    "peligrosa": {
        "poblacion_general": "Alerta sanitaria de emergencia. Toda la población corre riesgo de sufrir efectos adversos graves de salud.",
        "grupos_sensibles": "Alerta crítica. Atención médica inmediata ante signos de dificultad respiratoria, dolor en el pecho o mareo.",
        "tips": [
            "Confinamiento en interiores para toda la comunidad.",
            "Suspender actividades presenciales al aire libre (colegios, eventos públicos, deportes).",
            "Sigue los canales oficiales de la Secretaría de Salud y Gestión del Riesgo.",
        ],
    },
}


@dataclass(frozen=True)
class InfoICA:
    valor: int
    categoria: str
    clave: str
    color: str
    semaforo: str
    concentracion_pm25: float
    poblacion_general: str
    grupos_sensibles: str
    tips: list[str]

    def a_diccionario(self) -> dict:
        return asdict(self)


def resumen_pm25(concentraciones: list[float]) -> dict:
    """
    ICA para el dashboard a partir de lecturas horarias guardadas.

    La Resolución 2254 usa el promedio de 24 h. Con 18 o más lecturas se
    presenta como ese promedio; con menos, se calcula igual pero se marca
    como muestra parcial para no fingir el índice oficial.
    """
    if not concentraciones:
        raise ValueError("sin concentraciones de PM2.5")

    media = sum(concentraciones) / len(concentraciones)
    n = len(concentraciones)
    oficial = n >= 18
    datos = calcular_ica_pm25(media).a_diccionario()
    datos["n_lecturas"] = n
    datos["base"] = "promedio_24h" if oficial else "muestra_parcial"
    if oficial:
        datos["nota"] = (
            "ICA sobre el promedio de las últimas 24 lecturas horarias "
            "(Resolución 2254 de 2017)."
        )
    else:
        plural = "s" if n != 1 else ""
        datos["nota"] = (
            f"ICA estimado con {n} lectura{plural} horaria{plural}. "
            "La norma usa el promedio de 24 h; con menos datos no es el índice oficial."
        )
    return datos


def calcular_ica_pm25(concentracion: float) -> InfoICA:
    """
    Calcula el valor del Índice de Calidad del Aire (ICA) para una concentración de PM2.5
    según la norma colombiana Resolución 2254 de 2017.
    """
    c = round(max(0.0, float(concentracion)), 1)

    # Si supera el tope superior de la tabla
    if c >= 500.4:
        c_low, c_high, i_low, i_high, clave, nombre, color, semaforo = _TRAMOS_PM25[-1]
        rec = _RECOMENDACIONES[clave]
        return InfoICA(
            valor=500,
            categoria=nombre,
            clave=clave,
            color=color,
            semaforo=semaforo,
            concentracion_pm25=c,
            poblacion_general=rec["poblacion_general"],
            grupos_sensibles=rec["grupos_sensibles"],
            tips=rec["tips"],
        )

    for c_low, c_high, i_low, i_high, clave, nombre, color, semaforo in _TRAMOS_PM25:
        if c_low <= c <= c_high:
            # Interpolación lineal exacta
            ica_valor = round(((i_high - i_low) / (c_high - c_low)) * (c - c_low) + i_low)
            ica_valor = max(0, min(500, ica_valor))
            rec = _RECOMENDACIONES[clave]
            return InfoICA(
                valor=ica_valor,
                categoria=nombre,
                clave=clave,
                color=color,
                semaforo=semaforo,
                concentracion_pm25=c,
                poblacion_general=rec["poblacion_general"],
                grupos_sensibles=rec["grupos_sensibles"],
                tips=rec["tips"],
            )

    # Fallback de seguridad al último tramo
    c_low, c_high, i_low, i_high, clave, nombre, color, semaforo = _TRAMOS_PM25[-1]
    rec = _RECOMENDACIONES[clave]
    return InfoICA(
        valor=500,
        categoria=nombre,
        clave=clave,
        color=color,
        semaforo=semaforo,
        concentracion_pm25=c,
        poblacion_general=rec["poblacion_general"],
        grupos_sensibles=rec["grupos_sensibles"],
        tips=rec["tips"],
    )

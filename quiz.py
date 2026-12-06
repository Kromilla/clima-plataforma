"""
quiz.py - Quiz educativo sobre clima, aire y sostenibilidad.

10 preguntas con 4 opciones cada una, respuesta correcta, explicación
y dato curioso. No requiere BD: el estado del quiz es stateless en el frontend.
"""
from __future__ import annotations

from dataclasses import dataclass

# ---------------------------------------------------------------------------
# Modelo de datos
# ---------------------------------------------------------------------------

@dataclass
class Opcion:
    id: str        # "a", "b", "c", "d"
    texto: str


@dataclass
class Pregunta:
    id: int
    texto: str
    opciones: list[Opcion]
    respuesta_correcta: str   # id de la opción correcta
    explicacion: str          # Por qué esa respuesta es correcta
    dato_curioso: str         # Hecho extra relacionado


# ---------------------------------------------------------------------------
# Banco de preguntas
# ---------------------------------------------------------------------------

PREGUNTAS: list[Pregunta] = [
    Pregunta(
        id=1,
        texto="¿Cuál es la unidad principal para medir la calidad del aire interior y exterior?",
        opciones=[
            Opcion("a", "ppm (partes por millón)"),
            Opcion("b", "µg/m³ (microgramos por metro cúbico)"),
            Opcion("c", "dB (decibeles)"),
            Opcion("d", "lux"),
        ],
        respuesta_correcta="b",
        explicacion=(
            "Las partículas finas PM2.5 se miden en µg/m³. La OMS recomienda "
            "no superar 15 µg/m³ como promedio diario. Las ppm se usan para gases "
            "como CO₂ o CO, no para partículas."
        ),
        dato_curioso=(
            "Una partícula PM2.5 mide menos de 1/30 del diámetro de un cabello humano "
            "y puede llegar directamente al torrente sanguíneo."
        ),
    ),
    Pregunta(
        id=2,
        texto="¿Qué porcentaje de la electricidad de Colombia proviene de fuentes hidráulicas, aproximadamente?",
        opciones=[
            Opcion("a", "20%"),
            Opcion("b", "45%"),
            Opcion("c", "70%"),
            Opcion("d", "95%"),
        ],
        respuesta_correcta="c",
        explicacion=(
            "Colombia genera alrededor del 70% de su electricidad con hidroeléctricas, "
            "lo que le da una intensidad de carbono baja (~100–200 gCO₂eq/kWh) comparada "
            "con países que dependen del carbón (~900 gCO₂eq/kWh)."
        ),
        dato_curioso=(
            "En años de El Niño fuerte, los embalses bajan tanto que Colombia tiene que "
            "encender plantas a gas y carbón, lo que puede triplicar temporalmente "
            "la intensidad de carbono de la red."
        ),
    ),
    Pregunta(
        id=3,
        texto="¿Cuál de estos factores convierte el calor en 'peligroso' en ciudades costeras como Santa Marta?",
        opciones=[
            Opcion("a", "La radiación UV"),
            Opcion("b", "La humedad relativa alta"),
            Opcion("c", "La contaminación del aire"),
            Opcion("d", "La velocidad del viento"),
        ],
        respuesta_correcta="b",
        explicacion=(
            "La humedad alta impide que el sudor se evapore, que es el mecanismo "
            "principal del cuerpo para enfriarse. Con 80% de humedad y 32°C, el índice "
            "de calor (sensación térmica) puede ser de 44°C o más."
        ),
        dato_curioso=(
            "La fórmula del índice de calor fue desarrollada por la NOAA en 1979 "
            "y combina temperatura y humedad en una sola cifra que representa "
            "cómo lo siente el cuerpo humano."
        ),
    ),
    Pregunta(
        id=4,
        texto="¿Qué satélite NASA usa el sistema FIRMS para detectar focos de calor en tiempo real?",
        opciones=[
            Opcion("a", "Hubble"),
            Opcion("b", "GOES-16"),
            Opcion("c", "VIIRS (Suomi NPP / NOAA-20)"),
            Opcion("d", "Landsat 9"),
        ],
        respuesta_correcta="c",
        explicacion=(
            "FIRMS (Fire Information for Resource Management System) usa principalmente "
            "el sensor VIIRS de los satélites Suomi NPP y NOAA-20, que tienen una "
            "resolución de 375 m y pasan por Colombia ~2 veces al día."
        ),
        dato_curioso=(
            "VIIRS puede detectar fuegos de apenas 0.1 hectárea si tienen suficiente "
            "intensidad radiativa. NASA pone estos datos disponibles gratuitamente "
            "con solo ~3 horas de retraso."
        ),
    ),
    Pregunta(
        id=5,
        texto="¿Cuál es la principal fuente de PM2.5 en una ciudad costera sin industria pesada?",
        opciones=[
            Opcion("a", "Sal marina y aerosoles del océano"),
            Opcion("b", "Tráfico vehicular y quema de residuos"),
            Opcion("c", "Pólenes y esporas"),
            Opcion("d", "Erupciones volcánicas lejanas"),
        ],
        respuesta_correcta="b",
        explicacion=(
            "En ciudades costeras latinoamericanas sin industria pesada, los vehículos "
            "diésel y la quema informal de residuos son las fuentes dominantes de PM2.5. "
            "La sal marina produce partículas más grandes (PM10), que no penetran tan "
            "profundo en los pulmones."
        ),
        dato_curioso=(
            "Un solo camión diésel viejo sin filtro puede producir tanta PM2.5 "
            "como 100 autos modernos con catalizador."
        ),
    ),
    Pregunta(
        id=6,
        texto="¿Qué significa una intensidad de carbono de 200 gCO₂eq/kWh en la red eléctrica?",
        opciones=[
            Opcion("a", "Cada kWh consumido genera 200 gramos de CO₂ equivalente"),
            Opcion("b", "La red tiene un 20% de energías renovables"),
            Opcion("c", "El precio de la electricidad es 200 gramos de carbono"),
            Opcion("d", "Se emiten 200 kg de CO₂ por hora en total"),
        ],
        respuesta_correcta="a",
        explicacion=(
            "La intensidad de carbono es el CO₂ emitido por unidad de energía producida. "
            "200 gCO₂eq/kWh es relativamente baja: Alemania ronda 350, Polonia más de 700, "
            "y Francia ~60 (gracias a la nuclear). Colombia está bien gracias a sus hidros."
        ),
        dato_curioso=(
            "Cargar un smartphone consume ~5-8 Wh. Con la red colombiana a 200 gCO₂eq/kWh, "
            "cargar tu teléfono emite menos de 2 gramos de CO₂ — como manejar 10 cm en un auto."
        ),
    ),
    Pregunta(
        id=7,
        texto="¿Con cuánto historial de datos climáticos puede entrenarse un modelo básico de predicción de riesgo de calor?",
        opciones=[
            Opcion("a", "1 semana"),
            Opcion("b", "1 mes"),
            Opcion("c", "Al menos 2-4 semanas de datos continuos"),
            Opcion("d", "10 años"),
        ],
        respuesta_correcta="c",
        explicacion=(
            "Para un modelo educativo (no operacional) se necesita suficiente variedad "
            "de condiciones: días calurosos, frescos, húmedos, secos. Con 2-4 semanas "
            "bien distribuidas ya hay material para entrenar un clasificador básico, "
            "aunque más historial siempre mejora la robustez."
        ),
        dato_curioso=(
            "Los modelos climáticos operacionales del IDEAM se entrenan con décadas de "
            "datos de estaciones físicas. Un modelo de ML educativo no compite con eso, "
            "pero puede mostrar los principios de cómo funciona."
        ),
    ),
    Pregunta(
        id=8,
        texto="¿Qué es Open-Meteo y por qué lo usa esta plataforma?",
        opciones=[
            Opcion("a", "Una app de clima para móviles"),
            Opcion("b", "Una API meteorológica abierta y gratuita basada en modelos de Copernicus"),
            Opcion("c", "El sistema de alerta temprana del IDEAM"),
            Opcion("d", "Una red de estaciones físicas en Colombia"),
        ],
        respuesta_correcta="b",
        explicacion=(
            "Open-Meteo es una API sin clave, gratuita para uso no comercial, que expone "
            "datos del modelo CAMS (Copernicus Atmosphere Monitoring Service) para aire "
            "y del modelo GFS/IFS para clima. Tiene cobertura global y se actualiza cada hora."
        ),
        dato_curioso=(
            "CAMS es el servicio de monitoreo atmosférico de la Unión Europea. Sus datos "
            "son producidos por el Centro Europeo de Previsiones Meteorológicas a Plazo Medio "
            "(ECMWF), considerado el mejor centro de pronóstico del mundo."
        ),
    ),
    Pregunta(
        id=9,
        texto="¿Qué es la huella de carbono de una persona?",
        opciones=[
            Opcion("a", "El peso de CO₂ que respira al año"),
            Opcion("b", "La cantidad total de gases de efecto invernadero que genera directa o indirectamente"),
            Opcion("c", "Solo las emisiones de su automóvil"),
            Opcion("d", "La energía que consume su hogar"),
        ],
        respuesta_correcta="b",
        explicacion=(
            "La huella de carbono incluye emisiones directas (conducir, calefacción) e "
            "indirectas (fabricar los alimentos que comes, la ropa que vistes, los vuelos). "
            "Se expresa en toneladas de CO₂ equivalente (tCO₂e) al año."
        ),
        dato_curioso=(
            "La huella promedio mundial es ~4 tCO₂e/persona/año. Para limitar el calentamiento "
            "a 1.5°C, necesitaría bajar a ~2 tCO₂e para 2050. La de un colombiano promedio "
            "es ~2-3 tCO₂e, una de las más bajas de América Latina."
        ),
    ),
    Pregunta(
        id=10,
        texto="¿Cuál de estas acciones reduce MÁS la huella de carbono individual?",
        opciones=[
            Opcion("a", "Cambiar a bombillas LED"),
            Opcion("b", "Reciclar el plástico"),
            Opcion("c", "Reducir el consumo de carne de res"),
            Opcion("d", "Usar bolsas reutilizables"),
        ],
        respuesta_correcta="c",
        explicacion=(
            "La producción de 1 kg de carne de res emite ~27 kg de CO₂eq (metano del ganado + "
            "deforestación). Reducir el consumo de carne puede ahorrar 0.5-1.5 tCO₂e/año, "
            "mucho más que el LED (~0.01 tCO₂e/año) o las bolsas (~0.003 tCO₂e/año)."
        ),
        dato_curioso=(
            "No se trata de ser vegetariano o vegano: reemplazar una comida de carne roja "
            "por pollo o legumbres 3 veces por semana puede reducir la huella alimentaria "
            "a la mitad."
        ),
    ),
]


# ---------------------------------------------------------------------------
# API de acceso
# ---------------------------------------------------------------------------

def obtener_preguntas() -> list[dict]:
    """Devuelve las preguntas sin la respuesta correcta (para el frontend)."""
    resultado = []
    for p in PREGUNTAS:
        resultado.append({
            "id": p.id,
            "texto": p.texto,
            "opciones": [{"id": o.id, "texto": o.texto} for o in p.opciones],
        })
    return resultado


def evaluar_respuestas(respuestas: dict[int, str]) -> dict:
    """
    Evalúa las respuestas del usuario.

    Args:
        respuestas: {pregunta_id: opcion_id}, ej. {1: "b", 2: "a", ...}

    Returns:
        {
            "puntaje": int,           # sobre 10
            "porcentaje": float,
            "nivel": str,             # "Experto", "Avanzado", etc.
            "insignia": str,          # emoji
            "resultados": [...]       # detalle por pregunta
        }
    """
    detalle = []
    correctas = 0

    for p in PREGUNTAS:
        elegida = respuestas.get(p.id)
        es_correcta = elegida == p.respuesta_correcta
        if es_correcta:
            correctas += 1

        opcion_elegida = next((o for o in p.opciones if o.id == elegida), None)
        opcion_correcta = next((o for o in p.opciones if o.id == p.respuesta_correcta), None)

        detalle.append({
            "pregunta_id": p.id,
            "texto": p.texto,
            "es_correcta": es_correcta,
            "opcion_elegida_id": elegida,
            "opcion_elegida_texto": opcion_elegida.texto if opcion_elegida else None,
            "opcion_correcta_id": p.respuesta_correcta,
            "opcion_correcta_texto": opcion_correcta.texto if opcion_correcta else None,
            "explicacion": p.explicacion,
            "dato_curioso": p.dato_curioso,
        })

    porcentaje = correctas / len(PREGUNTAS) * 100
    nivel, insignia = _nivel(correctas)

    return {
        "puntaje": correctas,
        "total": len(PREGUNTAS),
        "porcentaje": round(porcentaje, 1),
        "nivel": nivel,
        "insignia": insignia,
        "resultados": detalle,
    }


def _nivel(correctas: int) -> tuple[str, str]:
    if correctas == 10:
        return "Experto climático", "🏆"
    if correctas >= 8:
        return "Avanzado", "🌟"
    if correctas >= 6:
        return "Intermedio", "🌿"
    if correctas >= 4:
        return "Aprendiz", "🌱"
    return "Novato", "🌧️"

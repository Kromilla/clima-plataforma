"""
tests/test_quiz.py - Tests del módulo quiz.py.
Sin red, sin BD: todo es lógica pura.
"""
from quiz import PREGUNTAS, evaluar_respuestas, obtener_preguntas


# ---------------------------------------------------------------------------
# obtener_preguntas
# ---------------------------------------------------------------------------

def test_obtener_preguntas_cantidad():
    preguntas = obtener_preguntas()
    assert len(preguntas) == 10


def test_obtener_preguntas_sin_respuesta_correcta():
    """El frontend no debe recibir la respuesta correcta."""
    preguntas = obtener_preguntas()
    for p in preguntas:
        assert "respuesta_correcta" not in p
        assert "explicacion" not in p


def test_obtener_preguntas_estructura():
    preguntas = obtener_preguntas()
    for p in preguntas:
        assert "id" in p
        assert "texto" in p
        assert "opciones" in p
        assert len(p["opciones"]) == 4
        for o in p["opciones"]:
            assert "id" in o
            assert "texto" in o


# ---------------------------------------------------------------------------
# evaluar_respuestas — casos correctos
# ---------------------------------------------------------------------------

def _respuestas_perfectas() -> dict[int, str]:
    """Todas las respuestas correctas."""
    return {p.id: p.respuesta_correcta for p in PREGUNTAS}


def _respuestas_todas_mal() -> dict[int, str]:
    """Siempre elige la opción 'a', que puede o no ser correcta."""
    incorrectas = {}
    for p in PREGUNTAS:
        opciones_incorrectas = [o.id for o in p.opciones if o.id != p.respuesta_correcta]
        incorrectas[p.id] = opciones_incorrectas[0]
    return incorrectas


def test_puntaje_perfecto():
    resultado = evaluar_respuestas(_respuestas_perfectas())
    assert resultado["puntaje"] == 10
    assert resultado["porcentaje"] == 100.0
    assert resultado["nivel"] == "Experto climático"
    assert resultado["insignia"] == "🏆"


def test_puntaje_cero():
    resultado = evaluar_respuestas(_respuestas_todas_mal())
    assert resultado["puntaje"] == 0
    assert resultado["porcentaje"] == 0.0
    assert resultado["nivel"] == "Novato"


def test_resultado_contiene_detalle_completo():
    resultado = evaluar_respuestas(_respuestas_perfectas())
    assert len(resultado["resultados"]) == 10
    for r in resultado["resultados"]:
        assert "es_correcta" in r
        assert "explicacion" in r
        assert "dato_curioso" in r
        assert "opcion_correcta_texto" in r


def test_nivel_avanzado():
    resp = _respuestas_perfectas()
    # Poner 2 incorrectas → 8 correctas → Avanzado
    preguntas_a_fallar = list(resp.keys())[:2]
    for pid in preguntas_a_fallar:
        p = next(p for p in PREGUNTAS if p.id == pid)
        resp[pid] = next(o.id for o in p.opciones if o.id != p.respuesta_correcta)
    resultado = evaluar_respuestas(resp)
    assert resultado["puntaje"] == 8
    assert resultado["nivel"] == "Avanzado"


def test_nivel_intermedio():
    resp = _respuestas_perfectas()
    preguntas_a_fallar = list(resp.keys())[:3]
    for pid in preguntas_a_fallar:
        p = next(p for p in PREGUNTAS if p.id == pid)
        resp[pid] = next(o.id for o in p.opciones if o.id != p.respuesta_correcta)
    resultado = evaluar_respuestas(resp)
    assert resultado["puntaje"] == 7
    assert resultado["nivel"] == "Intermedio"


def test_respuesta_parcial_pregunta_sin_responder():
    """Una pregunta sin responder se trata como incorrecta."""
    resp = _respuestas_perfectas()
    del resp[1]  # borra la pregunta 1
    resultado = evaluar_respuestas(resp)
    assert resultado["puntaje"] == 9


def test_total_correcto_en_resultado():
    resultado = evaluar_respuestas(_respuestas_perfectas())
    assert resultado["total"] == 10

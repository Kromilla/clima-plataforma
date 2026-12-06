"""
tests/test_nuevos_endpoints.py — Pruebas para los nuevos endpoints de api.py:
- GET /api/quiz
- POST /api/quiz/resultado
- POST /api/huella
- GET /api/clima/historial/csv
- telegram_handlers.cmd_historial
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

from api import app
from sources.base import Lectura


@pytest.fixture
def client():
    return TestClient(app)


# ── Bot público (CTA) ─────────────────────────────────────────────────────────

def test_api_bot_con_username_explicito(monkeypatch, client):
    import api

    monkeypatch.setenv("TELEGRAM_BOT_USERNAME", "ClimaBotDemo")
    api._resolver_bot_publico()
    res = client.get("/api/bot")
    assert res.status_code == 200
    data = res.json()
    assert data["disponible"] is True
    assert data["username"] == "ClimaBotDemo"
    assert data["url"] == "https://t.me/ClimaBotDemo"


def test_api_bot_sin_username_queda_indisponible(monkeypatch, client):
    import api

    monkeypatch.delenv("TELEGRAM_BOT_USERNAME", raising=False)
    # Token de test: _resolver_bot_publico no llama a la red.
    api._BOT_PUBLICO = {"disponible": False, "username": None, "url": None}
    api._resolver_bot_publico()
    res = client.get("/api/bot")
    assert res.status_code == 200
    assert res.json()["disponible"] is False


# ── Tests Quiz Endpoints ──────────────────────────────────────────────────────

def test_api_quiz_preguntas(client):
    res = client.get("/api/quiz")
    assert res.status_code == 200
    data = res.json()
    assert "preguntas" in data
    assert len(data["preguntas"]) == 10
    # Comprobar que no revela la respuesta correcta
    for p in data["preguntas"]:
        assert "correcta" not in p
        assert len(p["opciones"]) == 4


def test_api_quiz_resultado(client):
    res = client.post(
        "/api/quiz/resultado",
        json={"respuestas": {"1": "b", "2": "b"}}
    )
    assert res.status_code == 200
    data = res.json()
    assert "puntaje" in data
    assert "total" in data
    assert "porcentaje" in data
    assert "nivel" in data
    assert "insignia" in data
    assert "resultados" in data


# ── Tests Huella Endpoints ────────────────────────────────────────────────────

def test_actual_incluye_ica_de_las_lecturas_guardadas(client, monkeypatch):
    ahora = datetime.now(timezone.utc)
    lectura = Lectura(
        valor=12.0,
        unidad="µg/m³",
        metrica="pm25",
        fuente="openmeteo-aire",
        procedencia="CAMS",
        lugar_id="santa-marta",
        estacion_nombre="Santa Marta",
        ts=ahora,
    )

    def ultimo(fuente, lugar_id, metrica, db_path=None):
        if fuente == "openmeteo-aire":
            return lectura
        return None

    monkeypatch.setattr("api.storage.ultimo_valor", ultimo)
    monkeypatch.setattr("api.storage.historial", lambda *args, **kwargs: [lectura])

    res = client.get("/api/clima/actual?lugar_id=santa-marta")
    assert res.status_code == 200
    ica = res.json()["openmeteo-aire"]["ica"]
    assert ica["base"] == "muestra_parcial"
    assert ica["n_lecturas"] == 1
    assert ica["categoria"] == "Buena"


def test_api_huella_calculo(client):
    payload = {
        "km_auto_gasolina": 100,
        "personas_hogar": 2,
        "kwh_electricidad_mes": 150,
        "tipo_dieta": "vegetariano",
        "nivel_consumo": "bajo",
    }
    res = client.post("/api/huella", json=payload)
    assert res.status_code == 200
    data = res.json()
    assert "total_tco2" in data
    assert data["total_tco2"] > 0
    assert "desglose" in data
    assert "tips" in data
    assert isinstance(data["tips"], list)


@pytest.mark.parametrize(
    "payload",
    [
        {"km_auto_gasolina": -10},
        {"personas_hogar": 0},
        {"tipo_dieta": "vegetariana"},
        {"nivel_consumo": "extremo"},
    ],
)
def test_api_huella_rechaza_entrada_invalida(client, payload):
    assert client.post("/api/huella", json=payload).status_code == 422


# ── Tests CSV Export Endpoint ─────────────────────────────────────────────────

def test_api_csv_export_lugar_invalido(client):
    res = client.get("/api/clima/historial/csv?fuente=openmeteo-aire&lugar_id=atlantida")
    assert res.status_code == 404


def test_api_csv_export_fuente_invalida(client):
    res = client.get("/api/clima/historial/csv?fuente=no-existe&lugar_id=santa-marta")
    assert res.status_code == 404


def test_api_csv_export_exitoso(client, monkeypatch):
    ahora = datetime.now(timezone.utc)
    mock_lecturas = [
        Lectura(
            valor=18.5,
            unidad="µg/m³",
            metrica="pm25",
            fuente="openmeteo-aire",
            procedencia="CAMS",
            lugar_id="santa-marta",
            estacion_nombre="Santa Marta",
            ts=ahora,
        )
    ]
    import api

    def fake_historial(fuente, lugar_id, metrica, limite=20):
        assert metrica == "pm25"
        return mock_lecturas

    monkeypatch.setattr(api.storage, "historial", fake_historial)

    res = client.get("/api/clima/historial/csv?fuente=openmeteo-aire&lugar_id=santa-marta")
    assert res.status_code == 200
    assert "text/csv" in res.headers["content-type"]
    assert "attachment; filename=clima_openmeteo-aire_santa-marta_" in res.headers["content-disposition"]
    csv_text = res.text
    assert csv_text.startswith("\ufeff")
    assert "timestamp,valor,unidad,metrica,fuente,lugar_id,procedencia" in csv_text
    assert "18.5,µg/m³,pm25,openmeteo-aire,santa-marta,CAMS" in csv_text


def test_api_csv_export_xm_sin_mock_storage(client, monkeypatch, tmp_path):
    """Valida end-to-end contra SQLite real que CSV pasa `metrica` y lugar nacional."""
    import storage as st
    from sources.base import LUGAR_NACIONAL

    db = str(tmp_path / "csv.db")
    st.inicializar_bd(db)
    monkeypatch.setattr(st, "_db_path", lambda: db)
    st.guardar(
        Lectura(
            valor=142.3,
            unidad="gCO₂eq/kWh",
            metrica="intensidad_co2",
            fuente="xm",
            procedencia="nacional",
            lugar_id=LUGAR_NACIONAL,
            estacion_nombre="SIN",
            ts=datetime(2026, 8, 1, 12, 0, tzinfo=timezone.utc),
        ),
        db,
    )

    res = client.get("/api/clima/historial/csv?fuente=xm&lugar_id=santa-marta")
    assert res.status_code == 200
    assert "clima_xm_colombia_" in res.headers["content-disposition"]
    assert "142.3,gCO₂eq/kWh,intensidad_co2,xm,colombia,nacional" in res.text


# ── Tests Telegram cmd_historial y /ciudad ───────────────────────────────────

def test_telegram_cmd_historial_sin_registros(monkeypatch):
    from telegram_handlers import cmd_historial
    import telegram_handlers

    def fake_historial(fuente, lugar_id, metrica, limite=20):
        assert metrica == "pm25"
        return []

    monkeypatch.setattr(telegram_handlers.storage, "historial", fake_historial)

    update = MagicMock()
    update.effective_chat.id = 12345
    update.message.reply_text = AsyncMock()
    update.message.reply_chat_action = AsyncMock()
    context = MagicMock()
    context.args = []

    asyncio.run(cmd_historial(update, context))
    update.message.reply_text.assert_awaited_once()
    assert "Todavía no hay historial" in update.message.reply_text.await_args[0][0]


def test_telegram_cmd_historial_con_alertas(monkeypatch):
    from telegram_handlers import cmd_historial
    import telegram_handlers

    ahora = datetime.now(timezone.utc)
    mock_lecturas = [
        Lectura(
            valor=45.0,
            unidad="µg/m³",
            metrica="pm25",
            fuente="openmeteo-aire",
            procedencia="CAMS",
            lugar_id="santa-marta",
            estacion_nombre="Santa Marta",
            ts=ahora,
        ),
        Lectura(
            valor=10.0,
            unidad="µg/m³",
            metrica="pm25",
            fuente="openmeteo-aire",
            procedencia="CAMS",
            lugar_id="santa-marta",
            estacion_nombre="Santa Marta",
            ts=ahora,
        )
    ]

    def fake_historial(fuente, lugar_id, metrica, limite=20):
        assert metrica == "pm25"
        return mock_lecturas

    monkeypatch.setattr(telegram_handlers.storage, "historial", fake_historial)
    monkeypatch.setattr(telegram_handlers, "umbral_para_chat", lambda chat_id: 35.0)

    update = MagicMock()
    update.effective_chat.id = 12345
    update.message.reply_text = AsyncMock()
    update.message.reply_chat_action = AsyncMock()
    context = MagicMock()
    context.args = ["5"]

    asyncio.run(cmd_historial(update, context))
    update.message.reply_text.assert_awaited_once()
    msg = update.message.reply_text.await_args[0][0]
    assert "alertas de PM2.5" in msg
    assert "45.0 µg/m³" in msg


def test_telegram_cmd_ciudad_cambia_lugar_y_cmd_historial_lee_alertas(monkeypatch, tmp_path):
    import notificador
    import storage as st
    from telegram_handlers import cmd_ciudad, cmd_historial, lugar_para_chat

    db = str(tmp_path / "tg.db")
    st.inicializar_bd(db)
    monkeypatch.setattr(st, "_db_path", lambda: db)

    update = MagicMock()
    update.effective_chat.id = 999
    update.message.reply_text = AsyncMock()
    update.message.reply_chat_action = AsyncMock()
    context = MagicMock()
    context.args = ["Medellín"]

    asyncio.run(cmd_ciudad(update, context))
    assert lugar_para_chat("999") == "medellin"
    assert "Medellín" in update.message.reply_text.await_args[0][0]

    # Simula alerta real enviada para Medellín y verifica que /historial la muestre.
    st.guardar(
        Lectura(
            valor=62.0, unidad="µg/m³", metrica="pm25", fuente="openmeteo-aire",
            procedencia="modelo", lugar_id="medellin", estacion_nombre="CAMS",
            ts=datetime.now(timezone.utc),
        ),
        db,
    )
    notificador.revisar_y_notificar(chat_id="999", enviar=lambda _t, _c: True)

    update.message.reply_text.reset_mock()
    context.args = []
    asyncio.run(cmd_historial(update, context))
    msg = update.message.reply_text.await_args[0][0]
    assert "Últimas 1 alertas enviadas" in msg
    assert "Medellín" in msg
    assert "62.0 µg/m³" in msg


def test_telegram_cmd_ciudad_escapa_markdown_en_consulta_invalida(monkeypatch, tmp_path):
    import storage as st
    from telegram_handlers import cmd_ciudad

    db = str(tmp_path / "tg_md.db")
    st.inicializar_bd(db)
    monkeypatch.setattr(st, "_db_path", lambda: db)

    update = MagicMock()
    update.effective_chat.id = 42
    update.message.reply_text = AsyncMock()
    context = MagicMock()
    context.args = ["foo_bar*baz"]

    asyncio.run(cmd_ciudad(update, context))
    msg = update.message.reply_text.await_args[0][0]
    assert "foo\\_bar\\*baz" in msg
    assert update.message.reply_text.await_args.kwargs.get("reply_markup") is not None


def test_telegram_cmd_start_pide_ciudad_si_no_hay_config(monkeypatch, tmp_path):
    import storage as st
    from telegram_handlers import cmd_start, ciudad_configurada

    db = str(tmp_path / "tg_start.db")
    st.inicializar_bd(db)
    monkeypatch.setattr(st, "_db_path", lambda: db)

    update = MagicMock()
    update.effective_chat.id = 7
    update.message.reply_text = AsyncMock()
    context = MagicMock()
    context.args = []

    assert ciudad_configurada("7") is False
    asyncio.run(cmd_start(update, context))
    msg = update.message.reply_text.await_args[0][0]
    assert "región" in msg.lower() or "region" in msg.lower()
    assert update.message.reply_text.await_args.kwargs.get("reply_markup") is not None


def test_telegram_cmd_start_deep_link_configura_ciudad(monkeypatch, tmp_path):
    import storage as st
    from telegram_handlers import cmd_start, ciudad_configurada, lugar_para_chat

    db = str(tmp_path / "tg_deeplink.db")
    st.inicializar_bd(db)
    monkeypatch.setattr(st, "_db_path", lambda: db)

    update = MagicMock()
    update.effective_chat.id = 88
    update.message.reply_text = AsyncMock()
    context = MagicMock()
    context.args = ["bogota"]

    asyncio.run(cmd_start(update, context))
    assert ciudad_configurada("88") is True
    assert lugar_para_chat("88") == "bogota"
    assert "Bogotá" in update.message.reply_text.await_args[0][0]


def test_telegram_callback_elige_ciudad(monkeypatch, tmp_path):
    import storage as st
    from telegram_handlers import callback_elegir_ciudad, ciudad_configurada, lugar_para_chat

    db = str(tmp_path / "tg_cb.db")
    st.inicializar_bd(db)
    monkeypatch.setattr(st, "_db_path", lambda: db)

    query = MagicMock()
    query.data = "ciudad:bogota"
    query.answer = AsyncMock()
    query.edit_message_text = AsyncMock()
    query.message.chat_id = 55
    update = MagicMock()
    update.callback_query = query
    context = MagicMock()

    asyncio.run(callback_elegir_ciudad(update, context))
    assert ciudad_configurada("55") is True
    assert lugar_para_chat("55") == "bogota"
    assert "Bogotá" in query.edit_message_text.await_args[0][0]


# ── Tests /api/incendios con Fallback de Feed Abierto ─────────────────────────

def test_api_incendios_fallback_exitoso(client, monkeypatch):
    import api
    from sources import firms

    def mock_obtener_focos_falla(*args, **kwargs):
        raise firms.FirmsSinClave("Clave inválida simulada")

    foco_mock = firms.Foco(
        lat=11.24, lon=-74.19, frp=15.0, confianza="alta",
        ts=datetime.now(timezone.utc), satelite="N", dia_noche="D",
        distancia_km=2.5,
    )
    monkeypatch.setattr(api.firms, "obtener_focos", mock_obtener_focos_falla)
    monkeypatch.setattr(api.firms, "obtener_focos_feed_abierto", lambda *args, **kwargs: [foco_mock])

    res = client.get("/api/incendios?lugar_id=santa-marta")
    assert res.status_code == 200
    data = res.json()
    assert data["disponible"] is True
    assert len(data["focos"]) == 1
    assert data["focos"][0]["frp"] == 15.0


def test_api_incendios_fallback_falla_completa(client, monkeypatch):
    import api
    from sources import firms

    def mock_obtener_focos_falla(*args, **kwargs):
        raise firms.FirmsSinClave("Clave inválida simulada")

    def mock_feed_abierto_falla(*args, **kwargs):
        raise firms.FirmsSinDatos("Feed abierto inaccesible")

    monkeypatch.setattr(api.firms, "obtener_focos", mock_obtener_focos_falla)
    monkeypatch.setattr(api.firms, "obtener_focos_feed_abierto", mock_feed_abierto_falla)

    res = client.get("/api/incendios?lugar_id=santa-marta")
    assert res.status_code == 200
    data = res.json()
    assert data["disponible"] is False
    assert data["motivo"] == "sin_clave"


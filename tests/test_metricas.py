"""Métricas de embudo web → Telegram."""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi.testclient import TestClient

from api import app
import storage


@pytest.fixture
def client():
    return TestClient(app)


def test_incrementar_y_resumen_metricas(tmp_path, monkeypatch):
    db = str(tmp_path / "met.db")
    storage.inicializar_bd(db)
    monkeypatch.setattr(storage, "_db_path", lambda: db)

    storage.incrementar_metrica("cta_click", 2)
    storage.incrementar_metrica("share")
    storage.guardar_config("ciudad:42", "bogota")

    resumen = storage.resumen_metricas()
    assert resumen["cta_click"] == 2
    assert resumen["share"] == 1
    assert resumen["telegram_start"] == 0
    assert resumen["chats_con_ciudad"] == 1


def test_post_metrics_event(client, tmp_path, monkeypatch):
    db = str(tmp_path / "met_api.db")
    storage.inicializar_bd(db)
    monkeypatch.setattr(storage, "_db_path", lambda: db)

    res = client.post("/api/metrics/event", json={"evento": "cta_click"})
    assert res.status_code == 200
    assert storage.resumen_metricas()["cta_click"] == 1


def test_handler_aire_registrado():
    from telegram.ext import Application, CommandHandler

    import telegram_handlers

    app = Application.builder().token("123456789:ABCdefGHIjklMNOpqrsTUVwxyz").build()
    telegram_handlers.registrar(app)
    comandos: set[str] = set()
    for grupo in app.handlers.values():
        for handler in grupo:
            if isinstance(handler, CommandHandler):
                comandos.update(handler.commands)
    assert "aire" in comandos
    assert "hoy" in comandos
    assert "semanal" in comandos
    assert "web" in comandos
    assert "silencio" in comandos
    assert "activar" in comandos


def test_url_dashboard_con_ciudad(monkeypatch):
    from telegram_handlers import url_dashboard

    monkeypatch.setenv("DASHBOARD_URL", "https://ejemplo.test")
    assert url_dashboard("bogota") == "https://ejemplo.test/?ciudad=bogota"
    assert url_dashboard(None).endswith("/")


def test_digest_semanal_una_vez_por_semana(monkeypatch, tmp_path):
    import notificador
    import storage as st

    db = str(tmp_path / "digest.db")
    st.inicializar_bd(db)
    monkeypatch.setattr(st, "_db_path", lambda: db)
    st.guardar_config("ciudad:44", "bogota")

    # Domingo 14:00 UTC
    domingo = datetime(2026, 3, 8, 14, 0, tzinfo=timezone.utc)
    enviados: list[str] = []

    def espia(texto, cid):
        enviados.append(cid)
        return True

    n1 = notificador.revisar_digest_semanal(enviar=espia, ahora=domingo)
    n2 = notificador.revisar_digest_semanal(enviar=espia, ahora=domingo)
    assert n1 == 1
    assert n2 == 0
    assert len(enviados) == 1

    # Lunes: no envía
    lunes = datetime(2026, 3, 9, 14, 0, tzinfo=timezone.utc)
    assert notificador.revisar_digest_semanal(enviar=espia, ahora=lunes) == 0


def test_cmd_web(monkeypatch, tmp_path):
    import storage as st
    from telegram_handlers import cmd_web

    db = str(tmp_path / "web.db")
    st.inicializar_bd(db)
    monkeypatch.setattr(st, "_db_path", lambda: db)
    monkeypatch.setenv("DASHBOARD_URL", "https://demo.test")
    st.guardar_config("ciudad:21", "cali")

    update = MagicMock()
    update.effective_chat.id = 21
    update.message.reply_text = AsyncMock()
    context = MagicMock()
    context.args = []

    asyncio.run(cmd_web(update, context))
    msg = update.message.reply_text.await_args[0][0]
    assert "ciudad=cali" in msg
    assert "Cali" in msg


def test_silencio_bloquea_alerta(monkeypatch, tmp_path):
    import notificador
    import storage as st
    from sources.base import Lectura
    from telegram_handlers import alertas_silenciadas

    db = str(tmp_path / "sil.db")
    st.inicializar_bd(db)
    monkeypatch.setattr(st, "_db_path", lambda: db)

    chat = "777"
    ahora = datetime.now(timezone.utc)
    st.guardar_config(f"ciudad:{chat}", "bogota")
    st.guardar_config(
        f"silencio:hasta:{chat}",
        (ahora + timedelta(hours=12)).isoformat(),
    )
    assert alertas_silenciadas(chat, ahora) is True

    lectura = Lectura(
        fuente="openmeteo-aire",
        lugar_id="bogota",
        metrica="pm25",
        valor=90.0,
        unidad="µg/m³",
        procedencia="modelo",
        estacion_nombre="",
        ts=ahora,
    )
    monkeypatch.setattr(st, "ultimo_valor", lambda *a, **k: lectura)
    enviados: list[str] = []
    accion = notificador.revisar_y_notificar(
        "bogota", chat, enviar=lambda t, c: enviados.append(c) or True, ahora=ahora,
    )
    assert accion == "silencio"
    assert enviados == []


def test_cmd_silencio_y_activar(monkeypatch, tmp_path):
    import storage as st
    from telegram_handlers import alertas_silenciadas, cmd_activar, cmd_silencio

    db = str(tmp_path / "sil_cmd.db")
    st.inicializar_bd(db)
    monkeypatch.setattr(st, "_db_path", lambda: db)

    update = MagicMock()
    update.effective_chat.id = 12
    update.message.reply_text = AsyncMock()
    context = MagicMock()
    context.args = ["48"]

    asyncio.run(cmd_silencio(update, context))
    assert alertas_silenciadas("12") is True

    asyncio.run(cmd_activar(update, context))
    assert alertas_silenciadas("12") is False


def test_callback_region_muestra_ciudades(monkeypatch, tmp_path):
    import storage as st
    from telegram_handlers import callback_navegacion_ciudad

    db = str(tmp_path / "reg.db")
    st.inicializar_bd(db)
    monkeypatch.setattr(st, "_db_path", lambda: db)

    query = MagicMock()
    query.data = "region:caribe"
    query.answer = AsyncMock()
    query.edit_message_text = AsyncMock()
    update = MagicMock()
    update.callback_query = query
    context = MagicMock()

    asyncio.run(callback_navegacion_ciudad(update, context))
    msg = query.edit_message_text.await_args[0][0]
    assert "Caribe" in msg
    assert query.edit_message_text.await_args.kwargs.get("reply_markup") is not None


def test_cmd_semanal_sin_historial(monkeypatch, tmp_path):
    import storage as st
    from telegram_handlers import cmd_semanal

    db = str(tmp_path / "sem.db")
    st.inicializar_bd(db)
    monkeypatch.setattr(st, "_db_path", lambda: db)
    st.guardar_config("ciudad:33", "bogota")

    update = MagicMock()
    update.effective_chat.id = 33
    update.message.reply_text = AsyncMock()
    update.message.reply_chat_action = AsyncMock()
    context = MagicMock()

    asyncio.run(cmd_semanal(update, context))
    assert "Semanal" in update.message.reply_text.await_args[0][0]


def test_summary_metrics_requiere_token(client, monkeypatch):
    monkeypatch.delenv("METRICS_ADMIN_TOKEN", raising=False)
    res = client.get("/api/metrics/summary", headers={"X-Metrics-Token": "x"})
    assert res.status_code == 403

    monkeypatch.setenv("METRICS_ADMIN_TOKEN", "secreto-test")
    res = client.get("/api/metrics/summary", headers={"X-Metrics-Token": "secreto-test"})
    assert res.status_code == 200
    data = res.json()
    assert "cta_click" in data
    assert "starts_total" in data


def test_telegram_start_incrementa_metrica(monkeypatch, tmp_path):
    import storage as st
    from telegram_handlers import cmd_start

    db = str(tmp_path / "tg_met.db")
    st.inicializar_bd(db)
    monkeypatch.setattr(st, "_db_path", lambda: db)

    update = MagicMock()
    update.effective_chat.id = 1
    update.message.reply_text = AsyncMock()
    context = MagicMock()
    context.args = []

    asyncio.run(cmd_start(update, context))
    assert st.resumen_metricas()["telegram_start"] == 1


def test_cmd_hoy_sin_ciudad_muestra_teclado(monkeypatch, tmp_path):
    import storage as st
    from telegram_handlers import cmd_hoy

    db = str(tmp_path / "tg_hoy.db")
    st.inicializar_bd(db)
    monkeypatch.setattr(st, "_db_path", lambda: db)

    update = MagicMock()
    update.effective_chat.id = 3
    update.message.reply_text = AsyncMock()
    context = MagicMock()

    asyncio.run(cmd_hoy(update, context))
    assert update.message.reply_text.await_args.kwargs.get("reply_markup") is not None


def test_recordatorio_soft_una_vez(monkeypatch, tmp_path):
    import notificador
    import storage as st
    from sources.base import Lectura

    db = str(tmp_path / "soft.db")
    st.inicializar_bd(db)
    monkeypatch.setattr(st, "_db_path", lambda: db)

    chat = "555"
    st.guardar_config(f"ciudad:{chat}", "bogota")
    st.guardar_config(
        f"onboarding:ts:{chat}",
        (datetime.now(timezone.utc) - timedelta(days=5)).isoformat(),
    )
    ahora = datetime.now(timezone.utc)
    lectura = Lectura(
        fuente="openmeteo-aire",
        lugar_id="bogota",
        metrica="pm25",
        valor=80.0,
        unidad="µg/m³",
        procedencia="modelo",
        estacion_nombre="",
        ts=ahora,
    )

    enviados: list[str] = []

    def espia(texto, cid):
        enviados.append(cid)
        return True

    monkeypatch.setattr(st, "ultimo_valor", lambda *a, **k: lectura)
    monkeypatch.setattr(notificador, "_umbral", lambda _c: 35.0)

    n1 = notificador.revisar_recordatorio_activacion(enviar=espia, ahora=ahora)
    n2 = notificador.revisar_recordatorio_activacion(enviar=espia, ahora=ahora)

    assert n1 == 1
    assert n2 == 0
    assert len(enviados) == 1
    assert st.obtener_config(f"recordatorio:soft:{chat}") == "1"

"""
telegram_handlers.py — Comandos del bot, compartidos por dos modos de ejecución:

  - bot.py  → polling (para correr local).
  - api.py  → webhook (en Render; Telegram hace POST a la API).

Sin efectos de import (no configura logging ni toca la BD): eso lo hace quien lo
use. Así la API puede importar los handlers sin arrastrar el arranque del bot.
"""
from __future__ import annotations

import asyncio
import json
import logging
import unicodedata
from datetime import datetime

from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import Application, CommandHandler, ContextTypes

import storage
from alerts import formato_estado
from config import cfg
from locations import DEFAULT_LUGAR, LUGARES
from sources.openmeteo_aire import OpenMeteoAireSinDatos
from sources.openmeteo_aire import obtener_ultimo as openmeteo_obtener
from sources.registry import lugar_efectivo, por_id

logger = logging.getLogger(__name__)


def _normalizar_texto(texto: str) -> str:
    """Pasa a minúsculas ASCII sin tildes y con guiones, para comparar ciudades."""
    sin_tildes = "".join(
        c for c in unicodedata.normalize("NFKD", texto.strip().lower())
        if not unicodedata.combining(c)
    )
    return "-".join(sin_tildes.replace("_", " ").split())


def resolver_lugar(entrada: str) -> str | None:
    """Resuelve un id o nombre de ciudad (con o sin tildes) a una clave de LUGARES."""
    norm = _normalizar_texto(entrada)
    if not norm:
        return None
    if norm in LUGARES:
        return norm
    for cid, datos in LUGARES.items():
        nombre_corto = datos.get("nombre", cid).split(",")[0]
        if _normalizar_texto(nombre_corto) == norm:
            return cid
    return None


def _leer_config_seguro(clave: str, default: str = "") -> str:
    try:
        return storage.obtener_config(clave, default)
    except Exception:  # noqa: BLE001 — tolera tests sin BD inicializada
        return default


def lugar_con_id(lugar_id: str) -> dict:
    lugar = LUGARES[lugar_id].copy()
    lugar["_id"] = lugar_id
    return lugar


def lugar_para_chat(chat_id: str) -> str:
    raw = _leer_config_seguro(f"ciudad:{chat_id}")
    return raw if raw in LUGARES else DEFAULT_LUGAR


def umbral_para_chat(chat_id: str) -> float:
    raw = _leer_config_seguro(f"umbral:{chat_id}")
    try:
        return float(raw) if raw else cfg.UMBRAL_PM25_DEFAULT
    except ValueError:
        return cfg.UMBRAL_PM25_DEFAULT


def _historial_alertas_chat(chat_id: str) -> list[dict]:
    raw = _leer_config_seguro(f"alerta:historial:{chat_id}", "[]")
    try:
        datos = json.loads(raw) if raw else []
        return datos if isinstance(datos, list) else []
    except (ValueError, TypeError):
        return []


def obtener_aire(lugar_id: str):
    """
    Aire del lugar. La fuente activa es Open-Meteo (CAMS). OpenAQ no está en
    el registro: no cubre estas ciudades y su adaptador quedó como referencia.
    Devuelve None si la fuente no tiene datos.
    """
    lugar = lugar_con_id(lugar_id)
    try:
        return openmeteo_obtener(lugar)
    except OpenMeteoAireSinDatos as exc:
        logger.warning("Open-Meteo sin datos de aire: %s", exc)
    except Exception as exc:  # noqa: BLE001 — nunca dejar escapar una excepción
        logger.exception("Open-Meteo error inesperado: %s", exc)
    return None


def extras_estado(lugar_id: str) -> str:
    """Líneas extra de /estado con clima y energía (leídas de caché)."""
    lineas: list[str] = []
    for fuente_id in ("openmeteo-clima", "xm"):
        registrada = por_id(fuente_id)
        if registrada is None:
            continue
        efectivo = lugar_efectivo(fuente_id, lugar_id)
        lectura = storage.ultimo_valor(fuente_id, efectivo, registrada.metrica)
        if lectura is None:
            continue
        lineas.append(
            f"{registrada.etiqueta}: *{lectura.valor:.1f} {lectura.unidad}* "
            f"({lectura.antiguedad_texto()})"
        )
    return "\n" + "\n".join(lineas) if lineas else ""


# ── Handlers ──────────────────────────────────────────────────────────────────

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = str(update.effective_chat.id)
    lugar_id = await asyncio.to_thread(lugar_para_chat, chat_id)
    nombre = LUGARES[lugar_id]["nombre"]
    texto = (
        f"🌤️ *¡Bienvenido a ClimaBot — {nombre}!*\n\n"
        f"Monitoreo de calidad del aire, clima y energía para {nombre}.\n\n"
        "Comandos disponibles:\n"
        "• `/estado [ciudad]` — Ver la situación ahora\n"
        "• `/ciudad [nombre]` — Elegir tu ciudad monitoreada\n"
        "• `/umbral N` — Cambiar tu umbral de alerta (ej. `/umbral 35`)\n"
        "• `/historial [n]` — Últimas alertas registradas\n"
        "• `/ayuda` — Más información\n\n"
        "ℹ️ Los datos de aire provienen del modelo Copernicus CAMS."
    )
    await update.message.reply_text(texto, parse_mode=ParseMode.MARKDOWN)


async def cmd_ciudad(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """/ciudad [nombre|id] — Muestra o cambia la ciudad monitoreada para este chat."""
    chat_id = str(update.effective_chat.id)
    if not context.args:
        actual = await asyncio.to_thread(lugar_para_chat, chat_id)
        lista = "\n".join(
            f"• `{cid}` — {datos['nombre'].split(',')[0]}"
            for cid, datos in LUGARES.items()
        )
        await update.message.reply_text(
            f"📍 Tu ciudad actual es *{LUGARES[actual]['nombre']}* (`{actual}`).\n\n"
            f"Para cambiarla usa `/ciudad bogota` (o el nombre):\n{lista}",
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    consulta = " ".join(context.args)
    nuevo = resolver_lugar(consulta)
    if nuevo is None:
        disponibles = ", ".join(f"`{cid}`" for cid in LUGARES)
        await update.message.reply_text(
            f"❌ Ciudad no reconocida: _{consulta}_.\nDisponibles: {disponibles}",
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    await asyncio.to_thread(storage.guardar_config, f"ciudad:{chat_id}", nuevo)
    await update.message.reply_text(
        f"✅ Ciudad actualizada a *{LUGARES[nuevo]['nombre']}* (`{nuevo}`).\n"
        "Tus comandos `/estado`, `/historial` y alertas usarán esta ciudad.",
        parse_mode=ParseMode.MARKDOWN,
    )


async def cmd_estado(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = str(update.effective_chat.id)
    if context.args:
        lugar_id = resolver_lugar(" ".join(context.args))
        if lugar_id is None:
            disponibles = ", ".join(f"`{cid}`" for cid in LUGARES)
            await update.message.reply_text(
                f"❌ Ciudad no encontrada. Disponibles: {disponibles}",
                parse_mode=ParseMode.MARKDOWN,
            )
            return
    else:
        lugar_id = await asyncio.to_thread(lugar_para_chat, chat_id)

    umbral = await asyncio.to_thread(umbral_para_chat, chat_id)

    await update.message.reply_chat_action(action="typing")

    try:
        def _cargar():
            lec = obtener_aire(lugar_id)
            if lec is None:
                return None
            return formato_estado(lec, umbral) + extras_estado(lugar_id)

        texto = await asyncio.to_thread(_cargar)
        if texto is None:
            await update.message.reply_text(
                "⚠️ No hay datos de calidad del aire disponibles ahora mismo.\n"
                "Inténtalo de nuevo en unos minutos."
            )
            return
    except Exception as exc:  # noqa: BLE001
        logger.exception("Error inesperado en /estado: %s", exc)
        texto = "❌ Error interno obteniendo los datos. Inténtalo de nuevo."

    await update.message.reply_text(texto, parse_mode=ParseMode.MARKDOWN)


async def cmd_umbral(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = str(update.effective_chat.id)

    if not context.args:
        umbral_actual = await asyncio.to_thread(umbral_para_chat, chat_id)
        await update.message.reply_text(
            f"Tu umbral actual es *{umbral_actual:.1f} µg/m³*.\nPara cambiarlo: `/umbral 35`",
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    try:
        nuevo = float(context.args[0])
        if not (1 <= nuevo <= 500):
            raise ValueError
    except ValueError:
        await update.message.reply_text(
            "❌ Usa un número entre 1 y 500.\nEjemplo: `/umbral 35`",
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    await asyncio.to_thread(storage.guardar_config, f"umbral:{chat_id}", str(nuevo))
    await update.message.reply_text(
        f"✅ Umbral actualizado a *{nuevo:.1f} µg/m³*.\n"
        f"Recibirás alertas cuando PM2.5 supere este valor.",
        parse_mode=ParseMode.MARKDOWN,
    )


async def cmd_historial(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    /historial [n] — Muestra las últimas N alertas enviadas (default 5, máx 10).
    Usa el registro real de alertas enviadas cuando existe; si aún no hay eventos
    guardados, revisa las lecturas recientes de PM2.5 sobre el umbral.
    """
    try:
        n = max(1, min(int(context.args[0]), 10)) if context.args else 5
    except (ValueError, IndexError):
        n = 5

    chat_id = str(update.effective_chat.id)
    await update.message.reply_chat_action(action="typing")

    eventos = await asyncio.to_thread(_historial_alertas_chat, chat_id)
    if eventos:
        recientes = eventos[:n]
        lineas = [f"🚨 *Últimas {len(recientes)} alertas enviadas*\n"]
        for ev in recientes:
            ts_raw = str(ev.get("ts", ""))
            try:
                ts_fmt = datetime.fromisoformat(ts_raw).strftime("%d/%m %H:%M UTC")
            except ValueError:
                ts_fmt = ts_raw
            lid = ev.get("lugar_id", DEFAULT_LUGAR)
            ciudad = LUGARES.get(lid, {}).get("nombre", lid).split(",")[0]
            resumen = ev.get("resumen", ev.get("accion", "alerta"))
            lineas.append(f"• {ts_fmt} ({ciudad}) — {resumen}")
        await update.message.reply_text("\n".join(lineas), parse_mode=ParseMode.MARKDOWN)
        return

    lugar_id = await asyncio.to_thread(lugar_para_chat, chat_id)
    try:
        registros = await asyncio.to_thread(
            storage.historial, "openmeteo-aire", lugar_id, "pm25", n * 10
        )
    except Exception as exc:  # noqa: BLE001
        logger.exception("Error leyendo historial: %s", exc)
        await update.message.reply_text("❌ No se pudo leer el historial.")
        return

    if not registros:
        await update.message.reply_text(
            "📭 Todavía no hay historial de lecturas guardado.\n"
            "El recolector necesita haber corrido al menos una vez."
        )
        return

    from alerts import nivel_pm25  # noqa: PLC0415

    umbral = await asyncio.to_thread(umbral_para_chat, chat_id)

    # Filtramos las que superaron el umbral
    alertas = [r for r in registros if r.valor >= umbral]
    if not alertas:
        await update.message.reply_text(
            f"✅ Sin alertas en las últimas {len(registros)} lecturas\n"
            f"_(umbral actual: {umbral:.0f} µg/m³)_",
            parse_mode=ParseMode.MARKDOWN,
        )
        return

    alertas = alertas[:n]
    nombre_corto = LUGARES.get(lugar_id, {}).get("nombre", lugar_id).split(",")[0]
    lineas = [
        f"🚨 *Últimas {len(alertas)} alertas de PM2.5 — {nombre_corto}* "
        f"(umbral: {umbral:.0f} µg/m³)\n"
    ]
    for r in alertas:
        ts_local = r.ts.strftime("%d/%m %H:%M") if hasattr(r.ts, "strftime") else str(r.ts)
        etiqueta, _ = nivel_pm25(r.valor)
        lineas.append(f"• {ts_local} — *{r.valor:.1f} µg/m³* ({etiqueta})")

    await update.message.reply_text("\n".join(lineas), parse_mode=ParseMode.MARKDOWN)


async def cmd_ayuda(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = str(update.effective_chat.id)
    lugar_id = await asyncio.to_thread(lugar_para_chat, chat_id)
    nombre = LUGARES[lugar_id]["nombre"]
    texto = (
        f"🌤️ *ClimaBot — {nombre}*\n\n"
        "*Comandos:*\n"
        "• `/estado [ciudad]` — Situación actual\n"
        "• `/ciudad [nombre]` — Elegir ciudad por defecto\n"
        "• `/umbral N` — Cambiar umbral de alerta\n"
        "• `/historial [n]` — Últimas alertas (default 5)\n"
        "• `/ayuda` — Esta ayuda\n\n"
        "*Fuentes:*\n"
        "• Aire: modelo Copernicus CAMS (Open-Meteo)\n"
        "• Clima: Open-Meteo · Energía: XM\n\n"
        "*Escala PM2.5:*\n"
        "🟢 0-12 Buena · 🟡 12-35 Moderada · 🟠 35-55 Dañina grupos sensibles\n"
        "🔴 55-150 Dañina · 🟣 150-250 Muy dañina · ⚫ >250 Peligrosa"
    )
    await update.message.reply_text(texto, parse_mode=ParseMode.MARKDOWN)


async def cmd_error(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Última red de seguridad: ningún error debe tumbar el bot."""
    logger.exception("Excepción no capturada en un handler:", exc_info=context.error)


def registrar(app: Application) -> None:
    """Registra los comandos y el error handler en una Application de PTB."""
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("ciudad", cmd_ciudad))
    app.add_handler(CommandHandler("estado", cmd_estado))
    app.add_handler(CommandHandler("umbral", cmd_umbral))
    app.add_handler(CommandHandler("historial", cmd_historial))
    app.add_handler(CommandHandler("ayuda", cmd_ayuda))
    app.add_error_handler(cmd_error)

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
import os
from datetime import datetime, timedelta, timezone

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes

import ica as ica_mod
import metricas
import storage
from alerts import formato_estado, nivel_pm25
from config import cfg
from locations import DEFAULT_LUGAR, LUGARES, REGIONES, ciudades_de_region
from sources.openmeteo_aire import OpenMeteoAireSinDatos
from sources.openmeteo_aire import obtener_ultimo as openmeteo_obtener
from sources.registry import lugar_efectivo, por_id

logger = logging.getLogger(__name__)

_CIUDAD_CALLBACK_PREFIX = "ciudad:"
_REGION_CALLBACK_PREFIX = "region:"
_REGIONES_MENU = "regiones:"


def _escape_md(texto: str) -> str:
    """Escapa caracteres especiales del Markdown legacy de Telegram."""
    return (
        str(texto)
        .replace("\\", "\\\\")
        .replace("*", "\\*")
        .replace("_", "\\_")
        .replace("`", "\\`")
        .replace("[", "\\[")
    )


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


def ciudad_configurada(chat_id: str) -> bool:
    """True solo si el chat eligió ciudad (no el default implícito)."""
    raw = _leer_config_seguro(f"ciudad:{chat_id}")
    return raw in LUGARES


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


def _teclado_regiones() -> InlineKeyboardMarkup:
    """Menú de regiones (25 ciudades no caben cómodas en un solo teclado)."""
    filas: list[list[InlineKeyboardButton]] = []
    fila: list[InlineKeyboardButton] = []
    for rid, datos in REGIONES.items():
        etiqueta = str(datos["etiqueta"])
        fila.append(
            InlineKeyboardButton(etiqueta, callback_data=f"{_REGION_CALLBACK_PREFIX}{rid}")
        )
        if len(fila) == 2:
            filas.append(fila)
            fila = []
    if fila:
        filas.append(fila)
    return InlineKeyboardMarkup(filas)


def _teclado_ciudades(region_id: str | None = None) -> InlineKeyboardMarkup:
    """Ciudades de una región, o todas si no se pasa región."""
    if region_id:
        ids = ciudades_de_region(region_id)
    else:
        ids = list(LUGARES.keys())
    filas: list[list[InlineKeyboardButton]] = []
    fila: list[InlineKeyboardButton] = []
    for cid in ids:
        nombre = LUGARES[cid]["nombre"].split(",")[0]
        fila.append(
            InlineKeyboardButton(nombre, callback_data=f"{_CIUDAD_CALLBACK_PREFIX}{cid}")
        )
        if len(fila) == 2:
            filas.append(fila)
            fila = []
    if fila:
        filas.append(fila)
    filas.append(
        [InlineKeyboardButton("« Regiones", callback_data=_REGIONES_MENU)]
    )
    return InlineKeyboardMarkup(filas)


def _texto_comandos() -> str:
    return (
        "Comandos:\n"
        "• `/estado` o `/aire` — Ver la situación ahora\n"
        "• `/hoy` — Resumen de aire e incendios\n"
        "• `/semanal` — Resumen de la última semana\n"
        "• `/web` — Abrir el dashboard de tu ciudad\n"
        "• `/ciudad` — Cambiar ciudad (región o nombre)\n"
        "• `/umbral N` — Umbral de alerta (ej. `/umbral 35`)\n"
        "• `/silencio [h]` — Pausar alertas (default 24 h)\n"
        "• `/activar` — Reactivar alertas\n"
        "• `/historial [n]` — Últimas alertas\n"
        "• `/ayuda` — Más información"
    )


def url_dashboard(lugar_id: str | None = None) -> str:
    """Link al front (Vercel) con `?ciudad=` para deep link."""
    base = os.environ.get(
        "DASHBOARD_URL", "https://clima-plataforma.vercel.app",
    ).strip().rstrip("/")
    if lugar_id and lugar_id in LUGARES:
        return f"{base}/?ciudad={lugar_id}"
    return base + "/"


def alertas_silenciadas(chat_id: str, ahora: datetime | None = None) -> bool:
    """True si el chat pidió silencio y aún no venció."""
    ahora = ahora or datetime.now(timezone.utc)
    raw = _leer_config_seguro(f"silencio:hasta:{chat_id}")
    if not raw:
        return False
    try:
        hasta = datetime.fromisoformat(raw)
    except ValueError:
        return False
    if hasta.tzinfo is None:
        hasta = hasta.replace(tzinfo=timezone.utc)
    return ahora < hasta


def texto_digest_semanal(lugar_id: str, chat_id: str) -> str:
    """Resumen de ~7 días a partir del historial en caché."""
    nombre = LUGARES[lugar_id]["nombre"]
    umbral = umbral_para_chat(chat_id)
    lecturas = storage.historial("openmeteo-aire", lugar_id, "pm25", 7 * 24)
    if not lecturas:
        return (
            f"📊 *Semanal — {nombre}*\n\n"
            "Todavía no hay historial suficiente. El recolector necesita haber corrido."
        )

    valores = [r.valor for r in lecturas]
    promedio = sum(valores) / len(valores)
    maximo = max(valores)
    sobre = sum(1 for v in valores if v >= umbral)
    etiqueta, _ = nivel_pm25(promedio)
    resumen_ica = ica_mod.resumen_pm25(valores)
    lineas = [
        f"📊 *Semanal — {nombre}*\n",
        f"Lecturas: *{len(valores)}* · PM2.5 promedio *{promedio:.1f}* µg/m³ ({etiqueta})",
        f"Máximo: *{maximo:.1f}* µg/m³ · Sobre umbral ({umbral:.0f}): *{sobre}* veces",
    ]
    if resumen_ica:
        lineas.append(f"ICA (promedio periodo): *{resumen_ica['valor']}* — {resumen_ica['categoria']}")
    eventos = _historial_alertas_chat(chat_id)
    semana = datetime.now(timezone.utc) - timedelta(days=7)
    recientes = 0
    for ev in eventos:
        try:
            ts = datetime.fromisoformat(str(ev.get("ts", "")))
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            if ts >= semana:
                recientes += 1
        except ValueError:
            continue
    lineas.append(f"Alertas enviadas (7 d): *{recientes}*")
    lineas.append(
        f"\n`/hoy` ahora · `/web` dashboard · `/silencio` pausar avisos.\n"
        f"{url_dashboard(lugar_id)}"
    )
    return "\n".join(lineas)


# Alias interno (tests / código previo).
_texto_digest_semanal = texto_digest_semanal


def _marcar_onboarding_ciudad(chat_id: str) -> None:
    """Marca cuándo el chat eligió ciudad (para recordatorios sin spam)."""
    try:
        storage.guardar_config(
            f"onboarding:ts:{chat_id}",
            datetime.now(timezone.utc).isoformat(),
        )
    except Exception:  # noqa: BLE001
        pass


def _guardar_ciudad(chat_id: str, lugar_id: str) -> None:
    storage.guardar_config(f"ciudad:{chat_id}", lugar_id)
    _marcar_onboarding_ciudad(chat_id)


def _resumen_aire_breve(lugar_id: str) -> str:
    """Una o dos líneas de contexto al activar la ciudad (caché primero)."""
    lectura = storage.ultimo_valor("openmeteo-aire", lugar_id, "pm25")
    if lectura is None:
        lectura = obtener_aire(lugar_id)
    if lectura is None:
        return "Todavía no hay lectura reciente en caché; prueba `/estado` en unos minutos."

    etiqueta, _ = nivel_pm25(lectura.valor)
    lineas = [f"Ahora: PM2.5 *{lectura.valor:.1f} µg/m³* — {etiqueta}"]
    historial = storage.historial("openmeteo-aire", lugar_id, "pm25", 24)
    if historial:
        resumen_ica = ica_mod.resumen_pm25([h.valor for h in historial])
        if resumen_ica:
            lineas.append(
                f"ICA *{resumen_ica['valor']}* — {resumen_ica['categoria']}"
            )
    lineas.append(
        "Te aviso si el PM2.5 supera tu umbral o hay un foco de calor cerca."
    )
    return "\n".join(lineas)


def _mensaje_ciudad_lista(nombre: str, lugar_id: str) -> str:
    return (
        f"✅ Ciudad configurada: *{nombre}*\n\n"
        f"{_resumen_aire_breve(lugar_id)}\n\n"
        f"{_texto_comandos()}"
    )


def _registrar_start(deep_link: bool) -> None:
    try:
        metricas.registrar(
            "telegram_start_deeplink" if deep_link else "telegram_start",
        )
    except Exception:  # noqa: BLE001
        pass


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

    # Deep link: t.me/Bot?start=bogota → /start bogota
    if context.args:
        elegido = resolver_lugar(context.args[0])
        if elegido is not None:
            await asyncio.to_thread(_registrar_start, True)
            await asyncio.to_thread(_guardar_ciudad, chat_id, elegido)
            nombre = LUGARES[elegido]["nombre"]
            texto = await asyncio.to_thread(_mensaje_ciudad_lista, nombre, elegido)
            await update.message.reply_text(texto, parse_mode=ParseMode.MARKDOWN)
            return

    await asyncio.to_thread(_registrar_start, False)
    ya_elige = await asyncio.to_thread(ciudad_configurada, chat_id)

    if not ya_elige:
        texto = (
            "🌤️ *¡Bienvenido a ClimaBot!*\n\n"
            "Alertas de calidad del aire e incendios para tu ciudad en Colombia. "
            "Datos abiertos; nunca fingimos que un dato viejo sea en vivo.\n\n"
            "👉 Elige *región* y luego tu ciudad (o escribe `/ciudad bogota`):"
        )
        await update.message.reply_text(
            texto,
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=_teclado_regiones(),
        )
        return

    lugar_id = await asyncio.to_thread(lugar_para_chat, chat_id)
    nombre = LUGARES[lugar_id]["nombre"]
    texto = (
        f"🌤️ *¡Hola de nuevo — {nombre}!*\n\n"
        f"Monitoreo de aire, clima y energía para {nombre}.\n\n"
        f"{_texto_comandos()}\n\n"
        "ℹ️ Aire: modelo Copernicus CAMS (Open-Meteo)."
    )
    await update.message.reply_text(texto, parse_mode=ParseMode.MARKDOWN)


async def callback_navegacion_ciudad(
    update: Update, context: ContextTypes.DEFAULT_TYPE,
) -> None:
    """Callbacks: regiones → ciudades → elegir ciudad."""
    query = update.callback_query
    if query is None:
        return
    await query.answer()

    data = query.data or ""

    if data == _REGIONES_MENU:
        await query.edit_message_text(
            "📍 Elige una región:",
            reply_markup=_teclado_regiones(),
        )
        return

    if data.startswith(_REGION_CALLBACK_PREFIX):
        rid = data[len(_REGION_CALLBACK_PREFIX):]
        if rid not in REGIONES:
            await query.edit_message_text(
                "❌ Región no válida. Usa `/ciudad`.",
                reply_markup=_teclado_regiones(),
            )
            return
        etiqueta = REGIONES[rid]["etiqueta"]
        await query.edit_message_text(
            f"📍 *{etiqueta}* — elige ciudad:",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=_teclado_ciudades(rid),
        )
        return

    if not data.startswith(_CIUDAD_CALLBACK_PREFIX):
        return

    cid = data[len(_CIUDAD_CALLBACK_PREFIX):]
    if cid not in LUGARES:
        await query.edit_message_text(
            "❌ Ciudad no válida. Usa `/ciudad`.",
            reply_markup=_teclado_regiones(),
        )
        return

    chat_id = str(query.message.chat_id)
    await asyncio.to_thread(_guardar_ciudad, chat_id, cid)
    nombre = LUGARES[cid]["nombre"]
    texto = await asyncio.to_thread(_mensaje_ciudad_lista, nombre, cid)
    await query.edit_message_text(texto, parse_mode=ParseMode.MARKDOWN)


async def cmd_ciudad(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """/ciudad [nombre|id] — Muestra o cambia la ciudad monitoreada para este chat."""
    chat_id = str(update.effective_chat.id)
    if not context.args:
        actual = await asyncio.to_thread(lugar_para_chat, chat_id)
        configurada = await asyncio.to_thread(ciudad_configurada, chat_id)
        prefijo = (
            f"📍 Tu ciudad actual es *{LUGARES[actual]['nombre']}* (`{actual}`).\n\n"
            if configurada
            else "📍 Todavía no elegiste ciudad. Elige región o escribe `/ciudad bogota`:\n\n"
        )
        await update.message.reply_text(
            prefijo + "Regiones:",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=_teclado_regiones(),
        )
        return

    consulta = " ".join(context.args)
    nuevo = resolver_lugar(consulta)
    if nuevo is None:
        await update.message.reply_text(
            f"❌ Ciudad no reconocida: `{_escape_md(consulta)}`.\n"
            "Prueba el id (`bogota`) o elige región:",
            parse_mode=ParseMode.MARKDOWN,
            reply_markup=_teclado_regiones(),
        )
        return

    await asyncio.to_thread(_guardar_ciudad, chat_id, nuevo)
    nombre = LUGARES[nuevo]["nombre"]
    extra = await asyncio.to_thread(_resumen_aire_breve, nuevo)
    await update.message.reply_text(
        f"✅ Ciudad actualizada a *{nombre}* (`{nuevo}`).\n{extra}\n\n"
        "Tus comandos `/estado`, `/hoy` y alertas usarán esta ciudad.",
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
                reply_markup=_teclado_regiones(),
            )
            return
    else:
        if not await asyncio.to_thread(ciudad_configurada, chat_id):
            await update.message.reply_text(
                "📍 Primero elige tu ciudad:",
                reply_markup=_teclado_regiones(),
            )
            return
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


async def cmd_hoy(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Resumen corto: aire en caché + focos FIRMS cerca."""
    import notificador  # noqa: PLC0415

    chat_id = str(update.effective_chat.id)
    if not await asyncio.to_thread(ciudad_configurada, chat_id):
        await update.message.reply_text(
            "📍 Primero elige tu ciudad:",
            reply_markup=_teclado_regiones(),
        )
        return

    lugar_id = await asyncio.to_thread(lugar_para_chat, chat_id)
    nombre = LUGARES[lugar_id]["nombre"]
    umbral = await asyncio.to_thread(umbral_para_chat, chat_id)

    await update.message.reply_chat_action(action="typing")

    def _armar() -> str:
        bloque_aire = _resumen_aire_breve(lugar_id)
        focos = notificador._obtener_focos(lugar_id) or []  # noqa: SLF001
        cercanos = [
            f for f in focos
            if f.distancia_km <= 20.0 and f.es_significativo
        ]
        if cercanos:
            bloque_fuego = (
                f"🔥 *{len(cercanos)}* foco(s) a menos de 20 km "
                f"(más cercano: *{cercanos[0].distancia_km:.1f} km*)."
            )
        else:
            bloque_fuego = "🔥 Sin focos significativos cerca (últimas 48 h)."

        return (
            f"📋 *Hoy — {nombre}*\n\n"
            f"{bloque_aire}\n\n"
            f"{bloque_fuego}\n\n"
            f"Umbral de alerta: *{umbral:.0f} µg/m³*"
        )

    try:
        texto = await asyncio.to_thread(_armar)
    except Exception as exc:  # noqa: BLE001
        logger.exception("Error en /hoy: %s", exc)
        texto = "❌ No pude armar el resumen. Prueba `/estado`."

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


async def cmd_semanal(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = str(update.effective_chat.id)
    if not await asyncio.to_thread(ciudad_configurada, chat_id):
        await update.message.reply_text(
            "📍 Primero elige tu ciudad:",
            reply_markup=_teclado_regiones(),
        )
        return
    lugar_id = await asyncio.to_thread(lugar_para_chat, chat_id)
    await update.message.reply_chat_action(action="typing")
    texto = await asyncio.to_thread(texto_digest_semanal, lugar_id, chat_id)
    await update.message.reply_text(texto, parse_mode=ParseMode.MARKDOWN)


async def cmd_web(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Link al dashboard con la ciudad del chat (o la pedida)."""
    chat_id = str(update.effective_chat.id)
    if context.args:
        lugar_id = resolver_lugar(" ".join(context.args))
        if lugar_id is None:
            await update.message.reply_text(
                "❌ Ciudad no encontrada. Usa `/web` o `/web bogota`.",
                parse_mode=ParseMode.MARKDOWN,
            )
            return
    elif await asyncio.to_thread(ciudad_configurada, chat_id):
        lugar_id = await asyncio.to_thread(lugar_para_chat, chat_id)
    else:
        lugar_id = None

    url = url_dashboard(lugar_id)
    if lugar_id:
        nombre = LUGARES[lugar_id]["nombre"]
        await update.message.reply_text(
            f"🌐 Dashboard — *{nombre}*\n{url}",
            parse_mode=ParseMode.MARKDOWN,
        )
    else:
        await update.message.reply_text(
            f"🌐 Dashboard ClimaBot\n{url}\n\n"
            "Elige ciudad con `/ciudad` para un link directo.",
        )


async def cmd_silencio(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """/silencio [horas] — pausa alertas (1–168 h, default 24)."""
    chat_id = str(update.effective_chat.id)
    horas = 24
    if context.args:
        try:
            horas = int(context.args[0])
        except ValueError:
            await update.message.reply_text(
                "❌ Usa un número de horas. Ejemplo: `/silencio 48`",
                parse_mode=ParseMode.MARKDOWN,
            )
            return
    horas = max(1, min(horas, 168))
    hasta = datetime.now(timezone.utc) + timedelta(hours=horas)
    await asyncio.to_thread(
        storage.guardar_config, f"silencio:hasta:{chat_id}", hasta.isoformat(),
    )
    await update.message.reply_text(
        f"🔇 Alertas en pausa *{horas} h* (hasta {hasta.strftime('%d/%m %H:%M')} UTC).\n"
        "Usa `/activar` para reanudar antes.",
        parse_mode=ParseMode.MARKDOWN,
    )


async def cmd_activar(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = str(update.effective_chat.id)
    await asyncio.to_thread(storage.guardar_config, f"silencio:hasta:{chat_id}", "")
    await update.message.reply_text(
        "🔔 Alertas reactivadas. Te avisamos si el aire o un incendio se ponen feos."
    )


async def cmd_ayuda(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = str(update.effective_chat.id)
    configurada = await asyncio.to_thread(ciudad_configurada, chat_id)
    if configurada:
        lugar_id = await asyncio.to_thread(lugar_para_chat, chat_id)
        nombre = LUGARES[lugar_id]["nombre"]
        cabecera = f"🌤️ *ClimaBot — {nombre}*\n\n"
    else:
        cabecera = "🌤️ *ClimaBot*\n\nTodavía no elegiste ciudad: usa `/ciudad`.\n\n"

    texto = (
        f"{cabecera}"
        f"{_texto_comandos()}\n\n"
        "*Fuentes:*\n"
        "• Aire: modelo Copernicus CAMS (Open-Meteo)\n"
        "• Clima: Open-Meteo · Energía: XM\n"
        "• Incendios: NASA FIRMS\n\n"
        "*Escala PM2.5:*\n"
        "🟢 0-12 Buena · 🟡 12-35 Moderada · 🟠 35-55 Dañina grupos sensibles\n"
        "🔴 55-150 Dañina · 🟣 150-250 Muy dañina · ⚫ >250 Peligrosa"
    )
    await update.message.reply_text(texto, parse_mode=ParseMode.MARKDOWN)


async def cmd_error(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Última red de seguridad: ningún error debe tumbar el bot."""
    logger.exception("Excepción no capturada en un handler:", exc_info=context.error)


# Alias por compatibilidad con tests antiguos.
callback_elegir_ciudad = callback_navegacion_ciudad


async def configurar_menu_comandos(app: Application) -> None:
    """Menú nativo de Telegram (autocompletado al escribir /)."""
    from telegram import BotCommand  # noqa: PLC0415

    await app.bot.set_my_commands(
        [
            BotCommand("start", "Iniciar y elegir ciudad"),
            BotCommand("hoy", "Resumen aire e incendios"),
            BotCommand("semanal", "Resumen de la semana"),
            BotCommand("web", "Abrir dashboard"),
            BotCommand("estado", "Calidad del aire ahora"),
            BotCommand("aire", "Igual que /estado"),
            BotCommand("ciudad", "Cambiar ciudad"),
            BotCommand("umbral", "Umbral de alerta PM2.5"),
            BotCommand("silencio", "Pausar alertas"),
            BotCommand("activar", "Reactivar alertas"),
            BotCommand("historial", "Últimas alertas"),
            BotCommand("ayuda", "Ayuda y fuentes"),
        ],
    )


def registrar(app: Application) -> None:
    """Registra los comandos y el error handler en una Application de PTB."""
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("ciudad", cmd_ciudad))
    app.add_handler(CommandHandler("estado", cmd_estado))
    app.add_handler(CommandHandler("aire", cmd_estado))
    app.add_handler(CommandHandler("hoy", cmd_hoy))
    app.add_handler(CommandHandler("semanal", cmd_semanal))
    app.add_handler(CommandHandler("web", cmd_web))
    app.add_handler(CommandHandler("umbral", cmd_umbral))
    app.add_handler(CommandHandler("silencio", cmd_silencio))
    app.add_handler(CommandHandler("activar", cmd_activar))
    app.add_handler(CommandHandler("historial", cmd_historial))
    app.add_handler(CommandHandler("ayuda", cmd_ayuda))
    app.add_handler(
        CallbackQueryHandler(
            callback_navegacion_ciudad,
            pattern=r"^(ciudad:|region:|regiones:)",
        )
    )
    app.add_error_handler(cmd_error)

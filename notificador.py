"""
notificador.py — Alertas proactivas de PM2.5 por Telegram.

Lo dispara el collector (que corre cada 20 min en GitHub Actions). Los runners de
GitHub sí alcanzan api.telegram.org, así que el aviso sale desde ahí aunque la red
del usuario tenga bloqueado Telegram (por eso el bot responde por webhook, ver
telegram_handlers).

Evita el spam con histéresis y un estado guardado en `storage` (config_usuario),
que persiste entre ejecuciones porque cada pasada del collector es un proceso
nuevo:

  - normal → aire malo   : ALERTA (una vez, al cruzar el umbral)
  - aire malo (sostenido): RECORDATORIO, como mucho cada COOLDOWN
  - aire malo → normal   : aviso de NORMALIZADO
  - sin cambios          : nada

Si la última lectura está vieja (la fuente se cayó), no se alerta: avisar sobre
un dato obsoleto sería peor que no avisar.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone

import requests

import storage
from alerts import nivel_pm25, revisar_alerta, revisar_alerta_incendio
from config import cfg
from locations import DEFAULT_LUGAR, LUGARES

logger = logging.getLogger(__name__)

FUENTE_AIRE = "openmeteo-aire"
METRICA_AIRE = "pm25"

# Mientras el aire siga malo, no repetir el aviso más seguido que esto.
COOLDOWN_ALERTA_SEG = 6 * 3600
# No alertar con datos más viejos que esto (la fuente pudo haberse caído).
MAX_ANTIGUEDAD_ALERTA_MIN = 180
# Máximo de alertas enviadas que se conservan para /historial.
MAX_HISTORIAL_ALERTAS = 25
# Días tras elegir ciudad antes de un recordatorio único si el aire está cargado.
DIAS_ANTES_RECORDATORIO_SOFT = 3


def chats_con_ciudad_configurada(db_path: str | None = None) -> list[str]:
    """Chat IDs con ciudad válida guardada en config_usuario."""
    chats: list[str] = []
    for clave, valor in storage.listar_config_prefijo("ciudad:", db_path):
        if not clave.startswith("ciudad:"):
            continue
        if valor in LUGARES:
            chats.append(clave.split(":", 1)[1])
    return chats


def lugar_para_chat(chat_id: str) -> str:
    """Ciudad configurada por el chat, o DEFAULT_LUGAR si no hay una válida."""
    try:
        raw = storage.obtener_config(f"ciudad:{chat_id}")
    except Exception:  # noqa: BLE001
        raw = ""
    return raw if raw in LUGARES else DEFAULT_LUGAR


def _nombre_lugar(lugar_id: str) -> str:
    return LUGARES.get(lugar_id, {}).get("nombre", lugar_id)


def _registrar_evento_alerta(
    chat_id: str,
    tipo: str,
    accion: str,
    lugar_id: str,
    resumen: str,
    ahora: datetime,
) -> None:
    """Guarda la alerta realmente enviada para que /historial la muestre."""
    clave = f"alerta:historial:{chat_id}"
    try:
        crudo = storage.obtener_config(clave, "[]")
        eventos = json.loads(crudo) if crudo else []
        if not isinstance(eventos, list):
            eventos = []
    except (ValueError, TypeError):
        eventos = []

    eventos.insert(
        0,
        {
            "ts": ahora.isoformat(),
            "tipo": tipo,
            "accion": accion,
            "lugar_id": lugar_id,
            "resumen": resumen,
        },
    )
    storage.guardar_config(clave, json.dumps(eventos[:MAX_HISTORIAL_ALERTAS]))


def _umbral(chat_id: str) -> float:
    """Umbral configurado por el usuario, o el default. Igual que en el bot."""
    raw = storage.obtener_config(f"umbral:{chat_id}")
    try:
        return float(raw) if raw else cfg.UMBRAL_PM25_DEFAULT
    except ValueError:
        return cfg.UMBRAL_PM25_DEFAULT


def _parse_ts(raw: str) -> datetime | None:
    if not raw:
        return None
    try:
        return datetime.fromisoformat(raw)
    except ValueError:
        return None


def decidir(
    valor: float,
    umbral: float,
    estado: str,
    ultima_ts: datetime | None,
    ahora: datetime,
    cooldown_seg: float = COOLDOWN_ALERTA_SEG,
) -> tuple[str, str, datetime | None]:
    """
    Máquina de estados de la alerta. Función pura (sin I/O) para poder testearla.

    Returns:
        (accion, nuevo_estado, nueva_ts) con accion ∈
        {"alerta", "recordatorio", "normalizado", "nada"}.
    """
    if valor >= umbral:
        if estado != "activa":
            return "alerta", "activa", ahora
        if ultima_ts is None or (ahora - ultima_ts).total_seconds() >= cooldown_seg:
            return "recordatorio", "activa", ahora
        return "nada", "activa", ultima_ts

    if estado == "activa":
        return "normalizado", "normal", ultima_ts
    return "nada", "normal", ultima_ts


def _mensaje_normalizado(valor: float, umbral: float, nombre_lugar: str | None = None) -> str:
    etiqueta, _ = nivel_pm25(valor)
    cabecera = f"✅ *Aire normalizado — {nombre_lugar}*" if nombre_lugar else "✅ *Aire normalizado*"
    return (
        f"{cabecera}\n\n"
        f"PM2.5 bajó a *{valor:.1f} µg/m³*, por debajo de tu umbral "
        f"({umbral:.1f} µg/m³).\n"
        f"Calidad: {etiqueta}"
    )


def enviar_telegram(texto: str, chat_id: str) -> bool:
    """Envía un mensaje por la API de Telegram. Devuelve True si lo logró."""
    url = f"https://api.telegram.org/bot{cfg.TELEGRAM_BOT_TOKEN}/sendMessage"
    try:
        resp = requests.post(
            url,
            json={"chat_id": chat_id, "text": texto, "parse_mode": "Markdown"},
            timeout=15,
        )
        resp.raise_for_status()
        return True
    except Exception as exc:  # noqa: BLE001 — un fallo de envío no debe frenar el collector
        logger.warning("No se pudo enviar la alerta por Telegram: %s", exc)
        return False


def revisar_y_notificar(
    lugar_id: str | None = None,
    chat_id: str | None = None,
    *,
    enviar=enviar_telegram,
    ahora: datetime | None = None,
) -> str:
    """
    Revisa la última lectura de aire y notifica si corresponde.

    `enviar` y `ahora` son inyectables para los tests. Devuelve la acción tomada
    ("alerta" | "recordatorio" | "normalizado" | "nada" | "sin_datos" | "obsoleto").
    """
    chat_id = chat_id or cfg.TELEGRAM_CHAT_ID
    lugar_id = lugar_id or lugar_para_chat(chat_id)
    nombre = _nombre_lugar(lugar_id)
    ahora = ahora or datetime.now(timezone.utc)

    from telegram_handlers import alertas_silenciadas  # noqa: PLC0415

    if alertas_silenciadas(chat_id, ahora):
        logger.info("Alertas (%s): chat %s en silencio", lugar_id, chat_id)
        return "silencio"

    lectura = storage.ultimo_valor(FUENTE_AIRE, lugar_id, METRICA_AIRE)
    if lectura is None:
        logger.info("Alertas (%s): sin lectura de aire, nada que evaluar", lugar_id)
        return "sin_datos"

    antiguedad_min = (ahora - lectura.ts).total_seconds() / 60
    if antiguedad_min > MAX_ANTIGUEDAD_ALERTA_MIN:
        logger.info(
            "Alertas (%s): la lectura de aire tiene %.0f min; se omite para no alertar "
            "sobre un dato obsoleto", lugar_id, antiguedad_min,
        )
        return "obsoleto"

    umbral = _umbral(chat_id)
    estado = storage.obtener_config(f"alerta:estado:{chat_id}", "normal")
    ultima_ts = _parse_ts(storage.obtener_config(f"alerta:ultima:{chat_id}", ""))

    accion, nuevo_estado, nueva_ts = decidir(
        lectura.valor, umbral, estado, ultima_ts, ahora,
    )

    enviado = True
    if accion in ("alerta", "recordatorio"):
        mensaje = revisar_alerta(lectura.valor, umbral, nombre_lugar=nombre) or ""
        if accion == "recordatorio":
            mensaje = "🔁 *Recordatorio — la alerta sigue activa*\n\n" + mensaje
        enviado = enviar(mensaje, chat_id)
    elif accion == "normalizado":
        enviado = enviar(_mensaje_normalizado(lectura.valor, umbral, nombre_lugar=nombre), chat_id)

    # El estado solo avanza si el envío funcionó: si Telegram estaba inalcanzable,
    # se reintenta en la próxima pasada en vez de perder el aviso.
    if enviado and accion != "nada":
        storage.guardar_config(f"alerta:estado:{chat_id}", nuevo_estado)
        storage.guardar_config(
            f"alerta:ultima:{chat_id}", nueva_ts.isoformat() if nueva_ts else "",
        )
        etiqueta_nivel, _ = nivel_pm25(lectura.valor)
        _registrar_evento_alerta(
            chat_id,
            "pm25",
            accion,
            lugar_id,
            f"PM2.5 {lectura.valor:.1f} µg/m³ ({etiqueta_nivel})",
            ahora,
        )

    logger.info(
        "Alertas (%s): PM2.5=%.1f umbral=%.1f estado=%s -> %s (envío=%s)",
        lugar_id, lectura.valor, umbral, estado, accion, "ok" if enviado else "falló",
    )
    return accion


# ── 2ª regla: foco de calor cerca (FIRMS) ────────────────────────────────────

def _obtener_focos(lugar_id: str, dias: int = 2):
    """Focos de calor cerca del lugar, o None si FIRMS no está disponible."""
    from sources import firms  # import diferido: arrastra requests solo si se usa

    lugar = LUGARES[lugar_id].copy()
    lugar["_id"] = lugar_id
    try:
        return firms.obtener_focos(lugar, dias=dias)
    except firms.FirmsSinDatos as exc:  # incluye FirmsSinClave
        try:
            return firms.obtener_focos_feed_abierto(lugar, dias=dias)
        except Exception:
            pass
        logger.info("Alertas incendio: FIRMS no disponible (%s); se omite", exc)
        return None


def revisar_y_notificar_incendio(
    lugar_id: str | None = None,
    chat_id: str | None = None,
    *,
    enviar=enviar_telegram,
    ahora: datetime | None = None,
    focos=None,
) -> str:
    """
    Avisa si hay un foco de calor significativo cerca (2ª regla de alerta).

    `focos` es inyectable para los tests; si es None se consulta FIRMS en vivo.
    Reusa la misma histéresis anti-spam que el aire, con estado propio. Cuando el
    foco se despeja, resetea el estado en silencio (no manda "todo despejado":
    sería ruido).
    """
    chat_id = chat_id or cfg.TELEGRAM_CHAT_ID
    lugar_id = lugar_id or lugar_para_chat(chat_id)
    nombre = _nombre_lugar(lugar_id)
    ahora = ahora or datetime.now(timezone.utc)

    from telegram_handlers import alertas_silenciadas  # noqa: PLC0415

    if alertas_silenciadas(chat_id, ahora):
        return "silencio"

    if focos is None:
        focos = _obtener_focos(lugar_id)
    if focos is None:
        return "sin_datos"

    mensaje = revisar_alerta_incendio(focos, nombre_lugar=nombre)
    hay_fuego = mensaje is not None

    estado = storage.obtener_config(f"alerta:incendio:estado:{chat_id}", "normal")
    ultima_ts = _parse_ts(storage.obtener_config(f"alerta:incendio:ultima:{chat_id}", ""))

    # Se reusa la máquina de estados del aire tratando "hay fuego" como valor≥umbral.
    accion, nuevo_estado, nueva_ts = decidir(
        1.0 if hay_fuego else 0.0, 1.0, estado, ultima_ts, ahora,
    )

    enviado = True
    if accion == "alerta":
        enviado = enviar(mensaje, chat_id)
    elif accion == "recordatorio":
        enviado = enviar("🔁 *Recordatorio — el foco sigue activo*\n\n" + mensaje, chat_id)
    # "normalizado" → foco despejado: reset silencioso, sin mensaje.

    if enviado and accion != "nada":
        storage.guardar_config(f"alerta:incendio:estado:{chat_id}", nuevo_estado)
        storage.guardar_config(
            f"alerta:incendio:ultima:{chat_id}", nueva_ts.isoformat() if nueva_ts else "",
        )
        if accion in ("alerta", "recordatorio") and focos:
            mas_cerca = min(f.distancia_km for f in focos if f.es_significativo)
            _registrar_evento_alerta(
                chat_id,
                "incendio",
                accion,
                lugar_id,
                f"Foco de calor a {mas_cerca:.1f} km",
                ahora,
            )

    logger.info(
        "Alertas incendio (%s): fuego=%s estado=%s -> %s (envío=%s)",
        lugar_id, hay_fuego, estado, accion, "ok" if enviado else "falló",
    )
    return accion


def revisar_recordatorio_activacion(
    *,
    enviar=enviar_telegram,
    ahora: datetime | None = None,
    dias_sin_alerta: int = DIAS_ANTES_RECORDATORIO_SOFT,
) -> int:
    """
    Un mensaje por chat: ciudad elegida, sin alertas enviadas aún, aire cargado.
    """
    ahora = ahora or datetime.now(timezone.utc)
    enviados = 0
    from telegram_handlers import alertas_silenciadas  # noqa: PLC0415

    for chat_id in chats_con_ciudad_configurada():
        if storage.obtener_config(f"recordatorio:soft:{chat_id}") == "1":
            continue
        if alertas_silenciadas(chat_id, ahora):
            continue

        try:
            crudo = storage.obtener_config(f"alerta:historial:{chat_id}", "[]")
            eventos = json.loads(crudo) if crudo else []
            if isinstance(eventos, list) and eventos:
                continue
        except (ValueError, TypeError):
            pass

        activado = _parse_ts(storage.obtener_config(f"onboarding:ts:{chat_id}", ""))
        if activado is not None:
            if (ahora - activado).total_seconds() < dias_sin_alerta * 86400:
                continue

        lugar_id = lugar_para_chat(chat_id)
        lectura = storage.ultimo_valor(FUENTE_AIRE, lugar_id, METRICA_AIRE)
        if lectura is None:
            continue

        antiguedad_min = (ahora - lectura.ts).total_seconds() / 60
        if antiguedad_min > MAX_ANTIGUEDAD_ALERTA_MIN:
            continue

        umbral = _umbral(chat_id)
        if lectura.valor < umbral:
            continue

        nombre = _nombre_lugar(lugar_id).split(",")[0]
        mensaje = (
            f"💬 *{nombre}* — el aire está por encima de tu umbral "
            f"({lectura.valor:.1f} µg/m³).\n\n"
            "Cuando el PM2.5 supere tu umbral te avisamos automáticamente. "
            "Ajustá el valor con `/umbral`.\n"
            "Resumen diario: `/hoy`"
        )
        if enviar(mensaje, chat_id):
            storage.guardar_config(f"recordatorio:soft:{chat_id}", "1")
            enviados += 1

    if enviados:
        logger.info("Recordatorios soft enviados: %d", enviados)
    return enviados


def revisar_alertas_todos_los_chats(
    *,
    enviar=enviar_telegram,
    ahora: datetime | None = None,
) -> None:
    """Evalúa aire e incendios para cada chat con ciudad (o el chat por defecto)."""
    chats = chats_con_ciudad_configurada()
    if not chats:
        revisar_y_notificar(enviar=enviar, ahora=ahora)
        revisar_y_notificar_incendio(enviar=enviar, ahora=ahora)
        return

    for chat_id in chats:
        lugar_id = lugar_para_chat(chat_id)
        revisar_y_notificar(lugar_id, chat_id, enviar=enviar, ahora=ahora)
        revisar_y_notificar_incendio(lugar_id, chat_id, enviar=enviar, ahora=ahora)


def revisar_digest_semanal(
    *,
    enviar=enviar_telegram,
    ahora: datetime | None = None,
) -> int:
    """
    Domingo 12–18 UTC: un digest por chat con ciudad (si no está en silencio).
    Idempotente por semana ISO (`digest:semana:{chat_id}`).
    """
    ahora = ahora or datetime.now(timezone.utc)
    if ahora.weekday() != 6 or not (12 <= ahora.hour < 18):
        return 0

    from telegram_handlers import (  # noqa: PLC0415
        alertas_silenciadas,
        texto_digest_semanal,
    )

    semana_clave = ahora.strftime("%G-W%V")
    enviados = 0
    for chat_id in chats_con_ciudad_configurada():
        if alertas_silenciadas(chat_id, ahora):
            continue
        if storage.obtener_config(f"digest:semana:{chat_id}") == semana_clave:
            continue
        lugar_id = lugar_para_chat(chat_id)
        texto = texto_digest_semanal(lugar_id, chat_id)
        if enviar(texto, chat_id):
            storage.guardar_config(f"digest:semana:{chat_id}", semana_clave)
            enviados += 1

    if enviados:
        logger.info("Digests semanales enviados: %d (semana %s)", enviados, semana_clave)
    return enviados

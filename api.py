"""
api.py — API REST con FastAPI para proveer datos al frontend React.

Las series temporales no se listan aquí: se leen de `sources/registry.py`.
Agregar una fuente que quepa en `Lectura` no requiere tocar este archivo.

Sí viven aquí los caminos que no son una serie del registro: el webhook de
Telegram, el clima en vivo (METAR), el mapa de incendios, el predictor, el
quiz, la huella y el ICA. Esos no se agregan con una línea en el registro.
"""
from __future__ import annotations

import csv
import hashlib
import hmac
import io
import logging
import os
import re
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Literal

from fastapi import FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

import huella as huella_mod
import ica as ica_mod
import metricas as metricas_mod
import quiz as quiz_mod
import risk
import storage
import telegram_handlers
from config import cfg
from locations import COLOMBIA, DEFAULT_LUGAR, LUGARES, lugar_mas_cercano
from sources import firms, metar, openmeteo_clima
from sources.base import Lectura
from sources.registry import FUENTES, lugar_efectivo, por_id

# Rate limiter: clave por IP. Se aplica a los endpoints costosos
# (/api/riesgo entrena un modelo ML; /api/incendios llama a NASA FIRMS).
# config_filename="" evita que slowapi/Starlette intente reabrir .env por su cuenta
# (config.py ya lo cargó en os.environ y controla errores de lectura).
limiter = Limiter(key_func=get_remote_address, config_filename="")

# httpx (que usa la librería de Telegram) loguea la URL con el token; silenciarlo.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

logger = logging.getLogger("api")


# ── Bot de Telegram por webhook ───────────────────────────────────────────────
# En Render, Telegram hace POST a este servicio en vez de que el bot haga polling
# (que necesitaría un proceso 24/7 aparte). Se activa solo si hay una URL pública
# (RENDER_EXTERNAL_URL la define Render); en local no se toca (ahí corre bot.py).

def _webhook_base() -> str | None:
    return os.environ.get("WEBHOOK_URL") or os.environ.get("RENDER_EXTERNAL_URL")


def _webhook_secret() -> str:
    """
    Secreto del webhook. Si existe TELEGRAM_WEBHOOK_SECRET válido, ese es
    independiente del token. Si no, se deriva con SHA-256 del token para no
    exigir una variable extra en un despliegue que ya funciona.
    """
    explicito = os.environ.get("TELEGRAM_WEBHOOK_SECRET", "").strip()
    if explicito and re.fullmatch(r"[A-Za-z0-9_-]{1,256}", explicito):
        return explicito
    if explicito:
        # No usamos el valor inválido: Telegram lo rechazaría o quedaría
        # desfasado respecto a set_webhook. Mejor derivar y avisar en alto.
        logger.error(
            "TELEGRAM_WEBHOOK_SECRET tiene caracteres inválidos "
            "(solo A-Za-z0-9_- , máx 256). Se ignora y se usa el derivado "
            "del token — revisa el secreto configurado en BotFather/Render."
        )
    return hashlib.sha256(cfg.TELEGRAM_BOT_TOKEN.encode()).hexdigest()


# Username público del bot (sin token). Lo resuelve el lifespan; el dashboard
# lo usa para el CTA "Abrir en Telegram".
_BOT_PUBLICO: dict[str, object] = {
    "disponible": False,
    "username": None,
    "url": None,
}


def _resolver_bot_publico() -> None:
    """Rellena `_BOT_PUBLICO` con el @username (env o getMe). Nunca expone el token."""
    global _BOT_PUBLICO
    explicito = os.environ.get("TELEGRAM_BOT_USERNAME", "").strip().lstrip("@")
    if explicito and re.fullmatch(r"[A-Za-z0-9_]{5,32}", explicito):
        _BOT_PUBLICO = {
            "disponible": True,
            "username": explicito,
            "url": f"https://t.me/{explicito}",
        }
        return

    token = cfg.TELEGRAM_BOT_TOKEN
    if not token or token == "test-token":
        return
    try:
        import requests  # noqa: PLC0415

        resp = requests.get(
            f"https://api.telegram.org/bot{token}/getMe", timeout=8,
        )
        resp.raise_for_status()
        username = (resp.json().get("result") or {}).get("username") or ""
        username = str(username).lstrip("@")
        if username:
            _BOT_PUBLICO = {
                "disponible": True,
                "username": username,
                "url": f"https://t.me/{username}",
            }
            logger.info("Bot público: @%s", username)
    except Exception as exc:  # noqa: BLE001 — el CTA es opcional
        logger.warning("No se pudo resolver el username del bot: %s", exc)


@asynccontextmanager
async def lifespan(app: FastAPI):
    import asyncio
    from concurrent.futures import ThreadPoolExecutor
    from telegram import Update
    from telegram.ext import Application

    app.state.tg = None
    base = _webhook_base()
    if base and cfg.TELEGRAM_BOT_TOKEN:
        try:
            tg = Application.builder().token(cfg.TELEGRAM_BOT_TOKEN).updater(None).build()
            telegram_handlers.registrar(tg)
            await tg.initialize()
            await tg.start()
            url = f"{base.rstrip('/')}/telegram/webhook"
            await tg.bot.set_webhook(
                url=url, secret_token=_webhook_secret(),
                allowed_updates=Update.ALL_TYPES,
            )
            app.state.tg = tg
            await telegram_handlers.configurar_menu_comandos(tg)
            logger.info("Webhook de Telegram configurado en %s", url)
        except Exception as exc:  # noqa: BLE001 — un fallo del bot no debe tumbar la API
            logger.warning("No se pudo configurar el webhook de Telegram: %s", exc)

    # Username para el CTA del dashboard (no bloquea el arranque si falla).
    loop = asyncio.get_event_loop()
    await loop.run_in_executor(None, _resolver_bot_publico)

    # Precalentar el modelo ML en background: el primer request a /api/riesgo
    # entrena sobre ~35.000 filas (1-2 s). Si Render acaba de despertar de un
    # cold start (~30 s), el usuario esperaría 32 s en total. Iniciarlo aquí
    # solapa el entrenamiento con el tiempo de arranque del servidor.
    executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ml-warmup")
    def _precalentar():
        try:
            risk.evaluar_riesgo(DEFAULT_LUGAR)
            logger.info("Modelo ML precalentado correctamente")
        except Exception as exc:  # noqa: BLE001 — no debe tumbar el arranque
            logger.debug("Precalentamiento ML omitido: %s", exc)
    loop.run_in_executor(executor, _precalentar)

    yield

    executor.shutdown(wait=False)
    if app.state.tg is not None:
        # No se borra el webhook: así Telegram sigue despertando el servicio dormido.
        await app.state.tg.stop()
        await app.state.tg.shutdown()
    storage.cerrar_pools()


app = FastAPI(title="ClimaBot API", lifespan=lifespan)

# Rate limiting: registrar el handler de 429 y el estado del limiter en la app.
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# Dashboard (Vercel) y API (Render) viven en dominios distintos → hace falta CORS.
# credentials=False porque la app no usa cookies (y con credenciales el "*" sería
# inválido). Por defecto solo se permite el dashboard de producción; en local el
# proxy de Vite sirve el front desde el mismo origen, así que no necesita CORS.
# Para otro dominio (preview de Vercel, etc.) se define CORS_ORIGINS separado por
# comas, o CORS_ORIGINS="*" para abrir del todo.
_DEFAULT_ORIGENES = "https://clima-plataforma.vercel.app"
_origenes = os.environ.get("CORS_ORIGINS", _DEFAULT_ORIGENES).split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in _origenes],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

storage.inicializar_bd()


@app.get("/api/health")
def health_check():
    """
    Health check sin I/O: confirma que el servidor está vivo sin tocar la BD.
    Lo usa keepwarm.yml en vez de /api/lugares, que abría una conexión SQLite.
    """
    return {"status": "ok"}


@app.get("/api/bot")
def info_bot():
    """
    Link público del bot de Telegram (solo username, nunca el token).
    El dashboard lo usa en el CTA de la portada.
    """
    return dict(_BOT_PUBLICO)


class MetricEventBody(BaseModel):
    evento: Literal[
        "cta_click",
        "share",
        "telegram_start",
        "telegram_start_deeplink",
    ]


def _metrics_admin_token() -> str:
    return os.environ.get("METRICS_ADMIN_TOKEN", "").strip()


@app.post("/api/metrics/event")
@limiter.limit("60/minute")
def registrar_evento_metrica(request: Request, body: MetricEventBody):
    """Incrementa un contador de embudo (sin datos personales)."""
    if body.evento not in metricas_mod.EVENTOS_VALIDOS:
        raise HTTPException(status_code=422, detail="Evento no válido")
    metricas_mod.registrar(body.evento)
    return {"ok": True}


@app.get("/api/metrics/summary")
def resumen_metricas_api(
    x_metrics_token: str = Header(default="", alias="X-Metrics-Token"),
):
    """Resumen agregado del embudo. Requiere METRICS_ADMIN_TOKEN en el header."""
    esperado = _metrics_admin_token()
    if not esperado or not hmac.compare_digest(x_metrics_token, esperado):
        raise HTTPException(status_code=403, detail="Token de métricas inválido")
    raw = metricas_mod.resumen()
    cta = raw.get("cta_click", 0)
    starts = raw.get("telegram_start", 0) + raw.get("telegram_start_deeplink", 0)
    return {
        **raw,
        "starts_total": starts,
        "tasa_start_sobre_cta": round(100 * starts / cta, 1) if cta else None,
    }


@app.post("/telegram/webhook")
async def telegram_webhook(
    request: Request,
    x_telegram_bot_api_secret_token: str = Header(default=""),
):
    """
    Recibe los updates que Telegram envía por webhook (solo en Render).

    El header secreto lo comprueba primero: descarta POST falsos sin tocar el bot.
    """
    # compare_digest: comparación en tiempo constante, sin fuga por timing.
    if not hmac.compare_digest(x_telegram_bot_api_secret_token, _webhook_secret()):
        raise HTTPException(status_code=403, detail="Token de webhook inválido")

    tg = getattr(app.state, "tg", None)
    if tg is None:
        raise HTTPException(status_code=503, detail="Bot no inicializado")

    from telegram import Update

    update = Update.de_json(await request.json(), tg.bot)
    await tg.process_update(update)
    return {"ok": True}


class LecturaSchema(BaseModel):
    valor: float
    unidad: str
    metrica: str
    fuente: str
    procedencia: str
    lugar_id: str
    estacion_nombre: str
    ts: str
    # Campos derivados: el frontend no debe recalcular la antigüedad por su cuenta.
    antiguedad_min: int
    antiguedad_texto: str
    etiqueta_procedencia: str
    es_reciente: bool
    # Solo en PM2.5. None en el resto de métricas: el ICA no aplica.
    ica: dict | None = None


def _serializar(lectura: Lectura) -> LecturaSchema:
    """Convierte una Lectura del dominio al schema que consume el frontend."""
    return LecturaSchema(
        valor=lectura.valor,
        unidad=lectura.unidad,
        metrica=lectura.metrica,
        fuente=lectura.fuente,
        procedencia=lectura.procedencia,
        lugar_id=lectura.lugar_id,
        estacion_nombre=lectura.estacion_nombre,
        ts=lectura.ts.isoformat(),
        antiguedad_min=lectura.antiguedad_min,
        antiguedad_texto=lectura.antiguedad_texto(),
        etiqueta_procedencia=lectura.etiqueta_procedencia(),
        es_reciente=lectura.es_reciente(),
    )


def _validar_lugar(lugar_id: str) -> None:
    if lugar_id not in LUGARES:
        raise HTTPException(
            status_code=404,
            detail=f"Lugar '{lugar_id}' no encontrado. Disponibles: {list(LUGARES)}",
        )


@app.get("/api/lugares")
def listar_lugares():
    """
    Lugares disponibles. El frontend usa esto en vez de hardcodear el id —
    hardcodearlo fue justo lo que rompió el dashboard antes (pedía 'CO-SMR').
    """
    return {
        "default": DEFAULT_LUGAR,
        "lugares": [
            {"id": lid, "nombre": datos.get("nombre", lid), "lat": datos["lat"], "lon": datos["lon"]}
            for lid, datos in LUGARES.items()
        ],
    }


@app.get("/api/lugares/cercano")
def lugar_cercano(
    lat: float = Query(..., ge=-90, le=90),
    lon: float = Query(..., ge=-180, le=180),
):
    """Capital monitoreada más cercana a un punto GPS."""
    cid, km = lugar_mas_cercano(lat, lon)
    datos = LUGARES[cid]
    return {
        "id": cid,
        "nombre": datos["nombre"],
        "lat": datos["lat"],
        "lon": datos["lon"],
        "distancia_km": km,
    }


@app.get("/api/fuentes")
def listar_fuentes():
    """Fuentes registradas y qué métrica produce cada una."""
    return [
        {"id": f.id, "etiqueta": f.etiqueta, "metrica": f.metrica}
        for f in FUENTES
    ]


def _ica_aire(lugar_id: str) -> dict | None:
    """ICA de las últimas lecturas horarias. None si todavía no hay aire guardado."""
    lecturas = storage.historial("openmeteo-aire", lugar_id, "pm25", 24)
    if not lecturas:
        return None
    return ica_mod.resumen_pm25([lectura.valor for lectura in lecturas])


@app.get("/api/clima/actual")
def obtener_clima_actual(lugar_id: str = DEFAULT_LUGAR) -> dict[str, LecturaSchema | None]:
    """
    Último valor conocido de cada fuente registrada, con su antigüedad.
    Las claves son los ids de fuente (ver /api/fuentes).
    """
    _validar_lugar(lugar_id)

    resultado: dict[str, LecturaSchema | None] = {}
    for fuente in FUENTES:
        # Las fuentes nacionales (XM) se guardan una sola vez, no por ciudad.
        efectivo = lugar_efectivo(fuente.id, lugar_id)
        lectura = storage.ultimo_valor(fuente.id, efectivo, fuente.metrica)
        schema = _serializar(lectura) if lectura else None
        if schema is not None and fuente.id == "openmeteo-aire":
            schema = schema.model_copy(update={"ica": _ica_aire(lugar_id)})
        resultado[fuente.id] = schema

    return resultado


@app.get("/api/clima/historial", response_model=list[LecturaSchema])
def obtener_historial(
    fuente: str,
    lugar_id: str = DEFAULT_LUGAR,
    metrica: str | None = None,
    # Acotado a propósito: SQLite interpreta un LIMIT negativo como "sin
    # límite", así que `limite=-1` volcaba las ~17.000 filas del historial en
    # una sola respuesta.
    limite: int = Query(default=24, ge=1, le=5000),
):
    """
    Historial para las gráficas. `metrica` es opcional: si se omite se usa la
    métrica declarada por la fuente en el registro.
    """
    _validar_lugar(lugar_id)

    registrada = por_id(fuente)
    if metrica is None:
        if registrada is None:
            raise HTTPException(
                status_code=400,
                detail=f"Fuente '{fuente}' no registrada; especifica 'metrica' explícitamente.",
            )
        metrica = registrada.metrica

    efectivo = lugar_efectivo(fuente, lugar_id)
    return [_serializar(h) for h in storage.historial(fuente, efectivo, metrica, limite)]


@app.get("/api/clima/ahora")
def obtener_clima_ahora(
    lugar_id: str = DEFAULT_LUGAR,
    lat: float | None = None,
    lon: float | None = None,
):
    """
    Condiciones meteorológicas actuales en vivo (para la pestaña de clima en
    tiempo real). A diferencia de /api/clima/actual (que lee de storage), esto
    consulta Open-Meteo en el momento. Nunca devuelve 500: si falla, responde
    `disponible: false` con el motivo.

    Si llegan `lat`/`lon` (geolocalización del navegador), se consulta ese punto
    exacto. Si Open-Meteo falla, se usa el respaldo de la capital más cercana.
    """
    cercano_id: str | None = None
    cercano_km: float | None = None

    if lat is not None and lon is not None:
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise HTTPException(status_code=400, detail="Coordenadas fuera de rango")
        lugar = {"lat": lat, "lon": lon, "nombre": "Tu ubicación", "_id": "gps"}
        etiqueta = "Tu ubicación"
        lugar_resp = "gps"
        cercano_id, cercano_km = lugar_mas_cercano(lat, lon)
    else:
        _validar_lugar(lugar_id)
        lugar = LUGARES[lugar_id].copy()
        lugar["_id"] = lugar_id
        etiqueta = lugar["nombre"]
        lugar_resp = lugar_id

    # Cascada, del dato más real al más estimado:
    #   1. Estación METAR del aeropuerto — medición física, si representa a la ciudad.
    #   2. Open-Meteo (que a su vez cae a MET Norway) — modelo en el punto exacto.
    #   3. Último dato del collector — real pero viejo, y se marca como tal.
    # Un punto GPS arbitrario no tiene estación asignada, así que arranca en el 2.
    try:
        datos = metar.condiciones_actuales(lugar)
    except metar.MetarNoDisponible:
        try:
            datos = openmeteo_clima.condiciones_actuales(lugar)
        except openmeteo_clima.ClimaActualError as exc:
            # Ciudad monitoreada: caché del collector. GPS: caché de la capital cercana.
            respaldo_id = lugar_id if lat is None else (cercano_id or DEFAULT_LUGAR)
            respaldo = _clima_de_respaldo(respaldo_id)
            if respaldo is not None:
                extra = {
                    "disponible": True,
                    "lugar_id": lugar_resp,
                    "etiqueta": etiqueta,
                    "cacheado": True,
                    **respaldo,
                }
                if lat is not None and cercano_id:
                    extra["lugar_cercano_id"] = cercano_id
                    extra["lugar_cercano_km"] = cercano_km
                    extra["lugar_cercano_nombre"] = LUGARES[cercano_id]["nombre"]
                return extra
            return {"disponible": False, "mensaje": str(exc)}

    out = {"disponible": True, "lugar_id": lugar_resp, "etiqueta": etiqueta, **datos}
    if lat is not None and cercano_id:
        out["lugar_cercano_id"] = cercano_id
        out["lugar_cercano_km"] = cercano_km
        out["lugar_cercano_nombre"] = LUGARES[cercano_id]["nombre"]
    return out


def _clima_de_respaldo(lugar_id: str) -> dict | None:
    """Último temp+humedad guardados por el collector, o None si no hay."""
    temp = storage.ultimo_valor("openmeteo-clima", lugar_id, "temperatura")
    if temp is None:
        return None
    hum = storage.ultimo_valor("openmeteo-clima", lugar_id, "humedad")
    return {
        "ts": temp.ts.strftime("%Y-%m-%dT%H:%M"),
        "temperatura": temp.valor,
        "humedad": hum.valor if hum is not None else None,
        "antiguedad_min": temp.antiguedad_min,
    }


@app.get("/api/estado/fuentes")
def estado_fuentes(lugar_id: str = DEFAULT_LUGAR):
    """
    Semáforo de salud por fuente (verde/amarillo/rojo).

    Los umbrales vienen del registro, no son globales: XM publica con días de
    rezago por diseño, así que exigirle 2 h lo pintaría rojo permanentemente.
    """
    _validar_lugar(lugar_id)

    ahora = datetime.now(timezone.utc)
    estados = {}

    for fuente in FUENTES:
        if fuente.requiere_clave and not fuente.clave_configurada():
            estados[fuente.id] = {
                "estado": "gris",
                "etiqueta": fuente.etiqueta,
                "detalle": "sin API key",
            }
            continue

        ultima = storage.ultimo_valor(fuente.id, lugar_efectivo(fuente.id, lugar_id), fuente.metrica)
        if ultima is None:
            estado, detalle = "rojo", "sin datos"
        else:
            edad_min = (ahora - ultima.ts).total_seconds() / 60
            if edad_min < fuente.frescura_ok_min:
                estado = "verde"
            elif edad_min < fuente.frescura_alerta_min:
                estado = "amarillo"
            else:
                estado = "rojo"
            detalle = ultima.antiguedad_texto()

        estados[fuente.id] = {
            "estado": estado,
            "etiqueta": fuente.etiqueta,
            "detalle": detalle,
        }

    return estados


@app.get("/api/incendios")
@limiter.limit("20/minute")
def obtener_incendios(
    request: Request,
    lugar_id: str = DEFAULT_LUGAR,
    dias: int = Query(default=2, ge=1, le=10),
    nacional: bool = False,
):
    """
    Focos de calor para el mapa (Fase 3).

    A diferencia del resto de endpoints, este consulta FIRMS en vivo: el mapa
    necesita las coordenadas de cada foco, y `storage` solo guarda el conteo.

    Nunca devuelve error al frontend: si falta la clave o FIRMS está caído,
    responde con `disponible: false` y el motivo, para que el mapa muestre un
    mensaje claro en vez de romperse.
    """
    # Vista nacional: cubre todo el país (como IDEAM). Si no, el bbox de la ciudad.
    if nacional:
        lugar = COLOMBIA.copy()
        lugar["_id"] = "colombia"
    else:
        _validar_lugar(lugar_id)
        lugar = LUGARES[lugar_id].copy()
        lugar["_id"] = lugar_id

    dias_efectivos = dias
    try:
        focos = firms.obtener_focos(lugar, dias=dias)
    except (firms.FirmsSinClave, firms.FirmsSinDatos) as exc:
        try:
            focos = firms.obtener_focos_feed_abierto(lugar, dias=dias)
            # El CSV abierto solo tiene ventanas 1 / 2 / 7 días.
            dias_efectivos = 1 if dias <= 1 else (2 if dias <= 2 else 7)
        except Exception:
            if isinstance(exc, firms.FirmsSinClave):
                return {
                    "disponible": False,
                    "motivo": "sin_clave",
                    "mensaje": str(exc),
                    "focos": [],
                    "centro": {"lat": lugar["lat"], "lon": lugar["lon"]},
                }
            return {
                "disponible": False,
                "motivo": "fuente_caida",
                "mensaje": str(exc),
                "focos": [],
                "centro": {"lat": lugar["lat"], "lon": lugar["lon"]},
            }

    return {
        "disponible": True,
        "motivo": None,
        "mensaje": None,
        "centro": {"lat": lugar["lat"], "lon": lugar["lon"]},
        "bbox": lugar["bbox"],
        "dias": dias_efectivos,
        "focos": [
            {
                "lat": f.lat,
                "lon": f.lon,
                "frp": f.frp,
                "confianza": f.confianza,
                "ts": f.ts.isoformat(),
                "satelite": f.satelite,
                "dia_noche": f.dia_noche,
                "distancia_km": f.distancia_km,
            }
            for f in focos
        ],
    }


# ── Fase 4: predictor de riesgo ──────────────────────────────────────────────

@app.get("/api/riesgo")
@limiter.limit("10/minute")
def obtener_riesgo(request: Request, lugar_id: str = DEFAULT_LUGAR):
    """
    Estimación experimental de riesgo de calor extremo.

    El modelo se entrena al vuelo con el historial guardado. Con ~700 muestras
    tarda menos de un segundo, así que no vale la pena persistirlo todavía.

    Nunca devuelve 500: si falta historial responde `disponible: false` con
    instrucciones, igual que el endpoint de incendios.
    """
    _validar_lugar(lugar_id)

    try:
        prediccion, metricas = risk.evaluar_riesgo(lugar_id)
    except risk.DatosInsuficientes as exc:
        return {
            "disponible": False,
            "motivo": getattr(exc, "motivo", "sin_historial"),
            "mensaje": str(exc),
            "etiqueta": "Estimación experimental — no es una alerta oficial",
        }

    return {
        "disponible": True,
        "etiqueta": prediccion.etiqueta,
        "probabilidad": prediccion.probabilidad,
        "nivel": prediccion.nivel,
        "mensaje": prediccion.mensaje,
        "fecha_objetivo": prediccion.fecha_objetivo.date().isoformat(),
        "ic_max_hoy": prediccion.ic_max_hoy,
        "umbral_ic": prediccion.umbral_ic,
        "modelo": {
            "es_util": metricas.es_util,
            "exactitud": metricas.exactitud,
            "precision": metricas.precision,
            "recall": metricas.recall,
            "f1": metricas.f1,
            "tasa_base": metricas.tasa_base,
            "mejora_sobre_base": metricas.mejora_sobre_base,
            # La referencia que decide si el modelo aporta: "mañana será como hoy".
            "exactitud_persistencia": metricas.exactitud_persistencia,
            "recall_persistencia": metricas.recall_persistencia,
            "f1_persistencia": metricas.f1_persistencia,
            "n_entrenamiento": metricas.n_entrenamiento,
            "n_prueba": metricas.n_prueba,
            "importancias": metricas.importancias,
        },
    }



# ── Quiz educativo ────────────────────────────────────────────────────────────

@app.get("/api/quiz")
def obtener_preguntas_quiz():
    """
    Devuelve las 10 preguntas del quiz sin la respuesta correcta.
    Stateless: no requiere BD ni sesión.
    """
    return {"preguntas": quiz_mod.obtener_preguntas()}


class RespuestasQuiz(BaseModel):
    respuestas: dict[int, str]   # {pregunta_id: opcion_id}


@app.post("/api/quiz/resultado")
def evaluar_quiz(body: RespuestasQuiz):
    """
    Evalúa las respuestas enviadas por el usuario y devuelve:
    puntaje, nivel, insignia, detalle por pregunta (con explicación).
    """
    return quiz_mod.evaluar_respuestas(body.respuestas)


# ── Calculadora de huella de carbono ─────────────────────────────────────────

class EntradaHuellaAPI(BaseModel):
    km_auto_gasolina: float = Field(default=0.0, ge=0.0, le=1_000_000.0)
    km_auto_diesel: float = Field(default=0.0, ge=0.0, le=1_000_000.0)
    km_auto_hibrido: float = Field(default=0.0, ge=0.0, le=1_000_000.0)
    km_auto_electrico: float = Field(default=0.0, ge=0.0, le=1_000_000.0)
    km_moto: float = Field(default=0.0, ge=0.0, le=1_000_000.0)
    km_bus: float = Field(default=0.0, ge=0.0, le=1_000_000.0)
    km_metro_mio: float = Field(default=0.0, ge=0.0, le=1_000_000.0)
    km_vuelos_cortos: float = Field(default=0.0, ge=0.0, le=1_000_000.0)
    km_vuelos_largos: float = Field(default=0.0, ge=0.0, le=1_000_000.0)
    kwh_electricidad_mes: float = Field(default=0.0, ge=0.0, le=1_000_000.0)
    personas_hogar: int = Field(default=1, ge=1, le=50)
    m3_gas_mes: float = Field(default=0.0, ge=0.0, le=1_000_000.0)
    tipo_dieta: Literal[
        "carnivor_alto",
        "carnivor_medio",
        "carnivor_bajo",
        "pescatariano",
        "vegetariano",
        "vegano",
    ] = "carnivor_medio"
    nivel_consumo: Literal["bajo", "medio", "alto"] = "medio"


@app.post("/api/huella")
def calcular_huella(body: EntradaHuellaAPI):
    """
    Calcula la huella de carbono personal en tCO₂eq/año.
    Los factores de emisión están documentados en huella.py con sus fuentes.
    """
    entrada = huella_mod.EntradaHuella(**body.model_dump())
    return huella_mod.calcular_huella(entrada)


# ── Export CSV (historial) ────────────────────────────────────────────────────


@app.get("/api/clima/historial/csv")
@limiter.limit("30/minute")
def descargar_historial_csv(
    request: Request,
    fuente: str,
    lugar_id: str = DEFAULT_LUGAR,
    limite: int = Query(default=168, ge=1, le=720),  # default 7 días
):
    """
    Descarga el historial de una fuente como archivo CSV.
    Límite máximo 720 lecturas (~30 días a lecturas horarias).
    """
    _validar_lugar(lugar_id)
    fuente_reg = por_id(fuente)
    if fuente_reg is None:
        raise HTTPException(status_code=404, detail=f"Fuente '{fuente}' no encontrada")

    lugar_efectivo_id = lugar_efectivo(fuente, lugar_id)
    registros = storage.historial(
        fuente, lugar_efectivo_id, fuente_reg.metrica, limite=limite
    )

    def generar():
        buffer = io.StringIO()
        buffer.write("\ufeff")  # BOM UTF-8 para que Excel muestre µg/m³ y CO₂ bien
        writer = csv.writer(buffer)
        writer.writerow(["timestamp", "valor", "unidad", "metrica", "fuente", "lugar_id", "procedencia"])
        for r in registros:
            writer.writerow([
                r.ts.isoformat() if hasattr(r.ts, "isoformat") else r.ts,
                r.valor,
                r.unidad,
                r.metrica,
                r.fuente,
                r.lugar_id,
                getattr(r, "procedencia", ""),
            ])
        buffer.seek(0)
        yield buffer.read()

    nombre = f"clima_{fuente}_{lugar_efectivo_id}_{datetime.now(timezone.utc).strftime('%Y%m%d')}.csv"
    return StreamingResponse(
        generar(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename={nombre}"},
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("api:app", host="0.0.0.0", port=8000, reload=True)

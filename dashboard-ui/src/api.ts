/**
 * api.ts — Única capa de acceso al backend.
 *
 * El lugar por defecto se PIDE al backend (/api/lugares) en vez de hardcodearlo.
 * Hardcodear el id fue lo que rompió el dashboard antes: el frontend pedía
 * "CO-SMR" y "CO", pero el único id real es "santa-marta", así que cada request
 * devolvía 404 y las tarjetas quedaban en "--".
 */

export interface Lectura {
  valor: number;
  unidad: string;
  metrica: string;
  fuente: string;
  procedencia: string;
  lugar_id: string;
  estacion_nombre: string;
  ts: string;
  antiguedad_min: number;
  antiguedad_texto: string;
  etiqueta_procedencia: string;
  es_reciente: boolean;
  /** Solo en PM2.5. La norma colombiana usa promedio de 24 h. */
  ica?: IcaPm25 | null;
}

export interface IcaPm25 {
  valor: number;
  categoria: string;
  clave: string;
  semaforo: string;
  concentracion_pm25: number;
  poblacion_general: string;
  grupos_sensibles: string;
  tips: string[];
  n_lecturas: number;
  base: 'promedio_24h' | 'muestra_parcial';
  nota: string;
}

export type EstadoSemaforo = 'verde' | 'amarillo' | 'rojo' | 'gris';

export interface EstadoFuente {
  estado: EstadoSemaforo;
  etiqueta: string;
  detalle: string;
}

export interface Lugar {
  id: string;
  nombre: string;
  lat: number;
  lon: number;
}

/** Lecturas actuales, indexadas por id de fuente (ej. "openmeteo-aire"). */
export type LecturasActuales = Record<string, Lectura | null>;

// URL base de la API. Vacía en desarrollo → rutas relativas /api/... que el proxy
// de Vite reenvía al backend local. En Vercel se define VITE_API_URL con la URL
// del backend en Render.
const BASE = import.meta.env.VITE_API_URL ?? '';

/** Timeout de red: aborta la petición si el servidor no responde en 25 s.
 *  Los cold starts de Render duran ~30 s, así que 25 s permite que useFetch
 *  muestre el aviso "Reactivando el servidor" antes de que el SO mate la conexión.
 */
const TIMEOUT_MS = 25_000;

async function requestJSON<T>(url: string, init?: RequestInit): Promise<T> {
  if (!navigator.onLine) {
    throw new Error('Sin conexión a internet');
  }
  
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), TIMEOUT_MS);
  try {
    const res = await fetch(BASE + url, { ...init, signal: controller.signal });
    if (!res.ok) {
      throw new Error(`${url} respondió ${res.status}`);
    }
    return res.json() as Promise<T>;
  } finally {
    clearTimeout(timer);
  }
}

function getJSON<T>(url: string): Promise<T> {
  return requestJSON<T>(url);
}

function postJSON<T>(url: string, body: unknown): Promise<T> {
  return requestJSON<T>(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
}

export function fetchLugares() {
  return getJSON<{ default: string; lugares: Lugar[] }>('/api/lugares');
}

export interface LugarCercano extends Lugar {
  distancia_km: number;
}

/** Capital monitoreada más cercana a un punto GPS. */
export function fetchLugarCercano(lat: number, lon: number) {
  return getJSON<LugarCercano>(
    `/api/lugares/cercano?lat=${encodeURIComponent(String(lat))}&lon=${encodeURIComponent(String(lon))}`,
  );
}

export function fetchActual(lugarId: string) {
  return getJSON<LecturasActuales>(
    `/api/clima/actual?lugar_id=${encodeURIComponent(lugarId)}`,
  );
}

export function fetchEstadoFuentes(lugarId: string) {
  return getJSON<Record<string, EstadoFuente>>(
    `/api/estado/fuentes?lugar_id=${encodeURIComponent(lugarId)}`,
  );
}

export function fetchHistorial(fuente: string, lugarId: string, limite = 24) {
  return getJSON<Lectura[]>(
    `/api/clima/historial?fuente=${encodeURIComponent(fuente)}` +
      `&lugar_id=${encodeURIComponent(lugarId)}&limite=${limite}`,
  );
}

/** Un foco de calor detectado por satélite (NASA FIRMS). */
export interface Foco {
  lat: number;
  lon: number;
  /** Potencia radiativa en megavatios: proxy de intensidad. */
  frp: number;
  confianza: 'baja' | 'nominal' | 'alta';
  ts: string;
  satelite: string;
  dia_noche: string;
  distancia_km: number;
}

export interface RespuestaIncendios {
  disponible: boolean;
  motivo: 'sin_clave' | 'fuente_caida' | null;
  mensaje: string | null;
  centro: { lat: number; lon: number };
  bbox?: [number, number, number, number];
  dias?: number;
  focos: Foco[];
}

export function fetchIncendios(lugarId: string, dias = 2, nacional = false) {
  const q = nacional
    ? `nacional=true&dias=${dias}`
    : `lugar_id=${encodeURIComponent(lugarId)}&dias=${dias}`;
  return getJSON<RespuestaIncendios>(`/api/incendios?${q}`);
}

export interface ClimaActual {
  disponible: boolean;
  mensaje?: string;
  etiqueta?: string;
  lugar_id?: string;
  /** true = dato del collector (respaldo), no en vivo; trae menos campos. */
  cacheado?: boolean;
  antiguedad_min?: number;
  /** Fuente en vivo que respondió: una estación METAR o un modelo global. */
  origen?: string;
  /** true = medición de una estación física; false = estimación de un modelo. */
  es_estacion?: boolean;
  /** Distancia de la estación a la ciudad, cuando el dato viene de una. */
  estacion_km?: number;
  ts?: string;
  temperatura?: number;
  sensacion?: number;
  humedad?: number;
  precipitacion?: number;
  codigo?: number;
  nubosidad?: number;
  viento_kmh?: number;
  rachas_kmh?: number;
  viento_dir?: number;
  presion?: number;
  es_dia?: boolean;
  /** Solo con GPS: capital monitoreada más cercana. */
  lugar_cercano_id?: string;
  lugar_cercano_km?: number;
  lugar_cercano_nombre?: string;
}

export function fetchClimaActual(lugarId: string) {
  return getJSON<ClimaActual>(`/api/clima/ahora?lugar_id=${encodeURIComponent(lugarId)}`);
}

/** Clima del punto exacto (geolocalización del navegador), no de una ciudad. */
export function fetchClimaPorCoords(lat: number, lon: number) {
  return getJSON<ClimaActual>(`/api/clima/ahora?lat=${lat}&lon=${lon}`);
}

/**
 * Nombre legible de un punto (geocoding inverso), ej. "Santa Marta, Colombia".
 * Usa BigDataCloud (sin API key, pensado para el navegador): no pasa por el
 * backend, así no gasta la cuota de la IP de Render. Devuelve '' si falla.
 */
export async function fetchNombreUbicacion(lat: number, lon: number): Promise<string> {
  // 1) Capital monitoreada más cercana (siempre disponible vía nuestra API).
  // 2) BigDataCloud en el navegador (etiqueta más fina), si responde.
  let fallback = '';
  try {
    const cercano = await fetchLugarCercano(lat, lon);
    const corto = cercano.nombre.split(',')[0];
    fallback =
      cercano.distancia_km < 1
        ? cercano.nombre
        : `${corto} (~${cercano.distancia_km.toFixed(0)} km)`;
  } catch {
    // sin backend aún
  }

  const latAprox = lat.toFixed(2);
  const lonAprox = lon.toFixed(2);
  try {
    const res = await fetch(
      `https://api.bigdatacloud.net/data/reverse-geocode-client` +
        `?latitude=${latAprox}&longitude=${lonAprox}&localityLanguage=es`,
    );
    if (!res.ok) return fallback;
    const d = await res.json();
    const ciudad = d.city || d.locality || d.principalSubdivision || '';
    const fino = [ciudad, d.countryName].filter(Boolean).join(', ');
    return fino || fallback;
  } catch {
    return fallback;
  }
}

// ── Predictor de riesgo (Fase 4) ─────────────────────────────────────────────

export interface Riesgo {
  disponible: boolean;
  etiqueta: string;
  /** Cuando no está disponible: por qué. */
  motivo?: 'sin_historial' | 'sin_calor_extremo';
  mensaje?: string;
  probabilidad?: number;
  nivel?: 'bajo' | 'moderado' | 'alto';
  fecha_objetivo?: string;
  ic_max_hoy?: number;
  umbral_ic?: number;
  modelo?: {
    es_util: boolean;
    exactitud: number;
    precision: number;
    recall: number;
    f1: number;
    tasa_base: number;
    mejora_sobre_base: number;
    /** Referencia honesta: "mañana será como hoy". Es la vara que decide es_util. */
    exactitud_persistencia: number;
    recall_persistencia: number;
    f1_persistencia: number;
    n_entrenamiento: number;
    n_prueba: number;
    importancias: Record<string, number>;
  };
}

export function fetchRiesgo(lugarId: string) {
  return getJSON<Riesgo>(`/api/riesgo?lugar_id=${encodeURIComponent(lugarId)}`);
}

/** Ids de fuente registrados en el backend (sources/registry.py). */
export const FUENTE_AIRE = 'openmeteo-aire';
export const FUENTE_CLIMA = 'openmeteo-clima';
export const FUENTE_ENERGIA = 'xm';

export interface PreguntaQuiz {
  id: number;
  texto: string;
  opciones: { id: string; texto: string }[];
}

export interface ResultadoPreguntaQuiz {
  pregunta_id: number;
  texto: string;
  es_correcta: boolean;
  opcion_elegida_id: string | null;
  opcion_elegida_texto: string | null;
  opcion_correcta_id: string;
  opcion_correcta_texto: string;
  explicacion: string;
  dato_curioso: string;
}

export interface ResultadoQuiz {
  puntaje: number;
  total: number;
  porcentaje: number;
  nivel: string;
  insignia: string;
  resultados: ResultadoPreguntaQuiz[];
}

export interface InfoBot {
  disponible: boolean;
  username: string | null;
  url: string | null;
}

/** Link público del bot (username). No contiene secretos. */
export function fetchBotInfo() {
  return getJSON<InfoBot>('/api/bot');
}

export type MetricEventName = 'cta_click' | 'share';

export function postMetricEvent(evento: MetricEventName) {
  const url = `${BASE}/api/metrics/event`;
  const body = JSON.stringify({ evento });
  if (typeof navigator !== 'undefined' && typeof navigator.sendBeacon === 'function') {
    const blob = new Blob([body], { type: 'application/json' });
    if (navigator.sendBeacon(url, blob)) {
      return Promise.resolve({ ok: true });
    }
  }
  return postJSON<{ ok: boolean }>('/api/metrics/event', { evento });
}

export function fetchQuiz() {
  return getJSON<{ preguntas: PreguntaQuiz[] }>('/api/quiz');
}

export function evaluarQuiz(respuestas: Record<number, string>) {
  return postJSON<ResultadoQuiz>('/api/quiz/resultado', { respuestas });
}

export interface EntradaHuella {
  km_auto_gasolina: number;
  km_auto_diesel: number;
  km_auto_hibrido: number;
  km_auto_electrico: number;
  km_moto: number;
  km_bus: number;
  km_metro_mio: number;
  km_vuelos_cortos: number;
  km_vuelos_largos: number;
  kwh_electricidad_mes: number;
  personas_hogar: number;
  m3_gas_mes: number;
  tipo_dieta: string;
  nivel_consumo: string;
}

export interface ResultadoHuella {
  total_tco2: number;
  desglose: {
    transporte_personal: number;
    vuelos: number;
    hogar: number;
    dieta: number;
    bienes_servicios: number;
  };
  porcentajes: ResultadoHuella['desglose'];
  comparacion: {
    vs_colombia: number;
    promedio_colombia: number;
    equivalencias: {
      km_auto_gasolina: number;
      arboles_absorcion_anual: number;
      vuelta_bogota_sm: number;
    };
  };
  tips: string[];
}

export function calcularHuella(entrada: EntradaHuella) {
  return postJSON<ResultadoHuella>('/api/huella', entrada);
}

/** Genera la URL para descargar el historial en formato CSV. */
export function obtenerUrlCSV(fuente: string, lugarId: string, dias = 7): string {
  const limite = Math.min(dias * 24, 720);
  return `${BASE}/api/clima/historial/csv?fuente=${encodeURIComponent(fuente)}&lugar_id=${encodeURIComponent(lugarId)}&limite=${limite}`;
}


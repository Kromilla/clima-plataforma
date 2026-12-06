import { useState } from 'react';
import {
  Sun, Moon, Cloud, CloudSun, CloudFog, CloudDrizzle, CloudRain,
  CloudSnow, CloudRainWind, CloudLightning, Wind, Droplets, Gauge,
  MapPin, LocateFixed, Loader2, Radio, Waves,
  type LucideIcon,
} from 'lucide-react';
import { fetchClimaActual, fetchClimaPorCoords, type ClimaActual } from '../api';
import { useLugar } from '../LugarContext';
import { useFetch } from '../useFetch';
import { useGeolocalizacion } from '../useGeolocalizacion';
import AvisoBackend from '../components/AvisoBackend';
import PageHeader from '../components/PageHeader';

/** Código WMO (weather_code de Open-Meteo) → ícono + texto. */
function condicion(codigo: number | undefined, esDia: boolean): { Icono: LucideIcon; texto: string } {
  const c = codigo ?? 0;
  if (c === 0) return { Icono: esDia ? Sun : Moon, texto: 'Despejado' };
  if (c <= 2) return { Icono: esDia ? CloudSun : Cloud, texto: 'Parcialmente nublado' };
  if (c === 3) return { Icono: Cloud, texto: 'Nublado' };
  if (c <= 48) return { Icono: CloudFog, texto: 'Niebla' };
  if (c <= 57) return { Icono: CloudDrizzle, texto: 'Llovizna' };
  if (c <= 67) return { Icono: CloudRain, texto: 'Lluvia' };
  if (c <= 77) return { Icono: CloudSnow, texto: 'Nieve' };
  if (c <= 82) return { Icono: CloudRainWind, texto: 'Chubascos' };
  if (c <= 86) return { Icono: CloudSnow, texto: 'Chubascos de nieve' };
  return { Icono: CloudLightning, texto: 'Tormenta' };
}

const RUMBOS = [
  { corto: 'N', nombre: 'Norte' },
  { corto: 'NE', nombre: 'Noreste' },
  { corto: 'E', nombre: 'Este' },
  { corto: 'SE', nombre: 'Sureste' },
  { corto: 'S', nombre: 'Sur' },
  { corto: 'SO', nombre: 'Suroeste' },
  { corto: 'O', nombre: 'Oeste' },
  { corto: 'NO', nombre: 'Noroeste' },
];

function rumbo(deg: number | undefined): { corto: string; nombre: string } {
  if (deg == null) return { corto: '', nombre: '' };
  return RUMBOS[Math.round(deg / 45) % 8];
}

export default function Clima() {
  const { lugarId, lugares, setLugarId } = useLugar();
  const gps = useGeolocalizacion(lugares);
  const [modoGps, setModoGps] = useState(false);

  const { datos: c, error, cargando, recargar, intentos } = useFetch<ClimaActual>(
    () =>
      modoGps && gps.coords
        ? fetchClimaPorCoords(gps.coords.lat, gps.coords.lon)
        : fetchClimaActual(lugarId!),
    [modoGps, gps.coords?.lat, gps.coords?.lon, lugarId],
    { activo: (modoGps && !!gps.coords) || !!lugarId, intervaloMs: 2 * 60_000 },
  );

  async function ubicarme() {
    const cercano = await gps.ubicarme();
    if (!cercano) return;
    setModoGps(true);
    // Fija la capital monitoreada: aire, bot e incendios usan la misma ciudad.
    setLugarId(cercano.id);
  }

  function volverCiudad() {
    setModoGps(false);
    gps.limpiar();
  }

  const nombreCiudad = lugares.find((l) => l.id === lugarId)?.nombre ?? '';
  const nombreLugar = modoGps
    ? (gps.etiqueta || c?.lugar_cercano_nombre || 'Tu ubicación')
    : nombreCiudad;
  const { Icono, texto } = condicion(c?.codigo, c?.es_dia ?? true);

  const dir = rumbo(c?.viento_dir);
  const tiles = c && c.disponible ? [
    c.viento_kmh != null && {
      Icono: Wind,
      etiqueta: 'Viento',
      valor: `${c.viento_kmh.toFixed(0)} km/h ${dir.corto}`,
      sub: dir.nombre ? `desde el ${dir.nombre}` : (c.rachas_kmh != null ? `rachas ${c.rachas_kmh.toFixed(0)} km/h` : ''),
    },
    c.humedad != null && { Icono: Droplets, etiqueta: 'Humedad', valor: `${c.humedad}%`, sub: '' },
    c.precipitacion != null && { Icono: CloudRain, etiqueta: 'Lluvia', valor: `${c.precipitacion.toFixed(1)} mm`, sub: 'última hora' },
    c.nubosidad != null && { Icono: Cloud, etiqueta: 'Nubosidad', valor: `${c.nubosidad}%`, sub: '' },
    c.presion != null && { Icono: Gauge, etiqueta: 'Presión', valor: `${c.presion.toFixed(0)} hPa`, sub: '' },
  ].filter(Boolean) as { Icono: LucideIcon; etiqueta: string; valor: string; sub: string }[] : [];

  const cercanoKm = gps.cercano?.distancia_km ?? c?.lugar_cercano_km;
  const cercanoNombre =
    gps.cercano?.nombre.split(',')[0]
    ?? c?.lugar_cercano_nombre?.split(',')[0];

  return (
    <div>
      <PageHeader titulo="Clima en tiempo real" subtitulo={nombreLugar} />

      <div className="mb-6 flex flex-wrap items-center gap-3">
        <button
          type="button"
          onClick={() => void ubicarme()}
          disabled={gps.cargando}
          className="flex min-h-[44px] items-center gap-2 rounded-xl border border-line px-4 text-sm
                     font-medium text-body transition-colors hover:bg-surface-soft disabled:opacity-60"
        >
          {gps.cargando
            ? <Loader2 className="h-4 w-4 animate-spin" />
            : <LocateFixed className="h-4 w-4 text-brand" />}
          {gps.permisoBloqueado && !modoGps
            ? 'Ubicación bloqueada — reintentar'
            : modoGps
              ? 'Actualizar mi ubicación'
              : 'Usar mi ubicación'}
        </button>
        {modoGps && (
          <button
            type="button"
            onClick={volverCiudad}
            className="flex min-h-[44px] items-center gap-2 rounded-xl px-3 text-sm text-muted
                       transition-colors hover:text-heading"
          >
            <MapPin className="h-4 w-4" /> Volver a {nombreCiudad.split(',')[0] || 'ciudad'}
          </button>
        )}

        {c?.disponible && !c.cacheado && (
          <span
            className={`flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium ${
              c.es_estacion
                ? 'bg-emerald-500/10 text-emerald-700 dark:text-emerald-400'
                : 'bg-sky-500/10 text-sky-700 dark:text-sky-400'
            }`}
            title={c.origen}
          >
            {c.es_estacion
              ? <><Radio className="h-3.5 w-3.5" /> Estación real</>
              : <><Waves className="h-3.5 w-3.5" /> Modelo</>}
          </span>
        )}
      </div>

      {modoGps && cercanoNombre != null && cercanoKm != null && (
        <p className="mb-4 text-sm text-body">
          Monitoreo y alertas: <span className="font-medium text-heading">{cercanoNombre}</span>
          {cercanoKm >= 1 ? ` · a ${cercanoKm.toFixed(0)} km` : ''}.
          Clima en vivo del punto GPS.
        </p>
      )}

      {gps.error && (
        <div
          className="mb-4 flex items-start gap-3 rounded-xl border border-amber-500/30
                     bg-amber-500/10 px-4 py-3 text-sm text-amber-800 dark:text-amber-200"
          role="alert"
        >
          <div className="min-w-0 flex-1 space-y-2">
            <p>{gps.error}</p>
            {gps.permisoBloqueado && (
              <ol className="list-decimal space-y-1 pl-4 text-xs text-amber-900/90 dark:text-amber-100/90">
                <li>
                  Pega en la barra: <code className="rounded bg-black/10 px-1 dark:bg-white/10">chrome://settings/content/location</code>
                </li>
                <li>En «No permitidos», elimina <strong>clima-plataforma.vercel.app</strong></li>
                <li>Recarga → Usar mi ubicación → <strong>Permitir</strong> (no Bloquear)</li>
                <li>
                  Si falla: Windows → Privacidad → Ubicación → ON, y permitir <strong>Google Chrome</strong>
                </li>
              </ol>
            )}
          </div>
          <button
            type="button"
            onClick={gps.limpiarError}
            className="shrink-0 text-amber-700 underline dark:text-amber-300"
          >
            Cerrar
          </button>
        </div>
      )}

      {error && (
        <div className="mb-6"><AvisoBackend error={error} intentos={intentos} onReintentar={recargar} /></div>
      )}

      {cargando && !c ? (
        <div className="card card-pad"><div className="skeleton h-40 w-full" /></div>
      ) : c && !c.disponible ? (
        <div className="card card-pad text-center">
          <CloudFog className="mx-auto mb-3 h-8 w-8 text-muted" />
          <h2 className="font-semibold text-heading">Sin datos de clima ahora mismo</h2>
          <p className="mx-auto mt-2 max-w-md text-sm text-body">{c.mensaje}</p>
        </div>
      ) : c ? (
        <>
          <div className="card card-pad flex items-center justify-between gap-4">
            <div>
              <div className="flex items-baseline">
                <span className="font-display text-6xl font-bold tabular-nums text-heading">
                  {Math.round(c.temperatura ?? 0)}
                </span>
                <span className="ml-1 text-2xl text-muted">°C</span>
              </div>
              {!c.cacheado && <p className="mt-1 text-lg font-medium text-body">{texto}</p>}
              {c.sensacion != null && (
                <p className="text-sm text-muted">Sensación {Math.round(c.sensacion)} °C</p>
              )}
            </div>
            {(() => {
              const HeroIcono = c.cacheado ? Cloud : Icono;
              return <HeroIcono className="h-24 w-24 flex-shrink-0 text-brand" strokeWidth={1.5} />;
            })()}
          </div>

          <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
            {tiles.map((t) => (
              <div key={t.etiqueta} className="card card-pad">
                <div className="flex items-center gap-2 text-muted">
                  <t.Icono className="h-4 w-4" />
                  <span className="text-sm">{t.etiqueta}</span>
                </div>
                <p className="mt-1 font-display text-2xl font-bold tabular-nums text-heading">{t.valor}</p>
                {t.sub && <p className="text-xs text-muted">{t.sub}</p>}
              </div>
            ))}
          </div>

          <p className="mt-4 text-xs leading-relaxed text-muted">
            {c.cacheado ? (
              <>
                El clima en vivo está saturado (Open-Meteo limita las consultas). Mostramos el
                último dato del monitor{c.antiguedad_min != null && `, hace ${c.antiguedad_min} min`}
                {modoGps && cercanoNombre ? ` (${cercanoNombre})` : ''}.
                Reintenta en un minuto para ver las condiciones completas.
              </>
            ) : (
              <>
                {c.es_estacion ? (
                  <>
                    Medición real de la {c.origen}
                    {c.estacion_km != null && `, a ${c.estacion_km} km de la ciudad`}.
                    Termómetro, anemómetro y barómetro físicos; el reporte se publica cada hora.
                  </>
                ) : (
                  <>Condiciones actuales de {c.origen ?? 'Open-Meteo (modelo global)'}: es una
                    estimación calculada para el punto exacto, no la lectura de una estación.</>
                )}
                {c.ts && ` · Dato de las ${new Date(`${c.ts}Z`).toLocaleTimeString()}.`}
              </>
            )}
          </p>
        </>
      ) : null}
    </div>
  );
}
import { useState } from 'react';
import { MapContainer, TileLayer, CircleMarker, Popup, Rectangle } from 'react-leaflet';
import { Flame, KeyRound, AlertTriangle, Info } from 'lucide-react';
import 'leaflet/dist/leaflet.css';
import { fetchIncendios, type RespuestaIncendios, type Foco } from '../api';
import { useLugar } from '../LugarContext';
import { useFetch } from '../useFetch';
import AvisoBackend from '../components/AvisoBackend';
import PageHeader from '../components/PageHeader';
import AlertasTelegram from '../components/AlertasTelegram';

/** Color por intensidad radiativa (FRP, en megavatios). */
function colorFoco(frp: number): string {
  if (frp >= 50) return '#dc2626';
  if (frp >= 10) return '#ea580c';
  return '#f59e0b';
}

function radioFoco(frp: number): number {
  return Math.min(6 + Math.sqrt(Math.max(frp, 0)), 20);
}

function PanelSinDatos({ data }: { data: RespuestaIncendios }) {
  const sinClave = data.motivo === 'sin_clave';
  return (
    <div className="card card-pad text-center">
      <div className="mb-4 flex justify-center">
        <div className={`grid h-12 w-12 place-items-center rounded-full ${sinClave ? 'bg-sky-500/15' : 'bg-amber-500/15'}`}>
          {sinClave
            ? <KeyRound className="h-6 w-6 text-sky-600 dark:text-sky-400" />
            : <AlertTriangle className="h-6 w-6 text-amber-600 dark:text-amber-400" />}
        </div>
      </div>
      <h2 className="text-lg font-semibold text-heading">
        {sinClave ? 'Falta configurar la clave de NASA FIRMS' : 'FIRMS no está respondiendo'}
      </h2>
      {sinClave ? (
        <div className="mx-auto mt-3 max-w-lg space-y-3 text-sm text-body">
          <p>La capa de incendios necesita una MAP_KEY gratuita de la NASA. El resto del dashboard funciona sin ella.</p>
          <ol className="inline-block space-y-1.5 text-left">
            <li>1. Pídela en{' '}
              <a href="https://firms.modaps.eosdis.nasa.gov/api/map_key/" target="_blank" rel="noreferrer"
                className="text-brand hover:underline">firms.modaps.eosdis.nasa.gov</a>
            </li>
            <li>2. Añádela al <code className="rounded bg-surface-soft px-1">.env</code>:{' '}
              <code className="rounded bg-surface-soft px-1">FIRMS_MAP_KEY=tu_clave</code></li>
            <li>3. Reinicia la API</li>
          </ol>
        </div>
      ) : (
        <p className="mt-3 text-sm text-body">{data.mensaje}</p>
      )}
    </div>
  );
}

export default function Fires() {
  const { lugarId, lugares, setLugarId } = useLugar();
  const [dias, setDias] = useState(2);
  // Vista nacional por defecto (como IDEAM): los incendios suelen estar en zonas
  // rurales lejos de las capitales, así que "mi ciudad" casi siempre daría 0.
  const [vista, setVista] = useState<'nacional' | 'ciudad'>('nacional');

  const { datos: data, error, cargando, recargar, intentos } = useFetch<RespuestaIncendios>(
    () => (vista === 'nacional' ? fetchIncendios('', dias, true) : fetchIncendios(lugarId!, dias)),
    [vista, lugarId, dias],
    { activo: vista === 'nacional' || !!lugarId, intervaloMs: 10 * 60_000 },
  );

  const nombreLugar = lugares.find((l) => l.id === lugarId)?.nombre ?? '';
  const lugaresOrdenados = [...lugares].sort((a, b) =>
    a.nombre.localeCompare(b.nombre, 'es', { sensitivity: 'base' }),
  );
  const focos: Foco[] = data?.focos ?? [];
  const significativos = focos.filter((f) => f.confianza !== 'baja');
  const cercanos = significativos.filter((f) => f.distancia_km <= 20);
  const intensos = focos.filter((f) => f.frp >= 50).length;

  return (
    <div>
      <PageHeader
        titulo="Focos de calor"
        subtitulo={vista === 'nacional' ? 'Colombia — todos los focos del país' : nombreLugar}
        acciones={
          <div className="flex items-center gap-2">
            {/* Único selector de esta pestaña: Colombia (nacional) + las ciudades.
                Elegir ciudad también fija el lugar global; "Colombia" solo cambia
                esta vista (las otras pestañas son por punto, no aplican a nivel país). */}
            <select
              value={vista === 'nacional' ? 'colombia' : (lugarId ?? '')}
              onChange={(e) => {
                const v = e.target.value;
                if (v === 'colombia') {
                  setVista('nacional');
                } else {
                  setVista('ciudad');
                  setLugarId(v);
                }
              }}
              className="field !w-auto !py-1.5"
              aria-label="Lugar"
            >
              <option value="colombia">Colombia</option>
              {lugaresOrdenados.map((l) => (
                <option key={l.id} value={l.id}>{l.nombre.split(',')[0]}</option>
              ))}
            </select>
            <select value={dias} onChange={(e) => setDias(Number(e.target.value))}
              className="field !w-auto !py-1.5" aria-label="Días">
              <option value={1}>1 día</option>
              <option value={2}>2 días</option>
              <option value={5}>5 días</option>
            </select>
          </div>
        }
      />

      {error && (
        <div className="mb-6"><AvisoBackend error={error} intentos={intentos} onReintentar={recargar} /></div>
      )}

      {vista === 'ciudad' && cercanos.length > 0 && (
        <div className="card card-pad mb-6 flex items-start gap-3 border-red-300/60 dark:border-red-500/30">
          <Flame className="mt-0.5 h-5 w-5 flex-shrink-0 text-red-600 dark:text-red-400" />
          <div className="text-sm">
            <p className="font-semibold text-heading">
              {cercanos.length} foco{cercanos.length > 1 ? 's' : ''} a menos de 20 km
            </p>
            <p className="mt-0.5 text-body">
              El más cercano a {cercanos[0].distancia_km.toFixed(1)} km. Puede afectar la calidad del aire.
            </p>
          </div>
        </div>
      )}

      {cargando && !data ? (
        <div className="card card-pad"><div className="skeleton h-96 w-full" /></div>
      ) : data && !data.disponible ? (
        <PanelSinDatos data={data} />
      ) : (
        <>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            {(vista === 'ciudad'
              ? [
                  { etiqueta: 'Focos detectados', valor: focos.length, clase: 'text-heading' },
                  { etiqueta: 'Confianza nominal o alta', valor: significativos.length, clase: 'text-orange-500' },
                  { etiqueta: 'A menos de 20 km', valor: cercanos.length, clase: cercanos.length ? 'text-red-500' : 'text-heading' },
                ]
              : [
                  { etiqueta: 'Focos en el país', valor: focos.length, clase: 'text-heading' },
                  { etiqueta: 'Confianza nominal o alta', valor: significativos.length, clase: 'text-orange-500' },
                  { etiqueta: 'Alta intensidad (>50 MW)', valor: intensos, clase: intensos ? 'text-red-500' : 'text-heading' },
                ]
            ).map((s) => (
              <div key={s.etiqueta} className="card card-pad">
                <p className="text-sm text-muted">{s.etiqueta}</p>
                <p className={`mt-1 font-display text-3xl font-bold tabular-nums ${s.clase}`}>{s.valor}</p>
              </div>
            ))}
          </div>

          <div className="card card-pad mt-4 sm:mt-6">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-2">
                <h2 className="text-base font-semibold text-heading">Mapa</h2>
                <span
                  title="FRP (Fire Radiative Power): potencia radiativa instantánea emitida por el fuego en Megavatios (MW)"
                  className="inline-flex items-center gap-1 rounded-md bg-line/40 px-2 py-0.5 text-[11px] font-medium text-muted cursor-help"
                >
                  <Info className="h-3 w-3" /> FRP en Megavatios (MW)
                </span>
              </div>
              <div className="flex items-center gap-4 text-xs text-muted">
                {[
                  { c: '#f59e0b', t: '< 10 MW (Baja / Agrícola)' },
                  { c: '#ea580c', t: '10-50 MW (Moderada)' },
                  { c: '#dc2626', t: '> 50 MW (Alta)' },
                ].map((l) => (
                  <span key={l.t} className="flex items-center gap-1.5">
                    <span className="h-3 w-3 rounded-full" style={{ backgroundColor: l.c }} />{l.t}
                  </span>
                ))}
              </div>
            </div>

            <div className="h-[26rem] w-full overflow-hidden rounded-xl border border-line">
              {data && (
                <MapContainer key={`${vista}-${data.centro.lat}-${data.centro.lon}`}
                  center={[data.centro.lat, data.centro.lon]} zoom={vista === 'nacional' ? 5 : 10}
                  className="h-full w-full" scrollWheelZoom>
                  <TileLayer
                    attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
                    url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
                  {vista === 'ciudad' && data.bbox && (
                    <Rectangle
                      bounds={[[data.bbox[1], data.bbox[0]], [data.bbox[3], data.bbox[2]]]}
                      pathOptions={{ color: '#64748b', weight: 1, fillOpacity: 0.03, dashArray: '4' }} />
                  )}
                  {focos.map((f, i) => (
                    <CircleMarker key={`${f.lat}-${f.lon}-${i}`} center={[f.lat, f.lon]} radius={radioFoco(f.frp)}
                      pathOptions={{
                        color: colorFoco(f.frp), fillColor: colorFoco(f.frp),
                        fillOpacity: f.confianza === 'baja' ? 0.25 : 0.6, weight: 1,
                      }}>
                      <Popup>
                        <div className="space-y-1.5 text-xs">
                          <div className="flex items-center justify-between gap-3 border-b border-line pb-1">
                            <span className="font-semibold text-heading">Foco de calor</span>
                            <span className="rounded bg-line/50 px-1.5 py-0.5 text-[10px] font-medium text-muted">
                              {f.satelite || 'VIIRS'}
                            </span>
                          </div>
                          <div>
                            <p className="text-muted">Potencia térmica (FRP):</p>
                            <p className="text-sm font-bold text-heading">
                              {f.frp.toFixed(1)} MW
                              <span className="ml-1 text-[11px] font-normal text-muted">
                                {f.frp >= 50 ? '(Alta)' : f.frp >= 10 ? '(Moderada)' : '(Baja / Agrícola)'}
                              </span>
                            </p>
                            <p className="text-[10px] text-muted italic">Energía radiada emitida por el fuego</p>
                          </div>
                          <div className="grid grid-cols-2 gap-1 pt-0.5 text-muted">
                            <p>Confianza: <strong className="capitalize text-heading">{f.confianza}</strong></p>
                            <p>Distancia: <strong className="text-heading">{f.distancia_km.toFixed(1)} km</strong></p>
                          </div>
                          <p className="text-[10px] text-muted pt-1 border-t border-line/40">
                            {new Date(f.ts).toLocaleString()}
                          </p>
                        </div>
                      </Popup>
                    </CircleMarker>
                  ))}
                </MapContainer>
              )}
            </div>

            {focos.length === 0 && (
              <p className="mt-4 text-center text-sm text-muted">
                No se detectaron focos en el periodo seleccionado.
              </p>
            )}

            <p className="mt-4 text-xs leading-relaxed text-muted">
              Detecciones satelitales de NASA FIRMS (VIIRS S-NPP + NOAA-20/21, 375 m). La potencia radiativa (<strong>FRP</strong>, en <strong>Megavatios · MW</strong>) mide la tasa de energía térmica liberada instantáneamente por la combustión: &lt; 10 MW corresponde a quemas agrícolas o focos incipientes, 10–50 MW a incendios moderados y &gt; 50 MW a incendios de gran escala. Un foco es una anomalía térmica observada desde órbita y no confirma un incendio descontrolado en tierra.
            </p>

            <AlertasTelegram
              lugarId={vista === 'ciudad' ? lugarId : lugares[0]?.id}
              descripcion={
                cercanos.length > 0
                  ? 'Hay focos cerca de tu ciudad: activá alertas y te avisamos si la situación empeora.'
                  : 'Te avisamos por Telegram cuando haya focos significativos cerca de tu ciudad.'
              }
            />
          </div>
        </>
      )}
    </div>
  );
}

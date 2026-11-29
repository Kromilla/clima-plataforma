import { Activity, Info } from 'lucide-react';
import {
  fetchActual, fetchHistorial, FUENTE_ENERGIA,
  type Lectura, type LecturasActuales,
} from '../api';
import { useLugar } from '../LugarContext';
import { useFetch } from '../useFetch';
import MetricCard from '../components/MetricCard';
import AvisoBackend from '../components/AvisoBackend';
import PageHeader from '../components/PageHeader';
import TrendChartCard from '../components/TrendChartCard';

/**
 * Referencia de intensidad de carbono. La red colombiana es mayoritariamente
 * hidráulica, así que suele estar en el rango bajo (~100-250 gCO₂eq/kWh).
 */
function nivelIntensidad(v: number): { texto: string; clase: string } {
  if (v < 150) return { texto: 'Limpia', clase: 'badge-good' };
  if (v < 300) return { texto: 'Moderada', clase: 'badge-warn' };
  if (v < 500) return { texto: 'Alta', clase: 'badge-bad' };
  return { texto: 'Muy alta', clase: 'badge-bad' };
}

interface Datos {
  actual: LecturasActuales;
  historial: Lectura[];
}

export default function Energy() {
  const { lugarId } = useLugar();

  const { datos, error, cargando, recargar, intentos } = useFetch<Datos>(
    async () => {
      const [actual, historial] = await Promise.all([
        fetchActual(lugarId!),
        fetchHistorial(FUENTE_ENERGIA, lugarId!, 48),
      ]);
      return { actual, historial };
    },
    [lugarId],
    { activo: !!lugarId },
  );

  const energia = datos?.actual[FUENTE_ENERGIA] ?? null;

  return (
    <div>
      <PageHeader titulo="Energía y Emisiones" subtitulo="Sistema Interconectado Nacional — Colombia" />

      {error && (
        <div className="mb-6">
          <AvisoBackend error={error} intentos={intentos} onReintentar={recargar} />
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 sm:gap-6 md:grid-cols-2">
        <MetricCard
          titulo="Intensidad de carbono"
          icono={<Activity className="h-5 w-5 text-amber-500" />}
          colorIcono="bg-amber-500/15"
          lectura={energia}
          unidadFallback="gCO₂eq/kWh"
          badge={energia ? nivelIntensidad(energia.valor) : null}
          cargando={cargando && !datos}
        />

        <div className="card card-pad">
          <div className="flex items-center gap-2">
            <Info className="h-4 w-4 text-brand" />
            <h2 className="text-sm font-semibold text-heading">Sobre esta fuente</h2>
          </div>
          <p className="mt-3 text-sm leading-relaxed text-body">
            Datos oficiales de <strong className="text-heading">XM</strong>, operador del mercado
            eléctrico colombiano. Métrica{' '}
            <code className="rounded bg-surface-soft px-1 text-xs">factorEmisionCO2e</code>, horaria,
            para todo el sistema nacional.
          </p>
          <p className="mt-3 text-sm leading-relaxed text-amber-600 dark:text-amber-400">
            XM publica con unos días de rezago. Por eso el dato no es de "ahora mismo" y su
            antigüedad se muestra siempre.
          </p>
        </div>
      </div>

      <TrendChartCard
        titulo="Intensidad de carbono por hora"
        fuente={FUENTE_ENERGIA}
        lugarId={lugarId}
        historial={datos?.historial}
        cargando={cargando}
        error={error}
        incluirFecha
        color="#f59e0b"
        gradientId="gradEnergia"
        etiquetaTooltip="Intensidad"
        unidad="gCO₂eq/kWh"
        anchoEjeY={48}
        margenIzq={-8}
        minTickGap={28}
        tituloCsv="Descargar historial de emisiones XM en CSV"
        textoSinDatos="Se acumula con"
      />
    </div>
  );
}

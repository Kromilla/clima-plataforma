import { Wind, Thermometer } from 'lucide-react';
import {
  fetchActual, fetchHistorial, FUENTE_AIRE, FUENTE_CLIMA,
  type IcaPm25, type Lectura, type LecturasActuales,
} from '../api';
import { useLugar } from '../LugarContext';
import { useFetch } from '../useFetch';
import MetricCard from '../components/MetricCard';
import AvisoBackend from '../components/AvisoBackend';
import BotonCompartir from '../components/BotonCompartir';
import HeroBot from '../components/HeroBot';
import AlertasTelegram from '../components/AlertasTelegram';
import { fetchBotInfo } from '../api';
import { urlTelegramConCiudad } from '../telegramLink';
import PageHeader from '../components/PageHeader';
import TrendChartCard from '../components/TrendChartCard';

function badgeIca(ica: IcaPm25): { texto: string; clase: string } {
  const clase =
    ica.semaforo === 'verde' ? 'badge-good' :
    ica.semaforo === 'amarillo' || ica.semaforo === 'naranja' ? 'badge-warn' :
    'badge-bad';
  return { texto: ica.categoria, clase };
}

interface Datos {
  actual: LecturasActuales;
  historial: Lectura[];
}

export default function AirQuality() {
  const { lugarId, lugares } = useLugar();

  const { datos: botInfo } = useFetch(() => fetchBotInfo(), [], { intervaloMs: 0 });

  const { datos, error, cargando, recargar, intentos } = useFetch<Datos>(
    async () => {
      const [actual, historial] = await Promise.all([
        fetchActual(lugarId!),
        fetchHistorial(FUENTE_AIRE, lugarId!, 24),
      ]);
      return { actual, historial };
    },
    [lugarId],
    { activo: !!lugarId },
  );

  const aire = datos?.actual[FUENTE_AIRE] ?? null;
  const clima = datos?.actual[FUENTE_CLIMA] ?? null;
  const nombreLugar = lugares.find((l) => l.id === lugarId)?.nombre ?? '';
  const ciudadCorta = nombreLugar ? nombreLugar.split(',')[0] : 'Colombia';
  const totalLecturas = datos?.historial?.length || 24;

  const urlBot =
    botInfo?.disponible && botInfo.url
      ? urlTelegramConCiudad(botInfo.url, lugarId)
      : (import.meta.env.VITE_TELEGRAM_BOT_URL ?? '').trim() || null;

  const textoCompartir = aire
    ? [
        `Aire en ${ciudadCorta} hoy · ClimaBot`,
        `PM2.5: ${aire.valor.toFixed(1)} ${aire.unidad} (${aire.etiqueta_procedencia}, ${aire.antiguedad_texto})`,
        aire.ica
          ? `ICA ${aire.ica.valor} — ${aire.ica.categoria}`
          : null,
        urlBot ? `Alertas en Telegram: ${urlBot}` : 'Abrí ClimaBot para alertas en Telegram.',
      ].filter(Boolean).join('\n')
    : `Monitoreo de aire en ${ciudadCorta} con ClimaBot`;

  return (
    <div>
      <HeroBot lugarId={lugarId} />

      <div id="datos-aire">
        <PageHeader
          titulo="Aire y Clima"
          subtitulo={nombreLugar || '…'}
          acciones={aire ? <BotonCompartir texto={textoCompartir} /> : undefined}
        />
      </div>

      {error && (
        <div className="mb-6">
          <AvisoBackend error={error} intentos={intentos} onReintentar={recargar} />
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 sm:gap-6 md:grid-cols-2">
        <MetricCard
          titulo="PM2.5"
          icono={<Wind className="h-5 w-5 text-emerald-600 dark:text-emerald-400" />}
          colorIcono="bg-emerald-500/15"
          lectura={aire}
          unidadFallback="µg/m³"
          badge={aire?.ica ? badgeIca(aire.ica) : null}
          cargando={cargando && !datos}
        />
        <MetricCard
          titulo="Temperatura"
          icono={<Thermometer className="h-5 w-5 text-orange-500" />}
          colorIcono="bg-orange-500/15"
          lectura={clima}
          unidadFallback="°C"
          cargando={cargando && !datos}
        />
      </div>

      <AlertasTelegram lugarId={lugarId} />

      {aire?.ica && (
        <p className="mt-4 text-sm leading-relaxed text-body">
          <span className="font-medium text-heading">ICA {aire.ica.valor}.</span>{' '}
          {aire.ica.poblacion_general}{' '}
          <span className="text-muted">{aire.ica.nota}</span>
        </p>
      )}

      <TrendChartCard
        titulo={`Tendencia PM2.5 · últimas ${totalLecturas} lecturas`}
        fuente={FUENTE_AIRE}
        lugarId={lugarId}
        historial={datos?.historial}
        cargando={cargando}
        error={error}
        color="#10b981"
        gradientId="gradAire"
        etiquetaTooltip="PM2.5"
        unidad="µg/m³"
        unidadEjeY=" µg/m³"
        anchoEjeY={52}
        margenIzq={-12}
        minTickGap={24}
        tituloCsv="Descargar historial de calidad del aire en CSV"
        textoSinDatos="Se acumula con el recolector corriendo:"
      />
    </div>
  );
}

import { useMemo, useState } from 'react';
import {
  XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Area, AreaChart,
} from 'recharts';
import { Download } from 'lucide-react';
import { obtenerUrlCSV, type Lectura } from '../api';
import { useColoresGrafica } from '../useTema';

interface Props {
  titulo: string;
  fuente: string;
  lugarId: string | null;
  historial: Lectura[] | undefined;
  cargando: boolean;
  error: string | null;
  incluirFecha?: boolean;
  color: string;
  gradientId: string;
  etiquetaTooltip: string;
  unidad: string;
  unidadEjeY?: string;
  anchoEjeY?: number;
  margenIzq?: number;
  minTickGap?: number;
  tituloCsv: string;
  textoSinDatos: string;
}

export default function TrendChartCard({
  titulo,
  fuente,
  lugarId,
  historial,
  cargando,
  error,
  incluirFecha = false,
  color,
  gradientId,
  etiquetaTooltip,
  unidad,
  unidadEjeY,
  anchoEjeY = 52,
  margenIzq = -12,
  minTickGap = 24,
  tituloCsv,
  textoSinDatos,
}: Props) {
  const c = useColoresGrafica();
  const [diasCsv, setDiasCsv] = useState(7);

  const datosGrafica = useMemo(
    () =>
      (historial ?? []).map((h) => ({
        etiqueta: incluirFecha
          ? new Date(h.ts).toLocaleString([], { day: '2-digit', month: '2-digit', hour: '2-digit' })
          : new Date(h.ts).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
        valor: h.valor,
      })),
    [historial, incluirFecha],
  );

  return (
    <div className="card card-pad mt-4 sm:mt-6">
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-base font-semibold text-heading">{titulo}</h2>
        {lugarId && (
          <div className="flex items-center gap-2">
            <select
              value={diasCsv}
              onChange={(e) => setDiasCsv(Number(e.target.value))}
              aria-label="Rango de exportación CSV"
              className="rounded-lg border border-line bg-surface-soft px-2 py-1.5 text-xs text-body focus:outline-none focus:ring-2 focus:ring-brand/40"
            >
              <option value={1}>24 h</option>
              <option value={7}>7 días</option>
              <option value={30}>30 días</option>
            </select>
            <a
              href={obtenerUrlCSV(fuente, lugarId, diasCsv)}
              download
              className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-surface-soft px-3 py-1.5 text-xs font-medium text-body transition-colors hover:bg-surface hover:text-heading"
              title={tituloCsv}
              aria-label={tituloCsv}
            >
              <Download className="h-3.5 w-3.5" />
              <span>Exportar CSV</span>
            </a>
          </div>
        )}
      </div>

      <div className="h-72 w-full sm:h-80">
        {datosGrafica.length > 1 ? (
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={datosGrafica} margin={{ top: 4, right: 8, left: margenIzq, bottom: 0 }}>
              <defs>
                <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor={color} stopOpacity={0.35} />
                  <stop offset="100%" stopColor={color} stopOpacity={0} />
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" vertical={false} stroke={c.rejilla} />
              <XAxis
                dataKey="etiqueta"
                axisLine={false}
                tickLine={false}
                tick={{ fill: c.eje, fontSize: incluirFecha ? 11 : 12 }}
                dy={8}
                minTickGap={minTickGap}
              />
              <YAxis
                axisLine={false}
                tickLine={false}
                tick={{ fill: c.eje, fontSize: 12 }}
                width={anchoEjeY}
                unit={unidadEjeY}
              />
              <Tooltip
                contentStyle={{
                  background: c.tooltipBg,
                  border: `1px solid ${c.tooltipBorde}`,
                  borderRadius: 12,
                  color: c.tooltipTexto,
                  fontSize: 13,
                }}
                labelStyle={{ color: c.tooltipTexto }}
                formatter={(v) => [`${Number(v).toFixed(1)} ${unidad}`, etiquetaTooltip]}
              />
              <Area
                type="monotone"
                dataKey="valor"
                stroke={color}
                strokeWidth={2.5}
                fill={`url(#${gradientId})`}
                activeDot={{ r: 5 }}
              />
            </AreaChart>
          </ResponsiveContainer>
        ) : (
          <div className="flex h-full flex-col items-center justify-center px-6 text-center text-muted">
            {cargando && !historial ? (
              <div className="skeleton h-40 w-full max-w-lg" />
            ) : error ? (
              'Sin conexión con el backend.'
            ) : (
              <>
                <p>Todavía no hay suficiente historial para graficar.</p>
                <p className="mt-2 text-sm">
                  {textoSinDatos}{' '}
                  <code className="rounded bg-surface-soft px-1.5 py-0.5">python collector.py</code>
                </p>
              </>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

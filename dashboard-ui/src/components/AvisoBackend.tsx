/**
 * AvisoBackend.tsx — Aviso cuando el backend no responde.
 *
 * Muestra que se está reintentando en vez de dejar un "Failed to fetch" seco:
 * el usuario necesita saber si debe hacer algo o solo esperar.
 */
import { AlertTriangle, RefreshCw } from 'lucide-react';

interface Props {
  error: string;
  intentos: number;
  onReintentar: () => void;
}

export default function AvisoBackend({ error, intentos, onReintentar }: Props) {
  return (
    <div
      role="alert"
      aria-live="polite"
      className="card card-pad border-amber-300/60 dark:border-amber-500/30"
    >
      <div className="flex items-start gap-3">
        <div className="grid h-10 w-10 flex-shrink-0 place-items-center rounded-xl bg-amber-500/15">
          <AlertTriangle className="h-5 w-5 text-amber-600 dark:text-amber-400" />
        </div>
        <div className="min-w-0 flex-1">
          <p className="font-semibold text-heading">
            {intentos > 0 ? 'Conectando con el servidor…' : 'No se pudo conectar con el backend'}
          </p>
          <p className="mt-1 text-sm text-body">
            En la nube (Render), el servicio gratuito puede tardar ~30 a 50 segundos en reactivarse (cold-start).
            En local, asegúrate de haber ejecutado <code className="rounded bg-surface-soft px-1.5 py-0.5 text-xs font-mono">python api.py</code>.
          </p>

          {intentos > 0 && (
            <div className="mt-3">
              <div className="mb-1.5 flex items-center justify-between text-xs text-muted">
                <span className="flex items-center gap-1.5 font-medium text-heading">
                  <RefreshCw className="h-3.5 w-3.5 animate-spin text-brand" />
                  Reintentando automáticamente (intento {intentos})…
                </span>
                <span className="text-[11px]">Reanudación en curso</span>
              </div>
              <div className="h-1.5 w-full overflow-hidden rounded-full bg-surface-soft">
                <div
                  className="h-full bg-gradient-to-r from-brand to-sky-500 transition-all duration-500"
                  style={{ width: `${Math.min(intentos * 20, 95)}%` }}
                />
              </div>
            </div>
          )}

          <p className="mt-2 truncate font-mono text-xs text-muted" title={error}>
            Detalle: {error}
          </p>
        </div>
        <button
          onClick={onReintentar}
          aria-label="Reintentar conexión ahora"
          className="btn-ghost flex-shrink-0 !py-1.5 text-sm"
        >
          Reintentar
        </button>
      </div>
    </div>
  );
}

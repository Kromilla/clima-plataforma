/**
 * Fija la capital monitoreada más cercana al GPS del navegador.
 */
import { LocateFixed, Loader2 } from 'lucide-react';
import { useLugar } from '../LugarContext';
import { useGeolocalizacion } from '../useGeolocalizacion';

export default function BotonGps() {
  const { setLugarId } = useLugar();
  const { cargando, error, ubicarme } = useGeolocalizacion();

  async function onClick() {
    const cercano = await ubicarme();
    if (cercano) setLugarId(cercano.id);
  }

  return (
    <div className="relative">
      <button
        type="button"
        onClick={() => void onClick()}
        disabled={cargando}
        className="grid h-11 w-11 place-items-center rounded-xl border border-line text-muted
                   transition-colors hover:bg-surface-soft hover:text-heading disabled:opacity-60"
        title="Usar mi ubicación"
        aria-label="Usar mi ubicación"
      >
        {cargando
          ? <Loader2 className="h-[18px] w-[18px] animate-spin" />
          : <LocateFixed className="h-[18px] w-[18px]" />}
      </button>
      {error && (
        <p className="absolute right-0 top-full z-30 mt-1 w-56 rounded-lg border border-line
                      bg-surface px-2 py-1.5 text-xs text-amber-600 shadow-md dark:text-amber-400">
          {error}
        </p>
      )}
    </div>
  );
}
/**
 * Una sola petición GET /api/bot para todo el dashboard.
 */
import { createContext, useCallback, useContext, useMemo, type ReactNode } from 'react';
import { fetchBotInfo, postMetricEvent, type InfoBot } from './api';
import { useFetch } from './useFetch';
import { urlTelegramConCiudad } from './telegramLink';

const URL_OVERRIDE = (import.meta.env.VITE_TELEGRAM_BOT_URL ?? '').trim();

type BotInfoContextValue = {
  info: InfoBot | null;
  cargando: boolean;
  urlParaCiudad: (lugarId?: string | null) => string | null;
  registrarClickCta: () => void;
};

const BotInfoContext = createContext<BotInfoContextValue | null>(null);

export function BotInfoProvider({ children }: { children: ReactNode }) {
  const { datos, cargando } = useFetch(() => fetchBotInfo(), [], { intervaloMs: 0 });

  const baseUrl = useMemo(() => {
    if (URL_OVERRIDE) return URL_OVERRIDE;
    if (datos?.disponible && datos.url) return datos.url;
    return null;
  }, [datos]);

  const urlParaCiudad = useCallback(
    (lugarId?: string | null) => (baseUrl ? urlTelegramConCiudad(baseUrl, lugarId) : null),
    [baseUrl],
  );

  const registrarClickCta = useCallback(() => {
    void postMetricEvent('cta_click').catch(() => {});
  }, []);

  const value = useMemo(
    () => ({
      info: datos,
      cargando,
      urlParaCiudad,
      registrarClickCta,
    }),
    [datos, cargando, urlParaCiudad, registrarClickCta],
  );

  return <BotInfoContext.Provider value={value}>{children}</BotInfoContext.Provider>;
}

export function useBotInfo() {
  const ctx = useContext(BotInfoContext);
  if (!ctx) {
    throw new Error('useBotInfo debe usarse dentro de BotInfoProvider');
  }
  return ctx;
}
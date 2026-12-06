/**
 * Bloque breve de CTA a Telegram (misma lógica que HeroBot).
 */
import { Send } from 'lucide-react';
import { fetchBotInfo, postMetricEvent } from '../api';
import { useFetch } from '../useFetch';
import { urlTelegramConCiudad } from '../telegramLink';

const URL_OVERRIDE = (import.meta.env.VITE_TELEGRAM_BOT_URL ?? '').trim();

export default function AlertasTelegram({ lugarId }: { lugarId?: string | null }) {
  const { datos } = useFetch(() => fetchBotInfo(), [], { intervaloMs: 0 });

  const base =
    URL_OVERRIDE ||
    (datos?.disponible && datos.url ? datos.url : null);
  const urlBot = base ? urlTelegramConCiudad(base, lugarId) : null;

  if (!urlBot) return null;

  return (
    <section
      className="mt-6 rounded-2xl border border-line bg-surface/80 px-5 py-4 sm:px-6"
      aria-label="Alertas por Telegram"
    >
      <p className="text-sm leading-relaxed text-body sm:text-base">
        <span className="font-medium text-heading">Alertas en Telegram.</span>{' '}
        Te avisamos si sube el PM2.5 o hay focos de calor cerca de tu ciudad.
      </p>
      <a
        href={urlBot}
        target="_blank"
        rel="noopener noreferrer"
        className="btn-primary mt-3"
        onClick={() => void postMetricEvent('cta_click').catch(() => {})}
      >
        <Send className="h-4 w-4" aria-hidden />
        Abrir bot
      </a>
    </section>
  );
}
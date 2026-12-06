/**
 * HeroBot — primera impresión en la home: marca, una frase y CTA al bot.
 * El link viene de GET /api/bot (username público) o de VITE_TELEGRAM_BOT_URL.
 * Si hay ciudad activa, el deep link abre el bot con ?start=<lugar_id>.
 */
import { Send, LayoutDashboard } from 'lucide-react';
import { fetchBotInfo } from '../api';
import { useFetch } from '../useFetch';

const URL_OVERRIDE = (import.meta.env.VITE_TELEGRAM_BOT_URL ?? '').trim();

function urlConCiudad(base: string, lugarId: string | null | undefined): string {
  if (!lugarId) return base;
  // Payload de Telegram: A-Za-z0-9_- (nuestros ids de ciudad cumplen).
  const sep = base.includes('?') ? '&' : '?';
  return `${base}${sep}start=${encodeURIComponent(lugarId)}`;
}

export default function HeroBot({ lugarId }: { lugarId?: string | null }) {
  const { datos } = useFetch(() => fetchBotInfo(), [], { intervaloMs: 0 });

  const base =
    URL_OVERRIDE ||
    (datos?.disponible && datos.url ? datos.url : null);
  const urlBot = base ? urlConCiudad(base, lugarId) : null;
  const username = datos?.username ? `@${datos.username}` : null;

  return (
    <section
      className="relative mb-8 overflow-hidden rounded-3xl border border-line
                 bg-gradient-to-br from-brand/15 via-surface to-sky-500/10
                 px-6 py-8 sm:px-10 sm:py-10"
      aria-label="Presentación de ClimaBot"
    >
      <div
        className="pointer-events-none absolute -right-16 -top-20 h-56 w-56 rounded-full
                   bg-brand/20 blur-3xl"
        aria-hidden
      />
      <div
        className="pointer-events-none absolute -bottom-24 -left-10 h-48 w-48 rounded-full
                   bg-sky-400/15 blur-3xl"
        aria-hidden
      />

      <p className="relative font-display text-3xl font-extrabold tracking-tight text-heading
                    sm:text-4xl">
        ClimaBot
      </p>
      <p className="relative mt-3 max-w-xl text-base leading-relaxed text-body sm:text-lg">
        Calidad del aire, incendios y clima en Colombia — alertas por Telegram
        y dashboard con datos abiertos. Sin fingir frescura.
      </p>

      <div className="relative mt-6 flex flex-wrap items-center gap-3">
        {urlBot ? (
          <a
            href={urlBot}
            target="_blank"
            rel="noopener noreferrer"
            className="btn-primary"
          >
            <Send className="h-4 w-4" aria-hidden />
            Abrir bot en Telegram
            {username && (
              <span className="hidden font-normal opacity-90 sm:inline">{username}</span>
            )}
          </a>
        ) : (
          <span className="btn-ghost cursor-default opacity-70" title="El backend aún no publicó el link del bot">
            <Send className="h-4 w-4" aria-hidden />
            Bot de Telegram (conectando…)
          </span>
        )}
        <a href="#datos-aire" className="btn-ghost">
          <LayoutDashboard className="h-4 w-4" aria-hidden />
          Ver datos ahora
        </a>
      </div>
    </section>
  );
}

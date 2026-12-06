/**
 * HeroBot — primera impresión en la home: marca, una frase y CTA al bot.
 */
import { Send, LayoutDashboard } from 'lucide-react';
import { useBotInfo } from '../BotInfoProvider';

export default function HeroBot({ lugarId }: { lugarId?: string | null }) {
  const { urlParaCiudad, registrarClickCta, info, cargando } = useBotInfo();
  const urlBot = urlParaCiudad(lugarId);
  const username = info?.username ? `@${info.username}` : null;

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
            onClick={registrarClickCta}
          >
            <Send className="h-4 w-4" aria-hidden />
            Abrir bot en Telegram
            {username && (
              <span className="hidden font-normal opacity-90 sm:inline">{username}</span>
            )}
          </a>
        ) : (
          <span
            className="btn-ghost cursor-default opacity-70"
            title="El backend aún no publicó el link del bot"
          >
            <Send className="h-4 w-4" aria-hidden />
            {cargando ? 'Bot de Telegram (conectando…)' : 'Bot de Telegram (no disponible)'}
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
/**
 * Bloque breve de CTA a Telegram.
 */
import { Send } from 'lucide-react';
import { useBotInfo } from '../BotInfoProvider';

interface Props {
  lugarId?: string | null;
  /** Mensaje contextual (p. ej. incendios). */
  descripcion?: string;
}

export default function AlertasTelegram({ lugarId, descripcion }: Props) {
  const { urlParaCiudad, registrarClickCta } = useBotInfo();
  const urlBot = urlParaCiudad(lugarId);

  if (!urlBot) return null;

  const texto =
    descripcion ??
    'Te avisamos si sube el PM2.5 o hay focos de calor cerca de tu ciudad.';

  return (
    <section
      className="mt-6 rounded-2xl border border-line bg-surface/80 px-5 py-4 sm:px-6"
      aria-label="Alertas por Telegram"
    >
      <p className="text-sm leading-relaxed text-body sm:text-base">
        <span className="font-medium text-heading">Alertas en Telegram.</span> {texto}
      </p>
      <a
        href={urlBot}
        target="_blank"
        rel="noopener noreferrer"
        className="btn-primary mt-3"
        onClick={registrarClickCta}
      >
        <Send className="h-4 w-4" aria-hidden />
        Abrir bot
      </a>
    </section>
  );
}
/**
 * BotonCompartir — Web Share / clipboard para difundir el aire de la ciudad.
 */
import { useState } from 'react';
import { Share2, Check } from 'lucide-react';
import { postMetricEvent } from '../api';

interface Props {
  texto: string;
  titulo?: string;
}

export default function BotonCompartir({ texto, titulo = 'ClimaBot' }: Props) {
  const [copiado, setCopiado] = useState(false);

  async function compartir() {
    void postMetricEvent('share').catch(() => {});
    const url = typeof window !== 'undefined' ? window.location.href : '';
    const payload = url ? `${texto}\n\n${url}` : texto;

    if (typeof navigator !== 'undefined' && navigator.share) {
      try {
        await navigator.share({ title: titulo, text: texto, url: url || undefined });
        return;
      } catch {
        // Usuario canceló o share no disponible → clipboard.
      }
    }

    try {
      await navigator.clipboard.writeText(payload);
      setCopiado(true);
      setTimeout(() => setCopiado(false), 2200);
    } catch {
      // Sin clipboard: no hay fallback ruidoso.
    }
  }

  return (
    <button
      type="button"
      onClick={() => void compartir()}
      className="btn-ghost"
      aria-label="Compartir calidad del aire"
    >
      {copiado ? <Check className="h-4 w-4" aria-hidden /> : <Share2 className="h-4 w-4" aria-hidden />}
      {copiado ? '¡Copiado!' : 'Compartir'}
    </button>
  );
}

import { useState, useCallback, useMemo } from 'react';
import { HelpCircle, CheckCircle2, XCircle, Share2, RotateCcw, ChevronRight } from 'lucide-react';
import PageHeader from '../components/PageHeader';
import AvisoBackend from '../components/AvisoBackend';
import { useFetch } from '../useFetch';
import {
  evaluarQuiz,
  fetchQuiz,
  type PreguntaQuiz,
  type ResultadoPreguntaQuiz,
  type ResultadoQuiz,
} from '../api';

async function compartirResultado(resultado: ResultadoQuiz): Promise<boolean> {
  const texto = `Hice el Quiz de ClimaBot y saqué ${resultado.puntaje}/${resultado.total} — nivel "${resultado.nivel}" ${resultado.insignia}. ¿Cuánto sabes tú sobre el clima?`;
  if (navigator.share) {
    try {
      await navigator.share({ text: texto });
      return false;
    } catch {
      return false;
    }
  }
  try {
    await navigator.clipboard.writeText(texto);
    return true;
  } catch {
    return false;
  }
}

function BarraProgreso({ actual, total }: { actual: number; total: number }) {
  return (
    <div className="mb-6">
      <div className="mb-1 flex justify-between text-xs text-muted">
        <span>Pregunta {actual} de {total}</span>
        <span>{Math.round((actual / total) * 100)}%</span>
      </div>
      <div className="h-2 overflow-hidden rounded-full bg-surface-soft">
        <div
          className="h-full bg-brand transition-all duration-500"
          style={{ width: `${(actual / total) * 100}%` }}
          role="progressbar"
          aria-valuenow={actual}
          aria-valuemin={0}
          aria-valuemax={total}
        />
      </div>
    </div>
  );
}

function TarjetaPregunta({
  pregunta,
  indice,
  total,
  enviando,
  onResponder,
}: {
  pregunta: PreguntaQuiz;
  indice: number;
  total: number;
  enviando: boolean;
  onResponder: (opcionId: string) => void;
}) {
  return (
    <div className="card card-pad animate-fade-up">
      <BarraProgreso actual={indice + 1} total={total} />

      <div className="mb-1 flex items-center gap-2">
        <div className="grid h-8 w-8 flex-shrink-0 place-items-center rounded-lg bg-brand/10">
          <HelpCircle className="h-4 w-4 text-brand" />
        </div>
        <span className="text-xs font-semibold uppercase tracking-wider text-muted">
          Pregunta {indice + 1}
        </span>
      </div>

      <h2 className="mt-3 text-lg font-semibold leading-snug text-heading">
        {pregunta.texto}
      </h2>

      <div className="mt-5 space-y-3" role="group" aria-label={`Opciones pregunta ${indice + 1}`}>
        {pregunta.opciones.map((opcion) => (
          <button
            key={opcion.id}
            onClick={() => onResponder(opcion.id)}
            disabled={enviando}
            className="group flex w-full items-center gap-3 rounded-xl border border-line
                       bg-surface-soft px-4 py-3.5 text-left text-sm font-medium text-body
                       transition-all hover:border-brand/40 hover:bg-brand/5 hover:text-heading
                       focus:outline-none focus-visible:ring-2 focus-visible:ring-brand/50
                       disabled:cursor-wait disabled:opacity-60"
            aria-label={`Opción ${opcion.id.toUpperCase()}: ${opcion.texto}`}
          >
            <span className="grid h-7 w-7 flex-shrink-0 place-items-center rounded-lg
                             bg-surface text-xs font-bold text-muted
                             ring-1 ring-line group-hover:ring-brand/40">
              {opcion.id.toUpperCase()}
            </span>
            <span>{opcion.texto}</span>
          </button>
        ))}
      </div>
    </div>
  );
}

function TarjetaResultadoPregunta({ r, idx }: { r: ResultadoPreguntaQuiz; idx: number }) {
  const [expandido, setExpandido] = useState(false);

  return (
    <div className={`rounded-xl border p-4 ${r.es_correcta ? 'border-emerald-500/30 bg-emerald-500/5' : 'border-red-500/30 bg-red-500/5'}`}>
      <div className="flex items-start gap-3">
        <div className="mt-0.5 flex-shrink-0">
          {r.es_correcta
            ? <CheckCircle2 className="h-5 w-5 text-emerald-600 dark:text-emerald-400" />
            : <XCircle className="h-5 w-5 text-red-500 dark:text-red-400" />
          }
        </div>
        <div className="min-w-0 flex-1">
          <p className="text-sm font-medium text-heading">{idx + 1}. {r.texto}</p>

          {!r.es_correcta && (
            <p className="mt-1 text-xs text-muted">
              Tu respuesta: <span className="text-red-600 dark:text-red-400">{r.opcion_elegida_texto ?? 'Sin responder'}</span>
            </p>
          )}
          <p className="mt-0.5 text-xs text-muted">
            {r.es_correcta ? 'Correcto: ' : 'Respuesta correcta: '}
            <span className="text-emerald-700 dark:text-emerald-300">{r.opcion_correcta_texto}</span>
          </p>

          <button
            onClick={() => setExpandido(!expandido)}
            className="mt-2 flex items-center gap-1 text-xs text-brand hover:underline"
            aria-expanded={expandido}
          >
            {expandido ? 'Ocultar explicación' : 'Ver explicación'}
            <ChevronRight className={`h-3 w-3 transition-transform ${expandido ? 'rotate-90' : ''}`} />
          </button>

          {expandido && (
            <div className="mt-2 space-y-2 animate-fade-up">
              <p className="text-xs leading-relaxed text-body">{r.explicacion}</p>
              <p className="rounded-lg bg-surface-soft px-3 py-2 text-xs leading-relaxed text-muted">
                <em>{r.dato_curioso}</em>
              </p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function PantallaResultados({
  resultado,
  onReiniciar,
}: {
  resultado: ResultadoQuiz;
  onReiniciar: () => void;
}) {
  const [copiado, setCopiado] = useState(false);

  const colorNivel =
    resultado.puntaje === 10 ? 'text-yellow-500' :
    resultado.puntaje >= 8  ? 'text-emerald-600 dark:text-emerald-400' :
    resultado.puntaje >= 6  ? 'text-teal-600 dark:text-teal-400' :
    resultado.puntaje >= 4  ? 'text-amber-600 dark:text-amber-400' :
    'text-muted';

  const handleCompartir = () => {
    void compartirResultado(resultado).then((ok) => {
      if (!ok) return;
      setCopiado(true);
      setTimeout(() => setCopiado(false), 2500);
    });
  };

  return (
    <div className="animate-fade-up space-y-6">
      <div className="card card-pad text-center">
        <div className="text-5xl">{resultado.insignia}</div>
        <h2 className="mt-3 font-display text-2xl font-bold text-heading">
          {resultado.puntaje} / {resultado.total}
        </h2>
        <p className={`mt-1 text-lg font-semibold ${colorNivel}`}>{resultado.nivel}</p>

        <div className="mx-auto mt-4 h-3 w-48 overflow-hidden rounded-full bg-surface-soft">
          <div
            className="h-full bg-brand transition-all duration-700"
            style={{ width: `${resultado.porcentaje}%` }}
          />
        </div>
        <p className="mt-2 text-sm text-muted">{resultado.porcentaje.toFixed(0)}% de respuestas correctas</p>

        <div className="mt-6 flex justify-center gap-3">
          <button
            onClick={onReiniciar}
            className="btn-ghost"
            aria-label="Reiniciar quiz"
          >
            <RotateCcw className="h-4 w-4" />
            Intentar de nuevo
          </button>
          <button
            onClick={handleCompartir}
            className="btn-primary"
            aria-label="Compartir resultado"
          >
            <Share2 className="h-4 w-4" />
            {copiado ? '¡Copiado!' : 'Compartir'}
          </button>
        </div>
      </div>

      <div className="card card-pad">
        <h3 className="mb-4 text-base font-semibold text-heading">Detalle</h3>
        <div className="space-y-3">
          {resultado.resultados.map((r, i) => (
            <TarjetaResultadoPregunta key={r.pregunta_id} r={r} idx={i} />
          ))}
        </div>
      </div>
    </div>
  );
}

export default function Quiz() {
  const [indice, setIndice] = useState(0);
  const [respuestas, setRespuestas] = useState<Record<number, string>>({});
  const [resultado, setResultado] = useState<ResultadoQuiz | null>(null);
  const [enviando, setEnviando] = useState(false);
  const [errorEnvio, setErrorEnvio] = useState<string | null>(null);

  const { datos, error, cargando, recargar, intentos } = useFetch(
    () => fetchQuiz(),
    [],
    { intervaloMs: 0 },
  );
  const preguntas = useMemo(() => datos?.preguntas ?? [], [datos?.preguntas]);

  const enviar = useCallback(async (finales: Record<number, string>) => {
    setEnviando(true);
    setErrorEnvio(null);
    try {
      setResultado(await evaluarQuiz(finales));
    } catch (exc) {
      setErrorEnvio(exc instanceof Error ? exc.message : 'No se pudo evaluar el quiz');
    } finally {
      setEnviando(false);
    }
  }, []);

  const handleResponder = useCallback(
    (opcionId: string) => {
      const preguntaActual = preguntas[indice];
      if (!preguntaActual || enviando) return;
      const nuevasRespuestas = { ...respuestas, [preguntaActual.id]: opcionId };
      setRespuestas(nuevasRespuestas);

      if (indice < preguntas.length - 1) {
        setIndice((i) => i + 1);
      } else {
        void enviar(nuevasRespuestas);
      }
    },
    [indice, respuestas, preguntas, enviando, enviar],
  );

  const reiniciar = useCallback(() => {
    setIndice(0);
    setRespuestas({});
    setResultado(null);
    setErrorEnvio(null);
  }, []);

  return (
    <div>
      <PageHeader
        titulo="Quiz de clima"
        subtitulo="10 preguntas sobre aire, energía y sostenibilidad"
      />

      <div className="mx-auto max-w-2xl">
        {error && !datos && (
          <AvisoBackend error={error} intentos={intentos} onReintentar={recargar} />
        )}
        {errorEnvio && (
          <div className="mb-4">
            <AvisoBackend error={errorEnvio} intentos={0} onReintentar={() => void enviar(respuestas)} />
          </div>
        )}
        {resultado ? (
          <PantallaResultados resultado={resultado} onReiniciar={reiniciar} />
        ) : cargando && preguntas.length === 0 ? (
          <div className="card card-pad">
            <div className="skeleton h-40 w-full" />
          </div>
        ) : preguntas[indice] ? (
          <TarjetaPregunta
            pregunta={preguntas[indice]}
            indice={indice}
            total={preguntas.length}
            enviando={enviando}
            onResponder={handleResponder}
          />
        ) : null}
      </div>
    </div>
  );
}

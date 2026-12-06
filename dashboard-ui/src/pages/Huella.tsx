import { useState, useCallback, useEffect } from 'react';
import {
  Car, Plane, Home, Utensils,
  Leaf, TreeDeciduous, ArrowRight, RotateCcw, Download,
} from 'lucide-react';
import PageHeader from '../components/PageHeader';
import AvisoBackend from '../components/AvisoBackend';
import {
  calcularHuella,
  type EntradaHuella,
  type ResultadoHuella,
} from '../api';

type Desglose = ResultadoHuella['desglose'];

// ---------------------------------------------------------------------------
// Estado inicial
// ---------------------------------------------------------------------------

const ENTRADA_INICIAL: EntradaHuella = {
  km_auto_gasolina: 0, km_auto_diesel: 0, km_auto_hibrido: 0, km_auto_electrico: 0,
  km_moto: 0, km_bus: 0, km_metro_mio: 0,
  km_vuelos_cortos: 0, km_vuelos_largos: 0,
  kwh_electricidad_mes: 130, personas_hogar: 4, m3_gas_mes: 0,
  tipo_dieta: 'carnivor_medio', nivel_consumo: 'medio',
};

// ---------------------------------------------------------------------------
// Helpers UI
// ---------------------------------------------------------------------------

function NumberInput({
  label, value, onChange, unit = 'km/año', min = 0,
}: {
  label: string; value: number; onChange: (v: number) => void; unit?: string; min?: number;
}) {
  // Draft en texto: permite escribir "1." o "0.5" sin que React recorte el punto.
  const [draft, setDraft] = useState(() => (value === 0 ? '' : String(value)));

  useEffect(() => {
    const parsed = draft === '' || draft === '.' ? 0 : Number(draft);
    if (!Number.isNaN(parsed) && parsed === value) return;
    setDraft(value === 0 ? '' : String(value));
  }, [value]); // eslint-disable-line react-hooks/exhaustive-deps -- solo reacciona a resets del padre

  return (
    <label className="flex flex-col gap-1">
      <span className="text-xs text-muted">{label}</span>
      <div className="flex items-center gap-2 rounded-xl border border-line bg-surface-soft px-3 py-2 transition-colors focus-within:border-brand/50">
        <input
          type="text"
          inputMode="decimal"
          value={draft}
          onChange={(e) => {
            const raw = e.target.value.replace(',', '.');
            if (raw !== '' && !/^\d*\.?\d*$/.test(raw)) return;
            setDraft(raw);
            if (raw === '' || raw === '.') {
              onChange(min);
              return;
            }
            const n = Number(raw);
            if (!Number.isNaN(n)) onChange(Math.max(min, n));
          }}
          className="w-full bg-transparent text-sm text-heading placeholder:text-muted focus:outline-none"
          placeholder="0"
          aria-label={label}
        />
        <span className="flex-shrink-0 text-xs text-muted">{unit}</span>
      </div>
    </label>
  );
}

function SelectInput({
  label, value, onChange, options,
}: {
  label: string; value: string; onChange: (v: string) => void;
  options: { value: string; label: string }[];
}) {
  return (
    <label className="flex flex-col gap-1">
      <span className="text-xs text-muted">{label}</span>
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="field"
        aria-label={label}
      >
        {options.map((o) => (
          <option key={o.value} value={o.value}>{o.label}</option>
        ))}
      </select>
    </label>
  );
}

const ETIQUETAS_CATEGORIAS: Record<keyof Desglose, string> = {
  transporte_personal: '🚗 Transporte',
  vuelos: '✈️ Vuelos',
  hogar: '🏠 Hogar',
  dieta: '🥩 Dieta',
  bienes_servicios: '🛍️ Bienes',
};

const COLORES_CATEGORIAS: Record<keyof Desglose, string> = {
  transporte_personal: 'bg-sky-500',
  vuelos: 'bg-violet-500',
  hogar: 'bg-amber-500',
  dieta: 'bg-rose-500',
  bienes_servicios: 'bg-teal-500',
};

// ---------------------------------------------------------------------------
// Panel de resultados
// ---------------------------------------------------------------------------

function PanelResultados({
  resultado,
  onReset,
}: {
  resultado: ResultadoHuella;
  onReset: () => void;
}) {
  const { vs_colombia, equivalencias } = resultado.comparacion;
  const comparTexto =
    vs_colombia < 0.8 ? 'Estás por debajo del promedio colombiano 🌿' :
    vs_colombia < 1.2 ? 'Estás cerca del promedio colombiano 🟡' :
    vs_colombia < 2.0 ? 'Estás por encima del promedio colombiano ⚠️' :
    'Estás muy por encima del promedio colombiano 🔴';

  const colorTotal =
    resultado.total_tco2 < 2 ? 'text-emerald-600 dark:text-emerald-400' :
    resultado.total_tco2 < 4 ? 'text-amber-600 dark:text-amber-400' :
    'text-red-600 dark:text-red-400';

  function exportar() {
    const limpiar = (s: string) => s.replace(/[^\p{L}\p{N}\s/%().,-]/gu, '').trim();
    const escaparCsv = (celda: string) => `"${celda.replace(/"/g, '""')}"`;
    const filas = [
      ['Categoría', 'tCO2eq/año', '%'],
      ...Object.entries(resultado.desglose).map(([k, v]) => [
        limpiar(ETIQUETAS_CATEGORIAS[k as keyof Desglose]),
        v.toFixed(3),
        resultado.porcentajes[k as keyof Desglose].toFixed(1) + '%',
      ]),
      ['TOTAL', resultado.total_tco2.toFixed(2), '100%'],
    ];
    const csv = '\ufeff' + filas.map((r) => r.map(escaparCsv).join(',')).join('\r\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'mi_huella_carbono.csv';
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  return (
    <div className="animate-fade-up space-y-4">
      {/* Total */}
      <div className="card card-pad text-center">
        <p className="text-sm text-muted">Tu huella de carbono estimada</p>
        <p className={`mt-1 font-display text-5xl font-bold ${colorTotal}`}>
          {resultado.total_tco2.toFixed(1)}
        </p>
        <p className="text-base text-muted">tCO₂eq / año</p>
        <p className="mt-2 text-sm font-medium text-body">{comparTexto}</p>
        <p className="mt-0.5 text-xs text-muted">
          Promedio colombiano: {resultado.comparacion.promedio_colombia} tCO₂eq/año
        </p>

        <div className="mt-5 flex justify-center gap-3">
          <button onClick={onReset} className="btn-ghost" aria-label="Recalcular">
            <RotateCcw className="h-4 w-4" />
            Recalcular
          </button>
          <button onClick={exportar} className="btn-primary" aria-label="Descargar CSV">
            <Download className="h-4 w-4" />
            Descargar CSV
          </button>
        </div>
      </div>

      {/* Desglose */}
      <div className="card card-pad">
        <h3 className="mb-4 text-base font-semibold text-heading">Desglose por categoría</h3>
        <div className="space-y-3">
          {(Object.keys(resultado.desglose) as (keyof Desglose)[]).map((k) => (
            <div key={k}>
              <div className="mb-1 flex justify-between text-sm">
                <span className="text-body">{ETIQUETAS_CATEGORIAS[k]}</span>
                <span className="tabular-nums text-heading">
                  {resultado.desglose[k].toFixed(2)} t
                  <span className="ml-1 text-xs text-muted">({resultado.porcentajes[k].toFixed(0)}%)</span>
                </span>
              </div>
              <div className="h-2 overflow-hidden rounded-full bg-surface-soft">
                <div
                  className={`h-full ${COLORES_CATEGORIAS[k]} transition-all duration-700`}
                  style={{ width: `${resultado.porcentajes[k]}%` }}
                />
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Equivalencias */}
      <div className="card card-pad">
        <h3 className="mb-4 text-base font-semibold text-heading">¿Qué significa?</h3>
        <div className="grid gap-3 sm:grid-cols-3">
          {[
            {
              icono: <Car className="h-5 w-5" />,
              valor: equivalencias.km_auto_gasolina.toLocaleString(),
              etiqueta: 'km en auto a gasolina',
            },
            {
              icono: <TreeDeciduous className="h-5 w-5" />,
              valor: equivalencias.arboles_absorcion_anual.toLocaleString(),
              etiqueta: 'árboles necesarios para absorberlo en 1 año',
            },
            {
              icono: <Plane className="h-5 w-5" />,
              valor: equivalencias.vuelta_bogota_sm > 0 ? equivalencias.vuelta_bogota_sm.toLocaleString() : '<1',
              etiqueta: 'vuelos Bogotá ↔ Santa Marta (ida y vuelta)',
            },
          ].map((eq) => (
            <div key={eq.etiqueta} className="tile text-center">
              <div className="mx-auto mb-2 grid h-10 w-10 place-items-center rounded-xl bg-brand/10 text-brand">
                {eq.icono}
              </div>
              <p className="font-display text-xl font-bold text-heading">{eq.valor}</p>
              <p className="mt-0.5 text-xs text-muted">{eq.etiqueta}</p>
            </div>
          ))}
        </div>
      </div>

      {resultado.tips.length > 0 && (
        <div className="card card-pad">
          <h3 className="mb-3 text-base font-semibold text-heading">Qué bajaría más tu huella</h3>
          <ul className="space-y-2 text-sm leading-relaxed text-body">
            {resultado.tips.map((tip) => (
              <li key={tip}>{tip}</li>
            ))}
          </ul>
        </div>
      )}

      {/* Nota de transparencia */}
      <p className="px-1 text-xs leading-relaxed text-muted">
        ⚠️ Estimación educativa basada en factores promedio EPA/DEFRA/UPME. Los resultados individuales
        pueden variar. No usar para compensación de carbono oficial.
      </p>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Formulario
// ---------------------------------------------------------------------------

function Formulario({
  entrada,
  onChange,
  onCalcular,
  calculando,
}: {
  entrada: EntradaHuella;
  onChange: (campo: keyof EntradaHuella, valor: number | string) => void;
  onCalcular: () => void;
  calculando: boolean;
}) {
  return (
    <div className="space-y-4">
      {/* Transporte personal */}
      <div className="card card-pad">
        <div className="mb-4 flex items-center gap-2">
          <div className="grid h-9 w-9 place-items-center rounded-xl bg-sky-500/15">
            <Car className="h-5 w-5 text-sky-600 dark:text-sky-400" />
          </div>
          <h2 className="text-base font-semibold text-heading">Transporte personal</h2>
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          <NumberInput label="Auto gasolina" value={entrada.km_auto_gasolina} onChange={(v) => onChange('km_auto_gasolina', v)} />
          <NumberInput label="Auto diésel" value={entrada.km_auto_diesel} onChange={(v) => onChange('km_auto_diesel', v)} />
          <NumberInput label="Auto híbrido" value={entrada.km_auto_hibrido} onChange={(v) => onChange('km_auto_hibrido', v)} />
          <NumberInput label="Auto eléctrico" value={entrada.km_auto_electrico} onChange={(v) => onChange('km_auto_electrico', v)} />
          <NumberInput label="Moto" value={entrada.km_moto} onChange={(v) => onChange('km_moto', v)} />
          <NumberInput label="Bus / colectivo" value={entrada.km_bus} onChange={(v) => onChange('km_bus', v)} />
          <NumberInput label="Metro / MIO / Transmilenio" value={entrada.km_metro_mio} onChange={(v) => onChange('km_metro_mio', v)} />
        </div>
      </div>

      {/* Vuelos */}
      <div className="card card-pad">
        <div className="mb-4 flex items-center gap-2">
          <div className="grid h-9 w-9 place-items-center rounded-xl bg-violet-500/15">
            <Plane className="h-5 w-5 text-violet-600 dark:text-violet-400" />
          </div>
          <h2 className="text-base font-semibold text-heading">Vuelos</h2>
        </div>
        <p className="mb-3 text-xs text-muted">Suma ida + vuelta de todos tus vuelos en el año.</p>
        <div className="grid gap-3 sm:grid-cols-2">
          <NumberInput label="Vuelos cortos (< 1500 km por tramo)" value={entrada.km_vuelos_cortos} onChange={(v) => onChange('km_vuelos_cortos', v)} />
          <NumberInput label="Vuelos largos (≥ 1500 km por tramo)" value={entrada.km_vuelos_largos} onChange={(v) => onChange('km_vuelos_largos', v)} />
        </div>
      </div>

      {/* Hogar */}
      <div className="card card-pad">
        <div className="mb-4 flex items-center gap-2">
          <div className="grid h-9 w-9 place-items-center rounded-xl bg-amber-500/15">
            <Home className="h-5 w-5 text-amber-600 dark:text-amber-400" />
          </div>
          <h2 className="text-base font-semibold text-heading">Hogar</h2>
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          <NumberInput label="Electricidad del hogar" unit="kWh/mes" value={entrada.kwh_electricidad_mes} onChange={(v) => onChange('kwh_electricidad_mes', v)} />
          <NumberInput label="Personas en el hogar" unit="personas" min={1} value={entrada.personas_hogar} onChange={(v) => onChange('personas_hogar', v)} />
          <NumberInput label="Gas natural" unit="m³/mes" value={entrada.m3_gas_mes} onChange={(v) => onChange('m3_gas_mes', v)} />
        </div>
        <p className="mt-2 text-xs text-muted">
          La factura eléctrica se divide entre las personas del hogar para calcular tu parte individual.
        </p>
      </div>

      {/* Dieta y consumo */}
      <div className="card card-pad">
        <div className="mb-4 flex items-center gap-2">
          <div className="grid h-9 w-9 place-items-center rounded-xl bg-rose-500/15">
            <Utensils className="h-5 w-5 text-rose-600 dark:text-rose-400" />
          </div>
          <h2 className="text-base font-semibold text-heading">Dieta y consumo</h2>
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          <SelectInput
            label="Tipo de dieta"
            value={entrada.tipo_dieta}
            onChange={(v) => onChange('tipo_dieta', v)}
            options={[
              { value: 'carnivor_alto', label: '🥩 Alta en carne (> 100g/día)' },
              { value: 'carnivor_medio', label: '🍖 Media en carne (50-100g/día)' },
              { value: 'carnivor_bajo', label: '🥗 Baja en carne (< 50g/día)' },
              { value: 'pescatariano', label: '🐟 Pescatariana' },
              { value: 'vegetariano', label: '🥦 Vegetariana' },
              { value: 'vegano', label: '🌱 Vegana' },
            ]}
          />
          <SelectInput
            label="Nivel de consumo (ropa, electrónicos, etc.)"
            value={entrada.nivel_consumo}
            onChange={(v) => onChange('nivel_consumo', v)}
            options={[
              { value: 'bajo', label: '✂️ Bajo — compro poco, reutilizo' },
              { value: 'medio', label: '🛒 Medio — consumo promedio' },
              { value: 'alto', label: '🛍️ Alto — compro frecuentemente' },
            ]}
          />
        </div>
      </div>

      <button
        onClick={onCalcular}
        disabled={calculando}
        className="btn-primary w-full py-3 text-base disabled:cursor-wait disabled:opacity-60"
        aria-label="Calcular mi huella de carbono"
      >
        <Leaf className="h-5 w-5" />
        {calculando ? 'Calculando…' : 'Calcular mi huella'}
        <ArrowRight className="h-4 w-4" />
      </button>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Página principal
// ---------------------------------------------------------------------------

export default function Huella() {
  const [entrada, setEntrada] = useState<EntradaHuella>(ENTRADA_INICIAL);
  const [resultado, setResultado] = useState<ResultadoHuella | null>(null);
  const [calculando, setCalculando] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleChange = useCallback(
    (campo: keyof EntradaHuella, valor: number | string) => {
      setEntrada((prev) => ({ ...prev, [campo]: valor }));
    },
    [],
  );

  const calcular = useCallback(async () => {
    setCalculando(true);
    setError(null);
    try {
      setResultado(await calcularHuella(entrada));
      window.scrollTo({ top: 0, behavior: 'smooth' });
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : 'No se pudo calcular la huella');
    } finally {
      setCalculando(false);
    }
  }, [entrada]);

  const reset = useCallback(() => {
    setResultado(null);
    setEntrada(ENTRADA_INICIAL);
  }, []);

  return (
    <div>
      <PageHeader
        titulo="Calculadora de huella"
        subtitulo="Estima tus emisiones de CO₂ anuales"
      />

      <div className="mx-auto max-w-2xl">
        {error && (
          <div className="mb-4">
            <AvisoBackend error={error} intentos={0} onReintentar={() => void calcular()} />
          </div>
        )}
        {resultado ? (
          <PanelResultados resultado={resultado} onReset={reset} />
        ) : (
          <Formulario
            entrada={entrada}
            onChange={handleChange}
            onCalcular={() => void calcular()}
            calculando={calculando}
          />
        )}
      </div>
    </div>
  );
}

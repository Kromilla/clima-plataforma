/**
 * Selector de ciudad con filtro por texto (25 capitales).
 */
import { useEffect, useId, useMemo, useRef, useState } from 'react';
import { MapPin, ChevronsUpDown } from 'lucide-react';
import { useLugar } from '../LugarContext';

function normalizar(s: string): string {
  return s
    .normalize('NFD')
    .replace(/\p{M}/gu, '')
    .toLowerCase()
    .trim();
}

export default function SelectorCiudad() {
  const { lugarId, lugares, setLugarId } = useLugar();
  const [abierto, setAbierto] = useState(false);
  const [filtro, setFiltro] = useState('');
  const rootRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const listId = useId();

  const activo = lugares.find((l) => l.id === lugarId);
  const etiqueta = activo ? activo.nombre.split(',')[0] : 'Ciudad';

  const ordenados = useMemo(
    () =>
      [...lugares].sort((a, b) =>
        a.nombre.localeCompare(b.nombre, 'es', { sensitivity: 'base' }),
      ),
    [lugares],
  );

  const filtrados = useMemo(() => {
    const q = normalizar(filtro);
    if (!q) return ordenados;
    return ordenados.filter((l) => {
      const nombre = normalizar(l.nombre);
      return nombre.includes(q) || normalizar(l.id).includes(q);
    });
  }, [filtro, ordenados]);

  useEffect(() => {
    if (!abierto) return;
    function onDoc(e: MouseEvent) {
      if (!rootRef.current?.contains(e.target as Node)) {
        setAbierto(false);
        setFiltro('');
      }
    }
    document.addEventListener('mousedown', onDoc);
    return () => document.removeEventListener('mousedown', onDoc);
  }, [abierto]);

  useEffect(() => {
    if (abierto) inputRef.current?.focus();
  }, [abierto]);

  if (lugares.length <= 1) return null;

  return (
    <div ref={rootRef} className="relative min-w-0">
      <button
        type="button"
        className="field flex min-h-[44px] max-w-[220px] cursor-pointer items-center gap-2 py-1.5 text-left"
        aria-haspopup="listbox"
        aria-expanded={abierto}
        aria-controls={listId}
        onClick={() => setAbierto((v) => !v)}
      >
        <MapPin className="h-[18px] w-[18px] flex-shrink-0 text-muted" aria-hidden />
        <span className="min-w-0 flex-1 truncate font-medium text-heading">{etiqueta}</span>
        <ChevronsUpDown className="h-4 w-4 flex-shrink-0 text-muted" aria-hidden />
      </button>

      {abierto && (
        <div
          className="absolute left-0 z-50 mt-1 w-[min(100vw-2rem,16rem)] overflow-hidden rounded-xl
                     border border-line bg-surface shadow-lg"
        >
          <div className="border-b border-line p-2">
            <input
              ref={inputRef}
              type="search"
              value={filtro}
              onChange={(e) => setFiltro(e.target.value)}
              placeholder="Buscar ciudad…"
              className="field w-full !py-1.5"
              aria-label="Buscar ciudad"
              autoComplete="off"
            />
          </div>
          <ul
            id={listId}
            role="listbox"
            className="max-h-64 overflow-y-auto py-1"
          >
            {filtrados.length === 0 ? (
              <li className="px-3 py-2 text-sm text-muted">Sin coincidencias</li>
            ) : (
              filtrados.map((l) => {
                const corto = l.nombre.split(',')[0];
                const selected = l.id === lugarId;
                return (
                  <li key={l.id} role="option" aria-selected={selected}>
                    <button
                      type="button"
                      className={`w-full px-3 py-2 text-left text-sm transition-colors
                        ${selected
                          ? 'bg-brand/10 font-semibold text-brand-strong dark:text-brand'
                          : 'text-body hover:bg-surface-soft'}`}
                      onClick={() => {
                        setLugarId(l.id);
                        setAbierto(false);
                        setFiltro('');
                      }}
                    >
                      {corto}
                    </button>
                  </li>
                );
              })
            )}
          </ul>
        </div>
      )}
    </div>
  );
}
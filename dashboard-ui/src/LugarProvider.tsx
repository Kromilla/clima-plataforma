/**
 * LugarProvider.tsx — Resuelve los lugares desde /api/lugares y maneja el activo.
 *
 * Prioridad de la ciudad activa:
 *   1. `?ciudad=` en la URL (deep link desde Telegram `/web`)
 *   2. localStorage
 *   3. default del backend
 *
 * Al cambiar ciudad se sincroniza `?ciudad=` con replaceState (sin recargar).
 */
import { useEffect, useState, type ReactNode } from 'react';
import { fetchLugares } from './api';
import { useFetch } from './useFetch';
import { LugarCtx } from './LugarContext';

const CLAVE = 'lugarId';

function leerCiudadUrl(): string | null {
  if (typeof window === 'undefined') return null;
  return new URLSearchParams(window.location.search).get('ciudad');
}

function sincronizarUrl(ciudadId: string) {
  if (typeof window === 'undefined') return;
  const url = new URL(window.location.href);
  if (url.searchParams.get('ciudad') === ciudadId) return;
  url.searchParams.set('ciudad', ciudadId);
  window.history.replaceState({}, '', url);
}

export function LugarProvider({ children }: { children: ReactNode }) {
  const { datos, error, intentos, recargar } = useFetch(fetchLugares, [], {
    intervaloMs: 0,
  });

  const [elegido, setElegido] = useState<string | null>(
    () => leerCiudadUrl() ?? localStorage.getItem(CLAVE),
  );

  useEffect(() => {
    if (!datos) return;
    const valido = elegido && datos.lugares.some((l) => l.id === elegido);
    if (!valido) {
      setElegido(datos.default);
      return;
    }
    localStorage.setItem(CLAVE, elegido);
    sincronizarUrl(elegido);
  }, [datos, elegido]);

  const setLugarId = (id: string) => {
    setElegido(id);
    localStorage.setItem(CLAVE, id);
    sincronizarUrl(id);
  };

  return (
    <LugarCtx.Provider
      value={{
        lugarId: elegido ?? datos?.default ?? null,
        lugares: datos?.lugares ?? [],
        setLugarId,
        error,
        intentos,
        reintentar: recargar,
      }}
    >
      {children}
    </LugarCtx.Provider>
  );
}
/**
 * Geolocalización del navegador → capital monitoreada más cercana.
 */
import { useCallback, useState } from 'react';
import {
  fetchLugarCercano,
  fetchNombreUbicacion,
  type Lugar,
  type LugarCercano,
} from './api';

export type EstadoGps = {
  cargando: boolean;
  error: string | null;
  coords: { lat: number; lon: number } | null;
  cercano: LugarCercano | null;
  etiqueta: string;
};

const INICIAL: EstadoGps = {
  cargando: false,
  error: null,
  coords: null,
  cercano: null,
  etiqueta: '',
};

/** Códigos W3C (no usar err.PERMISSION_DENIED: a veces no viene en la instancia). */
const GEO_DENIED = 1;
const GEO_UNAVAILABLE = 2;
const GEO_TIMEOUT = 3;

function haversineKm(lat1: number, lon1: number, lat2: number, lon2: number): number {
  const r = 6371;
  const dLat = ((lat2 - lat1) * Math.PI) / 180;
  const dLon = ((lon2 - lon1) * Math.PI) / 180;
  const a =
    Math.sin(dLat / 2) ** 2
    + Math.cos((lat1 * Math.PI) / 180)
      * Math.cos((lat2 * Math.PI) / 180)
      * Math.sin(dLon / 2) ** 2;
  return 2 * r * Math.asin(Math.sqrt(a));
}

function cercanoLocal(lat: number, lon: number, lugares: Lugar[]): LugarCercano | null {
  if (!lugares.length) return null;
  let mejor = lugares[0];
  let mejorKm = Infinity;
  for (const l of lugares) {
    const km = haversineKm(lat, lon, l.lat, l.lon);
    if (km < mejorKm) {
      mejorKm = km;
      mejor = l;
    }
  }
  return { ...mejor, distancia_km: Math.round(mejorKm * 10) / 10 };
}

function mensajeErrorGeo(err: unknown): string {
  const code = typeof err === 'object' && err && 'code' in err
    ? Number((err as { code: number }).code)
    : NaN;
  if (code === GEO_DENIED) {
    return 'Permiso de ubicación denegado. En el candado de la barra de dirección permite Ubicación, o elige ciudad arriba.';
  }
  if (code === GEO_TIMEOUT) {
    return 'La ubicación tardó demasiado. Reintenta o elige una ciudad.';
  }
  if (code === GEO_UNAVAILABLE) {
    return 'Windows/navegador no tiene ubicación activa. Activa Servicios de ubicación o elige una ciudad.';
  }
  return 'No pudimos obtener tu ubicación. Revisa permisos del sitio o elige una ciudad.';
}

function pedirPosicion(opciones: PositionOptions): Promise<GeolocationPosition> {
  return new Promise((resolve, reject) => {
    navigator.geolocation.getCurrentPosition(resolve, reject, opciones);
  });
}

export function useGeolocalizacion(lugares: Lugar[] = []) {
  const [estado, setEstado] = useState<EstadoGps>(INICIAL);

  const limpiar = useCallback(() => setEstado(INICIAL), []);
  const limpiarError = useCallback(
    () => setEstado((s) => ({ ...s, error: null })),
    [],
  );

  const ubicarme = useCallback(async (): Promise<LugarCercano | null> => {
    if (!('geolocation' in navigator)) {
      setEstado((s) => ({
        ...s,
        error: 'Tu navegador no permite geolocalización.',
        cargando: false,
      }));
      return null;
    }

    if (!window.isSecureContext) {
      setEstado((s) => ({
        ...s,
        error: 'La ubicación solo funciona en HTTPS (o localhost).',
        cargando: false,
      }));
      return null;
    }

    setEstado((s) => ({ ...s, cargando: true, error: null }));

    let lat: number;
    let lon: number;
    try {
      // 1) Rápido con caché; 2) si falla, GPS de alta precisión.
      let pos: GeolocationPosition;
      try {
        pos = await pedirPosicion({
          enableHighAccuracy: false,
          timeout: 8_000,
          maximumAge: 300_000,
        });
      } catch (primero) {
        const code = typeof primero === 'object' && primero && 'code' in primero
          ? Number((primero as { code: number }).code)
          : NaN;
        if (code === GEO_DENIED) throw primero;
        pos = await pedirPosicion({
          enableHighAccuracy: true,
          timeout: 20_000,
          maximumAge: 0,
        });
      }
      lat = pos.coords.latitude;
      lon = pos.coords.longitude;
    } catch (err) {
      setEstado((s) => ({
        ...s,
        cargando: false,
        coords: null,
        cercano: null,
        error: mensajeErrorGeo(err),
      }));
      return null;
    }

    let cercano: LugarCercano | null = null;
    try {
      cercano = await fetchLugarCercano(lat, lon);
    } catch {
      cercano = cercanoLocal(lat, lon, lugares);
    }

    if (!cercano) {
      setEstado({
        cargando: false,
        error: 'Ubicación obtenida, pero no hay ciudades cargadas. Recarga la página.',
        coords: { lat, lon },
        cercano: null,
        etiqueta: 'Tu ubicación',
      });
      return null;
    }

    const etiqueta = await fetchNombreUbicacion(lat, lon);

    setEstado({
      cargando: false,
      error: null,
      coords: { lat, lon },
      cercano,
      etiqueta: etiqueta || cercano.nombre,
    });
    return cercano;
  }, [lugares]);

  return { ...estado, ubicarme, limpiar, limpiarError };
}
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
  const geo = err as GeolocationPositionError | undefined;
  if (geo && typeof geo.code === 'number') {
    if (geo.code === geo.PERMISSION_DENIED) {
      return 'Permiso de ubicación denegado. Elige una ciudad en el selector.';
    }
    if (geo.code === geo.TIMEOUT) {
      return 'La ubicación tardó demasiado. Reintenta o elige una ciudad.';
    }
    if (geo.code === geo.POSITION_UNAVAILABLE) {
      return 'Ubicación no disponible en este dispositivo o red.';
    }
  }
  return 'No pudimos obtener tu ubicación. Revisa permisos o prueba otra red.';
}

export function useGeolocalizacion(lugares: Lugar[] = []) {
  const [estado, setEstado] = useState<EstadoGps>(INICIAL);

  const limpiar = useCallback(() => setEstado(INICIAL), []);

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
      const pos = await new Promise<GeolocationPosition>((resolve, reject) => {
        navigator.geolocation.getCurrentPosition(resolve, reject, {
          enableHighAccuracy: false,
          timeout: 12_000,
          maximumAge: 300_000,
        });
      });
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

  return { ...estado, ubicarme, limpiar };
}
/**
 * Geolocalización del navegador → capital monitoreada más cercana.
 */
import { useCallback, useState } from 'react';
import { fetchLugarCercano, fetchNombreUbicacion, type LugarCercano } from './api';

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

export function useGeolocalizacion() {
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

    setEstado((s) => ({ ...s, cargando: true, error: null }));

    try {
      const pos = await new Promise<GeolocationPosition>((resolve, reject) => {
        navigator.geolocation.getCurrentPosition(resolve, reject, {
          enableHighAccuracy: false,
          timeout: 12_000,
          maximumAge: 300_000,
        });
      });

      const { latitude: lat, longitude: lon } = pos.coords;
      const cercano = await fetchLugarCercano(lat, lon);
      const etiqueta = await fetchNombreUbicacion(lat, lon);

      setEstado({
        cargando: false,
        error: null,
        coords: { lat, lon },
        cercano,
        etiqueta: etiqueta || cercano.nombre,
      });
      return cercano;
    } catch (err) {
      const geo = err as GeolocationPositionError | undefined;
      const denegado =
        geo && typeof geo.code === 'number' && geo.code === geo.PERMISSION_DENIED;
      setEstado((s) => ({
        ...s,
        cargando: false,
        error: denegado
          ? 'Permiso de ubicación denegado. Elige una ciudad en el selector.'
          : 'No pudimos obtener tu ubicación. Revisa permisos o prueba otra red.',
      }));
      return null;
    }
  }, []);

  return { ...estado, ubicarme, limpiar };
}
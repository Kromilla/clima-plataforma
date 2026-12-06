/**
 * Geolocalización del navegador → capital monitoreada más cercana.
 */
import { useCallback, useEffect, useState } from 'react';
import {
  fetchLugarCercano,
  fetchNombreUbicacion,
  type Lugar,
  type LugarCercano,
} from './api';

export type EstadoGps = {
  cargando: boolean;
  error: string | null;
  /** true = Chrome aún reporta denied; si ya está en «Pueden ver», recarga/reintenta. */
  permisoBloqueado: boolean;
  coords: { lat: number; lon: number } | null;
  cercano: LugarCercano | null;
  etiqueta: string;
};

const INICIAL: EstadoGps = {
  cargando: false,
  error: null,
  permisoBloqueado: false,
  coords: null,
  cercano: null,
  etiqueta: '',
};

const GEO_DENIED = 1;
const GEO_UNAVAILABLE = 2;
const GEO_TIMEOUT = 3;

const MSG_DENIED =
  'Chrome aún bloquea este sitio. chrome://settings/content/location → mueve clima-plataforma.vercel.app a «Pueden ver tu ubicación» → recarga esta pestaña → Usar mi ubicación.';

const MSG_GRANTED_STUCK =
  'Permiso OK en Chrome, pero no llegó la posición. Recarga (Ctrl+Shift+R), pulsa «Usar mi ubicación» otra vez. Si falla: Windows → Privacidad → Ubicación → ON y permitir Google Chrome.';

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

function mensajeErrorGeo(
  err: unknown,
  permisoActual: PermissionState | 'unknown',
): { texto: string; bloqueado: boolean } {
  const code = typeof err === 'object' && err && 'code' in err
    ? Number((err as { code: number }).code)
    : NaN;
  if (code === GEO_DENIED) {
    // Settings ya en «Pueden ver» pero PositionError 1 → UI stale / Windows
    if (permisoActual === 'granted') {
      return { texto: MSG_GRANTED_STUCK, bloqueado: false };
    }
    return { texto: MSG_DENIED, bloqueado: true };
  }
  if (code === GEO_TIMEOUT) {
    return {
      texto: 'La ubicación tardó demasiado. Reintenta o elige una ciudad arriba.',
      bloqueado: false,
    };
  }
  if (code === GEO_UNAVAILABLE) {
    return {
      texto: 'Windows no entregó ubicación (Configuración → Privacidad → Ubicación → ON, permitir Chrome). O elige ciudad arriba.',
      bloqueado: false,
    };
  }
  return {
    texto: 'No pudimos obtener tu ubicación. Revisa permisos del sitio o elige una ciudad.',
    bloqueado: false,
  };
}

function pedirPosicion(opciones: PositionOptions): Promise<GeolocationPosition> {
  return new Promise((resolve, reject) => {
    navigator.geolocation.getCurrentPosition(resolve, reject, opciones);
  });
}

async function estadoPermisoGeo(): Promise<PermissionState | 'unknown'> {
  try {
    if (!navigator.permissions?.query) return 'unknown';
    const st = await navigator.permissions.query({ name: 'geolocation' });
    return st.state;
  } catch {
    return 'unknown';
  }
}

export function useGeolocalizacion(lugares: Lugar[] = []) {
  const [estado, setEstado] = useState<EstadoGps>(INICIAL);

  const limpiar = useCallback(() => setEstado(INICIAL), []);
  const limpiarError = useCallback(
    () => setEstado((s) => ({ ...s, error: null, permisoBloqueado: false })),
    [],
  );

  const sincronizarPermiso = useCallback(async () => {
    const st = await estadoPermisoGeo();
    if (st === 'denied') {
      setEstado((s) => ({ ...s, permisoBloqueado: true }));
      return st;
    }
    // granted | prompt | unknown → no dejar banner/botón «bloqueada» pegado
    setEstado((s) => (
      s.permisoBloqueado || (s.error != null && s.error === MSG_DENIED)
        ? { ...s, permisoBloqueado: false, error: null }
        : s.permisoBloqueado
          ? { ...s, permisoBloqueado: false }
          : s
    ));
    return st;
  }, []);

  // Al montar, al volver a la pestaña (cambiaste settings en otra) y onchange.
  useEffect(() => {
    let vivo = true;
    let status: PermissionStatus | null = null;

    const sync = () => {
      if (!vivo) return;
      void sincronizarPermiso();
    };

    void (async () => {
      try {
        if (navigator.permissions?.query) {
          status = await navigator.permissions.query({ name: 'geolocation' });
          if (!vivo) return;
          void sincronizarPermiso();
          status.onchange = sync;
        } else {
          sync();
        }
      } catch {
        sync();
      }
    })();

    const onVis = () => {
      if (document.visibilityState === 'visible') sync();
    };
    window.addEventListener('focus', sync);
    document.addEventListener('visibilitychange', onVis);

    return () => {
      vivo = false;
      if (status) status.onchange = null;
      window.removeEventListener('focus', sync);
      document.removeEventListener('visibilitychange', onVis);
    };
  }, [sincronizarPermiso]);

  const ubicarme = useCallback(async (): Promise<LugarCercano | null> => {
    if (!('geolocation' in navigator)) {
      setEstado((s) => ({
        ...s,
        error: 'Tu navegador no permite geolocalización.',
        permisoBloqueado: false,
        cargando: false,
      }));
      return null;
    }

    if (!window.isSecureContext) {
      setEstado((s) => ({
        ...s,
        error: 'La ubicación solo funciona en HTTPS (o localhost).',
        permisoBloqueado: false,
        cargando: false,
      }));
      return null;
    }

    // Releer permiso fresco (settings en otra pestaña no siempre dispara onchange).
    const permiso = await sincronizarPermiso();
    if (permiso === 'denied') {
      setEstado((s) => ({
        ...s,
        cargando: false,
        permisoBloqueado: true,
        error: MSG_DENIED,
      }));
      return null;
    }

    setEstado((s) => ({ ...s, cargando: true, error: null, permisoBloqueado: false }));

    let lat: number;
    let lon: number;
    try {
      let pos: GeolocationPosition;
      try {
        pos = await pedirPosicion({
          enableHighAccuracy: false,
          timeout: 12_000,
          maximumAge: 60_000,
        });
      } catch (primero) {
        const code = typeof primero === 'object' && primero && 'code' in primero
          ? Number((primero as { code: number }).code)
          : NaN;
        if (code === GEO_DENIED && permiso !== 'granted') throw primero;
        pos = await pedirPosicion({
          enableHighAccuracy: true,
          timeout: 25_000,
          maximumAge: 0,
        });
      }
      lat = pos.coords.latitude;
      lon = pos.coords.longitude;
    } catch (err) {
      const { texto, bloqueado } = mensajeErrorGeo(err, permiso);
      setEstado((s) => ({
        ...s,
        cargando: false,
        coords: null,
        cercano: null,
        error: texto,
        permisoBloqueado: bloqueado,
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
        permisoBloqueado: false,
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
      permisoBloqueado: false,
      coords: { lat, lon },
      cercano,
      etiqueta: etiqueta || cercano.nombre,
    });
    return cercano;
  }, [lugares, sincronizarPermiso]);

  return { ...estado, ubicarme, limpiar, limpiarError };
}
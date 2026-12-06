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
  /** true = Chrome ya bloqueó el sitio; hay que «Restablecer permiso». */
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
  'Chrome bloqueó este sitio (no falta permiso del servidor). Abre chrome://settings/content/location → quita clima-plataforma.vercel.app de «No permitidos» → recarga → Usar mi ubicación → Permitir.';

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

function mensajeErrorGeo(err: unknown): { texto: string; bloqueado: boolean } {
  const code = typeof err === 'object' && err && 'code' in err
    ? Number((err as { code: number }).code)
    : NaN;
  if (code === GEO_DENIED) {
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
      texto: 'Windows no tiene ubicación activa (Configuración → Privacidad → Ubicación). O elige ciudad arriba.',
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

  // Chrome: denied es sticky. Marcar flag en silencio; limpiar banner si Restablecer.
  // No mostrar error al cargar (el clima por ciudad ya funciona).
  useEffect(() => {
    let vivo = true;
    let status: PermissionStatus | null = null;

    const aplicar = (st: PermissionState) => {
      if (!vivo) return;
      if (st === 'denied') {
        setEstado((s) => ({ ...s, permisoBloqueado: true }));
        return;
      }
      // prompt | granted → quitar aviso viejo tras Restablecer
      setEstado((s) => (
        s.permisoBloqueado || s.error
          ? { ...s, permisoBloqueado: false, error: null }
          : s
      ));
    };

    void (async () => {
      try {
        if (!navigator.permissions?.query) return;
        status = await navigator.permissions.query({ name: 'geolocation' });
        if (!vivo) return;
        aplicar(status.state);
        status.onchange = () => aplicar(status!.state);
      } catch {
        /* Permissions API no disponible */
      }
    })();

    return () => {
      vivo = false;
      if (status) status.onchange = null;
    };
  }, []);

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

    const permiso = await estadoPermisoGeo();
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
      const { texto, bloqueado } = mensajeErrorGeo(err);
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
  }, [lugares]);

  return { ...estado, ubicarme, limpiar, limpiarError };
}
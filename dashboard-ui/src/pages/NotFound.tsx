import { Link } from 'react-router-dom';
import { CloudOff, Home } from 'lucide-react';

export default function NotFound() {
  return (
    <div className="flex min-h-[60vh] flex-col items-center justify-center px-4 text-center">
      <div className="mb-6 grid h-20 w-20 place-items-center rounded-2xl bg-surface-soft">
        <CloudOff className="h-10 w-10 text-muted" />
      </div>

      <h1 className="font-display text-4xl font-bold text-heading">404</h1>
      <p className="mt-2 text-lg font-medium text-body">Página no encontrada</p>
      <p className="mt-3 max-w-sm text-sm text-muted">
        Esta ruta no existe. Puede que hayas seguido un enlace viejo o escrito la URL incorrectamente.
      </p>

      <Link
        to="/"
        className="btn-primary mt-8"
        aria-label="Volver al inicio"
      >
        <Home className="h-4 w-4" />
        Volver al inicio
      </Link>
    </div>
  );
}

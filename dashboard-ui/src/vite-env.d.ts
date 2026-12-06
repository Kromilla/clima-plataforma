/// <reference types="vite/client" />

interface ImportMetaEnv {
  /**
   * URL base de la API. Vacía en desarrollo (el proxy de Vite maneja /api);
   * en Vercel se define con la URL del backend en Render.
   */
  readonly VITE_API_URL?: string;
  /**
   * Override opcional del CTA de Telegram (ej. https://t.me/MiBot).
   * Si falta, el frontend usa GET /api/bot.
   */
  readonly VITE_TELEGRAM_BOT_URL?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}

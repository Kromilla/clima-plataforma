/** Deep link de Telegram: ?start=<lugar_id> */
export function urlTelegramConCiudad(
  base: string,
  lugarId: string | null | undefined,
): string {
  if (!lugarId) return base;
  const sep = base.includes('?') ? '&' : '?';
  return `${base}${sep}start=${encodeURIComponent(lugarId)}`;
}
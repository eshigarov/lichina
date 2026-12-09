/**
 * Thin client for the local gateway. Deliberately a manual mode: the user decides
 * when to mask. Intercepting proprietary chat endpoints would break on every UI
 * change and cannot be verified outside a live browser.
 */

export const DEFAULTS = {
  baseUrl: "http://127.0.0.1:8787",
  token: "",
  // Empty means "the dossier this token is bound to". Setting it explicitly is
  // only useful when one token is allowed to address another dossier.
  dossier: "",
};

export function normalizeSettings(raw = {}) {
  const settings = { ...DEFAULTS, ...raw };
  settings.baseUrl = String(settings.baseUrl).replace(/\/+$/, "");
  settings.token = String(settings.token).trim();
  settings.dossier = String(settings.dossier).trim();
  return settings;
}

export function validateSettings(settings) {
  if (!settings.baseUrl) return "Укажите адрес шлюза";
  if (!/^https?:\/\//.test(settings.baseUrl)) return "Адрес должен начинаться с http:// или https://";
  if (!settings.token) return "Укажите токен";
  return null;
}

export async function callGateway(settings, path, text) {
  const url = new URL(path, settings.baseUrl).toString();
  const headers = {
    "content-type": "application/json",
    authorization: `Bearer ${settings.token}`,
  };
  if (settings.dossier) headers["x-dossier-id"] = settings.dossier;

  const response = await fetch(url, {
    method: "POST",
    headers,
    body: JSON.stringify({ text }),
  });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = body.detail ?? `HTTP ${response.status}`;
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return body;
}

export const mask = (settings, text) => callGateway(settings, "/api/mask", text);
export const restore = (settings, text) => callGateway(settings, "/api/restore", text);

export function formatEntities(entities = {}) {
  const entries = Object.entries(entities).sort(([a], [b]) => a.localeCompare(b));
  if (!entries.length) return "ничего не найдено";
  return entries.map(([kind, count]) => `${kind}×${count}`).join(", ");
}

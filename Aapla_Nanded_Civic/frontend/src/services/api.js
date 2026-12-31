const API_BASE =
  import.meta.env.VITE_API_BASE_URL ||
  (import.meta.env.DEV ? "http://127.0.0.1:8000/api/v1" : "/api/v1");
const HEALTH_URL = API_BASE.replace(/\/api\/v1\/?$/, "") + "/health";

export const TOKEN_STORAGE_KEY = "aapla_nanded_jwt_v1";

export function getStoredToken() {
  localStorage.removeItem(TOKEN_STORAGE_KEY);
  return sessionStorage.getItem(TOKEN_STORAGE_KEY);
}

export function setStoredToken(token) {
  if (token) {
    sessionStorage.setItem(TOKEN_STORAGE_KEY, token);
    localStorage.removeItem(TOKEN_STORAGE_KEY);
  } else {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
    sessionStorage.removeItem(TOKEN_STORAGE_KEY);
  }
}

export const localPreview = false;
export const getPreviewRole = () => null;
function identityHeaders(token) {
  const activeToken = token || getStoredToken();
  return activeToken ? { Authorization: `Bearer ${activeToken}` } : {};
}

export async function checkBackendHealth() {
  try {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 2200);
    const res = await fetch(HEALTH_URL, { signal: controller.signal });
    clearTimeout(timer);
    return res.ok && (await res.json()).status === "healthy";
  } catch {
    return false;
  }
}

export async function apiRequest(
  path,
  { method = "GET", body = null, token = null } = {},
) {
  const headers = {
    ...(body instanceof FormData ? {} : { "Content-Type": "application/json" }),
    ...identityHeaders(token),
  };

  const res = await fetch(`${API_BASE}${path}`, {
    method,
    headers,
    body:
      body instanceof FormData ? body : body ? JSON.stringify(body) : undefined,
  });

  const data = await res.json().catch(() => null);
  if (!data) throw new Error("Invalid API response");
  if (!res.ok) {
    const err = new Error(data.detail || `API request failed (${res.status})`);
    err.status = res.status;
    throw err;
  }
  if (data.otp_required)
    return {
      otpRequired: true,
      challengeId: data.challenge_id,
      phoneHint: data.phone_hint,
    };
  return data;
}
export const demo = import.meta.env.VITE_DEMO_MODE === "true";
export const locker = import.meta.env.VITE_DIGILOCKER_ENABLED !== "false";
export const post = (path, body) => apiRequest(path, { method: "POST", body });
export const startDigiLockerLogin = async () => {
  const { authorize_url, state } = await apiRequest("/auth/digilocker/login");
  const url = new URL(authorize_url, new URL(API_BASE, location.origin));
  if (
    !state ||
    url.searchParams.get("state") !== state ||
    url.searchParams.get("code_challenge_method") !== "S256" ||
    !url.searchParams.get("code_challenge") ||
    !(
      url.protocol === "https:" ||
      (import.meta.env.DEV && ["localhost", "127.0.0.1"].includes(url.hostname))
    )
  )
    throw Error();
  sessionStorage.setItem("aapla_nanded_state", state);
  location.assign(url.href);
};
export const completeDigiLockerCallback = (code, state) => {
  if (!code || !state || sessionStorage.getItem("aapla_nanded_state") !== state)
    throw Error();
  sessionStorage.removeItem("aapla_nanded_state");
  return post("/auth/digilocker/callback", { code, state });
};
export const fetchDigiLockerDocuments = () =>
  apiRequest("/auth/digilocker/documents");
export function transcribeVoiceAudio(blob, lang, consent=false) {
  const form = new FormData();
  form.append(
    "file",
    blob,
    "voice." + (blob.type.includes("mp4") ? "mp4" : "webm"),
  );
  return post("/ai/transcribe?lang=" + encodeURIComponent(lang) + "&consent=" + consent, form);
}
export const getPrivacyExport = () => apiRequest("/privacy/export");
export const submitDpdpConsent = (purpose, language) =>
  post("/privacy/consent", { purpose, language, version: "1" });

export async function fetchEvidence(path, signal) {
  if (!/^\/grievances\/\d+\/evidence\/(?:before|after|previous-\d{1,6}|linked-[1-9]\d*)$/.test(path)) throw Error('Invalid evidence path');
  const res = await fetch(`${API_BASE}${path}`, {signal, headers: identityHeaders(), cache: 'no-store'});
  if (!res.ok || res.headers.get('content-type') !== 'image/jpeg') throw Error('Evidence unavailable');
  return res.blob();
}

export function geminiVoiceSocketURL() {
  const url = new URL(API_BASE.replace(/\/$/, '') + '/voice/live', window.location.origin);
  url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:';
  return url.href;
}

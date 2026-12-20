const SESSION_KEY = "mocksarthi_candidate_session_id";
const AUTH_TOKEN_KEY = "mocksarthi_auth_token";
const AUTH_USER_KEY = "mocksarthi_auth_user";
const DEFAULT_SESSION_ID = "streamlit-local-session";

export interface AuthUser {
  id: string;
  email: string;
  full_name: string;
  candidate_session_id: string;
  is_demo?: boolean;
}

export function getAuthToken(): string | null {
  return localStorage.getItem(AUTH_TOKEN_KEY);
}

export function getAuthUser(): AuthUser | null {
  const raw = localStorage.getItem(AUTH_USER_KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw) as AuthUser;
  } catch {
    return null;
  }
}

export function saveAuthSession(token: string, user: AuthUser): void {
  localStorage.setItem(AUTH_TOKEN_KEY, token);
  localStorage.setItem(AUTH_USER_KEY, JSON.stringify(user));
  localStorage.setItem(SESSION_KEY, user.candidate_session_id);
}

export function clearAuthSession(): void {
  localStorage.removeItem(AUTH_TOKEN_KEY);
  localStorage.removeItem(AUTH_USER_KEY);
}

export function getCandidateSessionId(): string {
  const existing = localStorage.getItem(SESSION_KEY);
  if (existing && existing.trim()) {
    return existing.trim();
  }
  localStorage.setItem(SESSION_KEY, DEFAULT_SESSION_ID);
  return DEFAULT_SESSION_ID;
}

export function setCandidateSessionId(sessionId: string): string {
  const clean = sessionId.trim() || DEFAULT_SESSION_ID;
  localStorage.setItem(SESSION_KEY, clean);
  return clean;
}

export function getBackendBaseUrl(): string {
  const configured = import.meta.env.VITE_BACKEND_URL as string | undefined;
  return configured ? configured.replace(/\/$/, "") : "";
}

export function getWsUrl(path: string): string {
  const base = getBackendBaseUrl();
  if (base) {
    const wsBase = base.replace(/^https:\/\//, "wss://").replace(/^http:\/\//, "ws://");
    return `${wsBase}${path}`;
  }
  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${proto}//${window.location.host}${path}`;
}

export interface HealthResponse {
  status: string;
  app_name: string;
  environment: string;
  database: {
    connected: boolean;
    detail?: string;
  };
  openai_configured?: boolean;
}

export async function apiFetch<T>(
  path: string,
  options?: RequestInit
): Promise<T> {
  const url = `${getBackendBaseUrl()}${path}`;
  const isFormData = options?.body instanceof FormData;
  const headers: Record<string, string> = isFormData
    ? {}
    : { "Content-Type": "application/json" };

  const resp = await fetch(url, {
    ...options,
    headers: {
      ...headers,
      ...(options?.headers as Record<string, string> | undefined),
    },
  });

  if (!resp.ok) {
    let detail = resp.statusText;
    try {
      const data = await resp.json();
      detail = data?.detail || JSON.stringify(data);
    } catch {
      const txt = await resp.text();
      if (txt) detail = txt;
    }
    throw new Error(`${resp.status}: ${detail}`);
  }
  return (await resp.json()) as T;
}

export async function fetchHealth(): Promise<HealthResponse> {
  return apiFetch<HealthResponse>("/health");
}

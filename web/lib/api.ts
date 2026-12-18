import type { Tokens, User } from "./types";

export const API_URL = (process.env.NEXT_PUBLIC_PCLY_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
export const WS_URL = (process.env.NEXT_PUBLIC_PCLY_WS_URL || API_URL.replace(/^http/, "ws")).replace(/\/$/, "");
export const STORAGE_KEY = "pcly.auth";

export type StoredAuth = { tokens: Tokens; user: User | null };

export class ApiError extends Error {
  detail: string;
  status: number;

  constructor(detail: string, status: number) {
    super(detail);
    this.detail = detail;
    this.status = status;
  }
}

export function loadAuth(): StoredAuth | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as StoredAuth;
    if (!parsed?.tokens?.access_token) return null;
    return parsed;
  } catch {
    return null;
  }
}

function emitAuthChange(): void {
  if (typeof window !== "undefined") window.dispatchEvent(new Event("pcly:auth"));
}

export function saveAuth(auth: StoredAuth): void {
  if (typeof window === "undefined") return;
  window.localStorage.setItem(STORAGE_KEY, JSON.stringify(auth));
  emitAuthChange();
}

export function clearAuth(): void {
  if (typeof window === "undefined") return;
  window.localStorage.removeItem(STORAGE_KEY);
  emitAuthChange();
}

let refreshPromise: Promise<Tokens | null> | null = null;

async function refreshTokens(): Promise<Tokens | null> {
  const existing = loadAuth();
  if (!existing?.tokens.refresh_token) return null;
  if (!refreshPromise) {
    refreshPromise = (async () => {
      try {
        const res = await fetch(`${API_URL}/api/auth/refresh`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ refresh_token: existing.tokens.refresh_token }),
        });
        if (!res.ok) {
          clearAuth();
          return null;
        }
        const tokens = (await res.json()) as Tokens;
        saveAuth({ ...existing, tokens });
        return tokens;
      } catch {
        return null;
      } finally {
        refreshPromise = null;
      }
    })();
  }
  return refreshPromise;
}

type FetchOptions = Omit<RequestInit, "body"> & { body?: unknown; auth?: boolean };

export async function apiFetch<T>(path: string, options: FetchOptions = {}): Promise<T> {
  const { auth = true, body, ...init } = options;
  const headers = new Headers(init.headers);
  let requestBody: BodyInit | undefined;
  if (body instanceof FormData) {
    requestBody = body;
  } else if (body !== undefined) {
    headers.set("Content-Type", "application/json");
    requestBody = JSON.stringify(body);
  }
  if (auth) {
    const existing = loadAuth();
    if (existing?.tokens.access_token) headers.set("Authorization", `Bearer ${existing.tokens.access_token}`);
  }
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, { ...init, headers, body: requestBody });
  } catch {
    throw new ApiError("server_unreachable", 0);
  }
  if (res.status === 401 && auth) {
    const tokens = await refreshTokens();
    if (tokens) {
      headers.set("Authorization", `Bearer ${tokens.access_token}`);
      try {
        res = await fetch(`${API_URL}${path}`, { ...init, headers, body: requestBody });
      } catch {
        throw new ApiError("server_unreachable", 0);
      }
    }
  }
  const text = await res.text();
  let data: unknown = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = text;
    }
  }
  if (!res.ok) {
    let detail = "request_failed";
    if (data && typeof data === "object" && "detail" in data) {
      const raw = (data as { detail?: unknown }).detail;
      detail = typeof raw === "string" ? raw : JSON.stringify(raw);
    }
    throw new ApiError(detail, res.status);
  }
  return data as T;
}

export const api = {
  get: <T>(path: string) => apiFetch<T>(path, { method: "GET" }),
  post: <T>(path: string, body?: unknown) => apiFetch<T>(path, { method: "POST", body: body ?? {} }),
  patch: <T>(path: string, body: unknown) => apiFetch<T>(path, { method: "PATCH", body }),
  delete: <T>(path: string) => apiFetch<T>(path, { method: "DELETE" }),
  publicPost: <T>(path: string, body: unknown) => apiFetch<T>(path, { method: "POST", body, auth: false }),
};

export function errorDetail(error: unknown): string {
  if (error instanceof ApiError) return error.detail;
  if (error instanceof Error) return error.message;
  return "unknown_error";
}

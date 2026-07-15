export const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export type Role = "superadmin" | "org_admin" | "org_viewer";

export interface Session {
  token: string;
  role: Role;
  orgId: string;
  orgName: string;
}

const STORAGE_KEY = "teleop_session";

// Cached alongside localStorage so getSession() returns a stable reference
// across calls (only a new object on an actual change). Components that
// read it via useSyncExternalStore rely on that stability -- a fresh
// JSON.parse() on every call would look like a change on every render and
// cause an infinite re-render loop.
let cachedSession: Session | null | undefined = undefined;

function readSessionFromStorage(): Session | null {
  if (typeof window === "undefined") return null;
  const raw = localStorage.getItem(STORAGE_KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw) as Session;
  } catch {
    return null;
  }
}

export function getSession(): Session | null {
  if (cachedSession === undefined) {
    cachedSession = readSessionFromStorage();
  }
  return cachedSession;
}

export function getServerSession(): Session | null {
  // Stable snapshot for useSyncExternalStore's SSR/first-hydration pass --
  // always null, since the server never has access to localStorage.
  return null;
}

export function subscribeToSession(callback: () => void): () => void {
  if (typeof window === "undefined") return () => {};
  const handler = () => {
    cachedSession = readSessionFromStorage();
    callback();
  };
  window.addEventListener("storage", handler);
  return () => window.removeEventListener("storage", handler);
}

export function setSession(session: Session): void {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(session));
  cachedSession = session;
}

export function clearSession(): void {
  localStorage.removeItem(STORAGE_KEY);
  cachedSession = null;
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export async function apiFetch<T>(path: string, options: RequestInit = {}): Promise<T> {
  const session = getSession();
  const headers = new Headers(options.headers);
  if (session) headers.set("Authorization", `Bearer ${session.token}`);
  if (options.body && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");

  const res = await fetch(`${API_URL}${path}`, { ...options, headers });
  if (!res.ok) {
    if (res.status === 401) {
      // Session is gone (expired/invalid token) -- clear it and bounce to
      // login instead of leaving the caller to render a misleading "empty"
      // state for what's actually an auth failure.
      clearSession();
      if (typeof window !== "undefined" && window.location.pathname !== "/login") {
        window.location.href = "/login";
      }
    }
    const text = await res.text().catch(() => "");
    throw new ApiError(res.status, `${res.status} ${res.statusText}: ${text}`);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export function feedSocketUrl(): string {
  const session = getSession();
  const wsBase = API_URL.replace(/^http/, "ws");
  return `${wsBase}/ws/feed?token=${encodeURIComponent(session?.token ?? "")}`;
}

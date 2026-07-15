export const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export type Role = "superadmin" | "org_admin" | "org_viewer";

export interface Session {
  token: string;
  role: Role;
  orgId: string;
  orgName: string;
}

const STORAGE_KEY = "teleop_session";

export function getSession(): Session | null {
  if (typeof window === "undefined") return null;
  const raw = localStorage.getItem(STORAGE_KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw) as Session;
  } catch {
    return null;
  }
}

export function setSession(session: Session): void {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(session));
}

export function clearSession(): void {
  localStorage.removeItem(STORAGE_KEY);
}

export async function apiFetch<T>(path: string, options: RequestInit = {}): Promise<T> {
  const session = getSession();
  const headers = new Headers(options.headers);
  if (session) headers.set("Authorization", `Bearer ${session.token}`);
  if (options.body && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");

  const res = await fetch(`${API_URL}${path}`, { ...options, headers });
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new Error(`${res.status} ${res.statusText}: ${text}`);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export function feedSocketUrl(): string {
  const session = getSession();
  const wsBase = API_URL.replace(/^http/, "ws");
  return `${wsBase}/ws/feed?token=${encodeURIComponent(session?.token ?? "")}`;
}

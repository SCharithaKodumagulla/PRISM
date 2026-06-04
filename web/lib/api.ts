// API client for the PRISM FastAPI bridge.
export const API = process.env.NEXT_PUBLIC_API ?? "http://localhost:8001";

export async function get<T = any>(path: string): Promise<T> {
  const r = await fetch(`${API}${path}`, { cache: "no-store" });
  if (!r.ok) throw new Error(`${path} -> ${r.status}`);
  return r.json();
}
export async function post<T = any>(path: string): Promise<T> {
  const r = await fetch(`${API}${path}`, { method: "POST", cache: "no-store" });
  if (!r.ok) throw new Error(`${path} -> ${r.status}`);
  return r.json();
}

export const sevColor = (s: string) =>
  ({ life_threatening: "#f43f5e", major: "#fb923c", moderate: "#fbbf24",
     minor: "#34d399", none: "#64748b" } as Record<string, string>)[s] ?? "#64748b";

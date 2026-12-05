// Checks the backend's GET /health through the dev proxy (see vite.config.ts).

export type HealthStatus =
  | { kind: "ok"; db: "ok" | "error" }
  // The API could not be reached or did not answer with a health body,
  // e.g. the proxy's 502/504 when the backend is down. DB status is unknown.
  | { kind: "api-error" };

// A backend that accepts the connection but never answers must not leave the
// page on "Checking…" forever.
const HEALTH_TIMEOUT_MS = 5000;

interface HealthBody {
  status: "ok";
  db: "ok" | "error";
}

function isHealthBody(value: unknown): value is HealthBody {
  if (typeof value !== "object" || value === null) {
    return false;
  }
  const body = value as Record<string, unknown>;
  return body.status === "ok" && (body.db === "ok" || body.db === "error");
}

export async function checkHealth(url = "/api/health"): Promise<HealthStatus> {
  try {
    const response = await fetch(url, { signal: AbortSignal.timeout(HEALTH_TIMEOUT_MS) });
    // 503 is a real answer from the backend (database down), so read the body
    // for any status code and trust only a well-formed health body.
    const body: unknown = await response.json();
    return isHealthBody(body) ? { kind: "ok", db: body.db } : { kind: "api-error" };
  } catch {
    // Network failure, timeout (the abort rejects fetch or json()), or a body
    // that is not JSON.
    return { kind: "api-error" };
  }
}

export function describe(status: HealthStatus): string {
  return status.kind === "ok" ? `API: ok, DB: ${status.db}` : "API: error";
}

// The client's sign-in decisions, without any DOM access. Everything they
// touch (network, storage, Telegram data) comes in through AuthEnv.

export interface AuthEnv {
  fetch: typeof fetch;
  storage: Pick<Storage, "getItem" | "setItem" | "removeItem">;
  // Raw `Telegram.WebApp.initData`; empty outside Telegram.
  telegramInitData: string;
}

export interface Me {
  id: string;
  displayName: string;
}

interface SignedIn {
  kind: "signed-in";
  mode: "telegram" | "dev";
  token: string;
  me: Me;
}

export type AuthState =
  | SignedIn
  | { kind: "needs-dev-login" }
  // canRetry is false when the same Telegram data can never work again.
  | { kind: "telegram-failed"; canRetry: boolean };

const DEV_TOKEN_KEY = "tropa.devToken";
const REQUEST_TIMEOUT_MS = 5000;

interface UserBody {
  id: string;
  display_name: string;
}

interface LoginBody {
  token: string;
  user: UserBody;
}

interface ErrorBody {
  error: { code: string; message: string };
}

function isObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function isUserBody(value: unknown): value is UserBody {
  return isObject(value) && typeof value.id === "string" && typeof value.display_name === "string";
}

function isLoginBody(value: unknown): value is LoginBody {
  return isObject(value) && typeof value.token === "string" && isUserBody(value.user);
}

function isErrorBody(value: unknown): value is ErrorBody {
  return (
    isObject(value) &&
    isObject(value.error) &&
    typeof value.error.code === "string" &&
    typeof value.error.message === "string"
  );
}

interface Reply {
  // 0 when there was no answer: network failure or timeout.
  status: number;
  // undefined when there was no answer or the body is not JSON.
  body: unknown;
}

// Never rejects: every failure is a Reply that no success check accepts.
async function request(env: AuthEnv, path: string, init: RequestInit): Promise<Reply> {
  // Detached on purpose: window.fetch called as `env.fetch(...)` gets `env` as
  // `this` and throws "Illegal invocation", which would look like a network failure.
  const { fetch } = env;
  try {
    const response = await fetch(path, {
      ...init,
      signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
    });
    const body: unknown = await response.json().catch(() => undefined);
    return { status: response.status, body };
  } catch {
    return { status: 0, body: undefined };
  }
}

function postJson(env: AuthEnv, path: string, body: unknown): Promise<Reply> {
  return request(env, path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

function bearer(token: string): HeadersInit {
  return { Authorization: `Bearer ${token}` };
}

function signedIn(mode: SignedIn["mode"], token: string, user: UserBody): SignedIn {
  return { kind: "signed-in", mode, token, me: { id: user.id, displayName: user.display_name } };
}

/** Decide what to show on page load: Telegram sign-in first, then a stored dev token. */
export async function startAuth(env: AuthEnv): Promise<AuthState> {
  if (env.telegramInitData !== "") {
    return telegramLogin(env);
  }
  const token = env.storage.getItem(DEV_TOKEN_KEY);
  if (token === null) {
    return { kind: "needs-dev-login" };
  }
  const { status, body } = await request(env, "/api/me", { headers: bearer(token) });
  if (status === 200 && isUserBody(body)) {
    return signedIn("dev", token, body);
  }
  // Only a 401 says the token is dead. After any other failure it is kept, so
  // a reload signs in again once the API is back.
  if (status === 401) {
    env.storage.removeItem(DEV_TOKEN_KEY);
  }
  return { kind: "needs-dev-login" };
}

// The token stays in the returned state only: every launch signs in afresh, so
// there is nothing persistent to steal.
async function telegramLogin(env: AuthEnv): Promise<AuthState> {
  const { status, body } = await postJson(env, "/api/auth/telegram", {
    init_data: env.telegramInitData,
  });
  if (status === 200 && isLoginBody(body)) {
    return signedIn("telegram", body.token, body.user);
  }
  const expired = isErrorBody(body) && body.error.code === "telegram_data_expired";
  return { kind: "telegram-failed", canRetry: !expired };
}

export type DevLoginResult =
  | SignedIn
  | { kind: "dev-login-disabled" }
  | { kind: "error"; message: string };

/** Sign in by name (local development only) and remember the token for reloads. */
export async function devLogin(env: AuthEnv, name: string): Promise<DevLoginResult> {
  const { status, body } = await postJson(env, "/api/auth/dev", { name });
  if (status === 200 && isLoginBody(body)) {
    env.storage.setItem(DEV_TOKEN_KEY, body.token);
    return signedIn("dev", body.token, body.user);
  }
  // The backend leaves the route out when dev login is off.
  if (status === 404) {
    return { kind: "dev-login-disabled" };
  }
  const message = isErrorBody(body) ? body.error.message : "Couldn't sign in. Try again.";
  return { kind: "error", message };
}

/** End the session. The client forgets the token even if the server can't be told. */
export async function logout(env: AuthEnv, token: string): Promise<void> {
  env.storage.removeItem(DEV_TOKEN_KEY);
  await request(env, "/api/auth/logout", { method: "POST", headers: bearer(token) });
}

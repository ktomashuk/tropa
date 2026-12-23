import { afterEach, describe, expect, it, vi } from "vitest";
import { startAuth, type AuthEnv } from "./auth";

const LOGIN_BODY = {
  token: "new-token",
  expires_at: "2027-01-01T00:00:00Z",
  user: { id: "user-1", display_name: "Alice" },
};
const ALICE = { id: "user-1", displayName: "Alice" };
const NETWORK_ERROR = new TypeError("Failed to fetch");
const badGateway = () => new Response("<h1>Bad Gateway</h1>", { status: 502 });

function errorResponse(status: number, code: string, message = "Server message"): Response {
  return Response.json({ error: { code, message } }, { status });
}

interface FakeOptions {
  answer?: Response | Error;
  telegramInitData?: string;
  devToken?: string;
}

/** An AuthEnv that gives every request the same answer and records what was sent and stored. */
function fakeEnv({ answer = NETWORK_ERROR, telegramInitData = "", devToken }: FakeOptions) {
  const stored = new Map<string, string>();
  if (devToken !== undefined) {
    stored.set("tropa.devToken", devToken);
  }
  const requests: unknown[] = [];
  const env: AuthEnv = {
    // Like window.fetch, refuses to run as a method of another object, so
    // calling it as `env.fetch(...)` fails these tests as it would a browser.
    fetch: function (this: unknown, url, init) {
      if (this !== undefined && this !== globalThis) {
        return Promise.reject(new TypeError("Illegal invocation"));
      }
      const headers = Object.fromEntries(new Headers(init?.headers));
      requests.push({ url, method: init?.method ?? "GET", headers, body: init?.body });
      return answer instanceof Error ? Promise.reject(answer) : Promise.resolve(answer);
    },
    storage: {
      getItem: (key) => stored.get(key) ?? null,
      setItem: (key, value) => void stored.set(key, value),
      removeItem: (key) => void stored.delete(key),
    },
    telegramInitData,
  };
  return { env, requests, stored };
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("startAuth in Telegram", () => {
  it("signs in with the init data and leaves storage untouched", async () => {
    const { env, requests, stored } = fakeEnv({
      answer: Response.json(LOGIN_BODY),
      telegramInitData: "user=1&hash=abc",
      devToken: "old-dev-token",
    });

    const state = await startAuth(env);

    expect(state).toEqual({ kind: "signed-in", mode: "telegram", token: "new-token", me: ALICE });
    expect(requests).toEqual([
      {
        url: "/api/auth/telegram",
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ init_data: "user=1&hash=abc" }),
      },
    ]);
    expect([...stored]).toEqual([["tropa.devToken", "old-dev-token"]]);
  });

  it.each([
    ["expired data", errorResponse(401, "telegram_data_expired"), false],
    ["invalid data", errorResponse(401, "invalid_telegram_data"), true],
    ["login not configured", errorResponse(503, "telegram_not_configured"), true],
    ["non-JSON error", badGateway(), true],
    ["network error", NETWORK_ERROR, true],
    ["success body that is null", Response.json(null), true],
    ["success body without a token", Response.json({ user: LOGIN_BODY.user }), true],
    ["success body without a user", Response.json({ token: "new-token" }), true],
  ])("fails on %s, with retry only if it can help", async (_name, answer, canRetry) => {
    const { env } = fakeEnv({ answer, telegramInitData: "user=1&hash=abc" });

    expect(await startAuth(env)).toEqual({ kind: "telegram-failed", canRetry });
  });

  it("gives up on a request that is not answered within 5 seconds", async () => {
    const timer = new AbortController();
    const timeout = vi.spyOn(AbortSignal, "timeout").mockReturnValue(timer.signal);
    const { env } = fakeEnv({ telegramInitData: "user=1&hash=abc" });
    env.fetch = (_url, init) =>
      new Promise((_resolve, reject) => {
        init?.signal?.addEventListener("abort", () => {
          reject(new DOMException("Timed out", "TimeoutError"));
        });
      });

    const pending = startAuth(env);
    timer.abort();

    expect(await pending).toEqual({ kind: "telegram-failed", canRetry: true });
    expect(timeout).toHaveBeenCalledWith(5000);
  });
});

describe("startAuth outside Telegram", () => {
  it("asks for a dev login without a request when no token is stored", async () => {
    const { env, requests } = fakeEnv({});

    expect(await startAuth(env)).toEqual({ kind: "needs-dev-login" });
    expect(requests).toEqual([]);
  });

  it("signs in with a stored token that is still valid", async () => {
    const { env, requests } = fakeEnv({
      answer: Response.json({ id: "user-1", display_name: "Alice" }),
      devToken: "dev-token",
    });

    const state = await startAuth(env);

    expect(state).toEqual({ kind: "signed-in", mode: "dev", token: "dev-token", me: ALICE });
    expect(requests).toEqual([
      { url: "/api/me", method: "GET", headers: { authorization: "Bearer dev-token" } },
    ]);
  });

  it("drops a stored token the server rejects", async () => {
    const { env, stored } = fakeEnv({
      answer: errorResponse(401, "unauthorized"),
      devToken: "dev-token",
    });

    expect(await startAuth(env)).toEqual({ kind: "needs-dev-login" });
    expect(stored.size).toBe(0);
  });

  it.each([
    ["network error", NETWORK_ERROR],
    ["server error", badGateway()],
    ["success body without an id", Response.json({ display_name: "Alice" })],
    ["success body without a name", Response.json({ id: "user-1" })],
  ])("keeps the stored token for the next load on %s", async (_name, answer) => {
    const { env, stored } = fakeEnv({ answer, devToken: "dev-token" });

    expect(await startAuth(env)).toEqual({ kind: "needs-dev-login" });
    expect(stored.get("tropa.devToken")).toBe("dev-token");
  });
});

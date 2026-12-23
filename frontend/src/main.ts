import "./style.css";
import { startAuth, type AuthEnv } from "./auth";
import { renderAuth } from "./auth-view";
import { checkHealth, describe } from "./health";

declare global {
  interface Window {
    // Set by telegram-web-app.js (see index.html); missing if that script didn't load.
    Telegram?: { WebApp?: { initData: string } };
  }
}

async function showHealth(element: HTMLElement): Promise<void> {
  const status = await checkHealth();
  element.textContent = describe(status);
  element.dataset.state = status.kind === "ok" && status.db === "ok" ? "ok" : "error";
}

async function showAuth(element: HTMLElement): Promise<void> {
  const env: AuthEnv = {
    fetch,
    storage: sessionStorage,
    telegramInitData: window.Telegram?.WebApp?.initData ?? "",
  };
  renderAuth(element, env, await startAuth(env));
}

const statusElement = document.querySelector<HTMLElement>("#status");
if (statusElement === null) {
  throw new Error("index.html is missing the #status element");
}
void showHealth(statusElement);

const authElement = document.querySelector<HTMLElement>("#auth");
if (authElement === null) {
  throw new Error("index.html is missing the #auth element");
}
void showAuth(authElement);

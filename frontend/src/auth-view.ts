// Draws the sign-in state into the page. The decisions live in auth.ts.
// User-supplied text only ever goes in through textContent, never innerHTML.

import { devLogin, logout, startAuth, type AuthEnv, type AuthState } from "./auth";

type Show = (state: AuthState) => void;

/** Replace the container's content with the view for `state`; its buttons lead to the next state. */
export function renderAuth(container: HTMLElement, env: AuthEnv, state: AuthState): void {
  const show: Show = (next) => {
    renderAuth(container, env, next);
  };
  container.replaceChildren(...view(env, state, show));
}

function view(env: AuthEnv, state: AuthState, show: Show): HTMLElement[] {
  switch (state.kind) {
    case "needs-dev-login":
      return [devLoginForm(env, show)];
    case "signed-in": {
      const greeting = paragraph(`Logged in as ${state.me.displayName}`);
      // In Telegram the identity is the Telegram account, so there is nothing to log out to.
      if (state.mode === "telegram") {
        return [greeting];
      }
      const logOut = actionButton("Log out", async () => {
        await logout(env, state.token);
        show({ kind: "needs-dev-login" });
      });
      return [greeting, logOut];
    }
    case "telegram-failed": {
      const failure = paragraph("Couldn't sign in with Telegram");
      if (!state.canRetry) {
        return [failure, paragraph("Close and reopen the app")];
      }
      const retry = actionButton("Retry", async () => {
        show(await startAuth(env));
      });
      return [failure, retry];
    }
  }
}

function devLoginForm(env: AuthEnv, show: Show): HTMLFormElement {
  const input = document.createElement("input");
  const label = document.createElement("label");
  label.append("Name ", input);
  const submit = document.createElement("button");
  submit.textContent = "Sign in";
  const message = paragraph("");
  message.role = "alert";

  const signIn = async (): Promise<void> => {
    // A disabled submit button also stops Enter from submitting the form again.
    submit.disabled = true;
    message.textContent = "";
    const result = await devLogin(env, input.value);
    if (result.kind === "signed-in") {
      show(result);
      return;
    }
    message.textContent =
      result.kind === "dev-login-disabled" ? "Dev login is disabled" : result.message;
    submit.disabled = false;
  };

  const form = document.createElement("form");
  form.append(label, " ", submit, message);
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    void signIn();
  });
  return form;
}

function paragraph(text: string): HTMLParagraphElement {
  const element = document.createElement("p");
  element.textContent = text;
  return element;
}

/** A button that works once: `action` must end by showing the next state, which replaces it. */
function actionButton(label: string, action: () => Promise<void>): HTMLButtonElement {
  const button = document.createElement("button");
  button.textContent = label;
  button.addEventListener("click", () => {
    button.disabled = true;
    void action();
  });
  return button;
}

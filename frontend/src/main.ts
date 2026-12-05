import "./style.css";
import { checkHealth, describe } from "./health";

async function showHealth(element: HTMLElement): Promise<void> {
  const status = await checkHealth();
  element.textContent = describe(status);
  element.dataset.state = status.kind === "ok" && status.db === "ok" ? "ok" : "error";
}

const statusElement = document.querySelector<HTMLElement>("#status");
if (statusElement === null) {
  throw new Error("index.html is missing the #status element");
}
void showHealth(statusElement);

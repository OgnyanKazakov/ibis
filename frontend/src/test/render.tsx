// Render the whole app at a URL, against a fresh fake backend.
import { render, screen } from "@testing-library/react";
import { App } from "../App";
import { FakeApi } from "./fakeApi";

export function renderApp(path = "/", fake = new FakeApi().install()) {
  window.history.replaceState(null, "", path);
  const view = render(<App />);
  return { fake, ...view };
}

/** Wait until the app has loaded health (header shows the Jira status). */
export async function appReady() {
  await screen.findByText(/Jira: /);
}

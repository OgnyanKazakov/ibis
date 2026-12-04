import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, test, vi } from "vitest";
import { ApiError } from "../api/client";
import { App } from "../App";
import { describeError } from "../model/errors";
import { FakeApi } from "../test/fakeApi";
import { ErrorBoundary } from "./ErrorBoundary";
import { ErrorNotice } from "./common";

function Broken(): never {
  throw new Error("Cannot read properties of undefined (reading 'epics')");
}

test("a screen that throws shows the recovery message with Reload", async () => {
  vi.spyOn(console, "error").mockImplementation(() => undefined);
  const reload = vi.fn();
  vi.stubGlobal("location", { ...window.location, reload });
  render(
    <ErrorBoundary>
      <Broken />
    </ErrorBoundary>,
  );
  expect(screen.getByText("Something went wrong on this screen.")).toBeTruthy();
  expect(screen.getByText("Cannot read properties of undefined (reading 'epics')")).toBeTruthy();
  await userEvent.click(screen.getByRole("button", { name: "Reload" }));
  expect(reload).toHaveBeenCalled();
  vi.unstubAllGlobals();
});

test("a 500 with a request ID shows the reference", () => {
  const error = new ApiError(500, { error: "internal_error", message: "Unexpected server error", request_id: "r-42" }, "/api/x");
  expect(describeError(error)).toMatchObject({ title: "The server hit an unexpected error.", reference: "r-42" });
  render(<ErrorNotice error={error} />);
  expect(screen.getByText("Reference: r-42")).toBeTruthy();
});

test("any error body with a request ID gets the reference", () => {
  const error = new ApiError(502, { error: "jira_error", message: "401", request_id: "r-7" }, "/api/x");
  expect(describeError(error).reference).toBe("r-7");
});

test("the banner appears when health fails and Retry clears it", async () => {
  window.history.replaceState(null, "", "/");
  render(<App />); // fetch blocked: the backend is unreachable
  const banner = await screen.findByRole("alert", { name: "Backend unreachable" });
  expect(banner.textContent).toContain("Cannot reach the backend.");

  new FakeApi().install(); // the backend comes back
  await userEvent.click(screen.getByRole("button", { name: "Retry" }));
  await waitFor(() => expect(screen.queryByRole("alert", { name: "Backend unreachable" })).toBeNull());
  expect(screen.getByText(/Jira: cloud/)).toBeTruthy();
});

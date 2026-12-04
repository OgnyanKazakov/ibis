import { describe, expect, test } from "vitest";
import { ApiError, NetworkError } from "../api/client";
import { describeError } from "./errors";

const apiError = (status: number, body: unknown) => new ApiError(status, body, "/api/x");

describe("describeError", () => {
  test("413 context window shows the estimate and the limit", () => {
    const e = describeError(
      apiError(413, {
        error: "context_window_exceeded",
        message: "too big",
        estimated_tokens: 40000,
        output_budget: 8192,
        limit: 32768,
      }),
    );
    expect(e.title).toBe("The PRD is too large for the model's context window.");
    expect(e.detail).toContain("40,000 tokens");
    expect(e.detail).toContain("32,768 tokens");
  });

  test("413 draft too large", () => {
    expect(describeError(apiError(413, { error: "draft_too_large", message: "Drafts are limited to 2 MB." })).title).toBe(
      "This draft is too large to save.",
    );
  });

  test("422 lists FastAPI validation details without the body prefix", () => {
    const e = describeError(
      apiError(422, { detail: [{ loc: ["body", "backlog", "epics", 0, "summary"], msg: "String should have at least 1 character" }] }),
    );
    expect(e.title).toBe("Some fields are not valid.");
    expect(e.list).toEqual(["backlog.epics.0.summary: String should have at least 1 character"]);
  });

  test("422 invalid input keeps the backend message", () => {
    expect(describeError(apiError(422, { error: "invalid_input", message: "spec_text is empty" }))).toEqual({
      title: "The request was not accepted.",
      detail: "spec_text is empty",
    });
  });

  test("502 invalid model output carries the errors and the raw output", () => {
    const e = describeError(
      apiError(502, { error: "invalid_model_output", message: "m", errors: ["epics: too short"], raw: '{"epics": []}' }),
    );
    expect(e.title).toContain("does not match the backlog format");
    expect(e.list).toEqual(["epics: too short"]);
    expect(e.raw).toBe('{"epics": []}');
  });

  test("502 model unavailable and Jira error", () => {
    expect(describeError(apiError(502, { error: "model_unavailable", message: "connection refused" }))).toEqual({
      title: "The model server is unavailable.",
      detail: "connection refused",
    });
    expect(describeError(apiError(502, { error: "jira_error", message: "401 Unauthorized" })).title).toBe("Jira returned an error.");
  });

  test("503 Jira not configured names the missing settings", () => {
    const e = describeError(apiError(503, { error: "jira_not_configured", message: "m", missing: ["JIRA_FLAVOR", "JIRA_BASE_URL"] }));
    expect(e).toMatchObject({ title: "Jira is not configured.", detail: "Missing settings: JIRA_FLAVOR, JIRA_BASE_URL." });
  });

  test("409 draft conflict and busy run", () => {
    expect(describeError(apiError(409, { error: "draft_conflict", current: {} })).title).toBe("This draft was changed elsewhere.");
    expect(describeError(apiError(409, { error: "run_busy" })).title).toBe("This Jira run is already executing.");
  });

  test("settings errors", () => {
    const invalid = describeError(
      apiError(422, {
        error: "invalid_settings",
        problems: [
          { field: "content", message: "required placeholder {{epic}} is missing" },
          { field: "story_points_field", message: "must be empty or look like \"customfield_10016\"" },
        ],
      }),
    );
    expect(invalid.title).toBe("This version was not saved: fix these problems first.");
    expect(invalid.list).toEqual([
      "required placeholder {{epic}} is missing",
      'story_points_field: must be empty or look like "customfield_10016"',
    ]);
    expect(describeError(apiError(409, { error: "settings_conflict" })).title).toBe(
      "Someone saved a newer version since you opened this one.",
    );
    expect(describeError(apiError(413, { error: "settings_too_large", message: "200 KB" })).title).toBe(
      "This version is too large to save.",
    );
    expect(describeError(apiError(404, { error: "unknown_document" })).title).toBe("There is no such settings page.");
  });

  test("404s, 500, unknown status, network and non-API errors", () => {
    expect(describeError(apiError(404, { error: "draft_not_found" })).title).toContain("does not exist");
    expect(describeError(apiError(500, { error: "prompt_template", message: "missing {{spec}}" }))).toEqual({
      title: "A prompt template is broken.",
      detail: "missing {{spec}}",
    });
    expect(describeError(apiError(418, "teapot")).title).toBe("Unexpected error (HTTP 418).");
    expect(describeError(new NetworkError("/api/x", new Error("down"))).title).toBe("Cannot reach the backend.");
    expect(describeError(new Error("boom"))).toEqual({ title: "Something went wrong.", detail: "boom" });
  });
});

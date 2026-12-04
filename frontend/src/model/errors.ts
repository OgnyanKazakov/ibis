// Turns API failures into plain-language messages (review-ui spec: Error display).
// Raw JSON is never the only thing shown: there is always a sentence first.

import { ApiError, NetworkError } from "../api/client";

export interface FriendlyError {
  title: string;
  /** A second sentence or the backend's own message. */
  detail?: string;
  /** Itemised details, e.g. validation errors or missing settings. */
  list?: string[];
  /** The model's raw output, shown collapsed. */
  raw?: string;
  /** The server's request ID, shown as "Reference: …" so the log line can be found. */
  reference?: string;
}

type Body = Record<string, unknown>;

const asBody = (value: unknown): Body => (value && typeof value === "object" ? (value as Body) : {});
const str = (value: unknown) => (typeof value === "string" ? value : undefined);
const strings = (value: unknown) => (Array.isArray(value) ? value.map(String) : undefined);
const num = (value: unknown) => (typeof value === "number" ? value.toLocaleString("en-US") : "?");

export function describeError(error: unknown): FriendlyError {
  const described = describe(error);
  const reference = error instanceof ApiError ? str(asBody(error.body).request_id) : undefined;
  return reference ? { ...described, reference } : described;
}

function describe(error: unknown): FriendlyError {
  if (error instanceof NetworkError) {
    return { title: "Cannot reach the backend.", detail: "Check that the service is running and try again." };
  }
  if (!(error instanceof ApiError)) {
    return { title: "Something went wrong.", detail: error instanceof Error ? error.message : String(error) };
  }

  const body = asBody(error.body);
  const kind = str(body.error);
  const message = str(body.message);

  switch (error.status) {
    case 413:
      if (kind === "context_window_exceeded") {
        return {
          title: "The PRD is too large for the model's context window.",
          detail:
            `It needs about ${num(body.estimated_tokens)} tokens (including ${num(body.output_budget)} reserved for the answer), ` +
            `but the model's limit is ${num(body.limit)} tokens. Shorten the PRD or split it into separate drafts.`,
        };
      }
      if (kind === "settings_too_large") return { title: "This version is too large to save.", detail: message };
      return { title: "This draft is too large to save.", detail: message ?? "Drafts are limited to 2 MB." };

    case 422: {
      if (kind === "invalid_settings") {
        const problems = Array.isArray(body.problems) ? (body.problems as { field?: string; message?: string }[]) : [];
        return {
          title: "This version was not saved: fix these problems first.",
          list: problems.map((p) => (p.field && p.field !== "content" ? `${p.field}: ${p.message}` : String(p.message))),
        };
      }
      const detail = Array.isArray(body.detail) ? (body.detail as { loc?: unknown[]; msg?: string }[]) : null;
      if (detail) {
        return {
          title: "Some fields are not valid.",
          list: detail.map((d) => `${(d.loc ?? []).filter((p) => p !== "body").join(".")}: ${d.msg ?? "invalid"}`),
        };
      }
      return { title: "The request was not accepted.", detail: message };
    }

    case 502:
      if (kind === "invalid_model_output") {
        return {
          title: "The model returned an answer that does not match the backlog format, even after one retry.",
          detail: "Try again, or add extra instructions to guide it.",
          list: strings(body.errors),
          raw: str(body.raw),
        };
      }
      if (kind === "model_unavailable") {
        return { title: "The model server is unavailable.", detail: message };
      }
      if (kind === "jira_error") {
        return { title: "Jira returned an error.", detail: message };
      }
      return { title: "An upstream service failed.", detail: message };

    case 503:
      if (kind === "jira_not_configured") {
        const missing = strings(body.missing) ?? [];
        return {
          title: "Jira is not configured.",
          detail: missing.length ? `Missing settings: ${missing.join(", ")}.` : message,
        };
      }
      return { title: "A service is unavailable.", detail: message };

    case 409:
      if (kind === "draft_conflict") return { title: "This draft was changed elsewhere.", detail: message };
      if (kind === "settings_conflict") return { title: "Someone saved a newer version since you opened this one.", detail: message };
      if (kind === "run_busy") return { title: "This Jira run is already executing.", detail: "Wait for it to finish." };
      return { title: "The request conflicts with the current state.", detail: message };

    case 404:
      if (kind === "draft_not_found") return { title: "This draft does not exist (it may have been deleted)." };
      if (kind === "run_not_found") return { title: "This Jira run does not exist." };
      if (kind === "unknown_document") return { title: "There is no such settings page." };
      if (kind === "version_not_found") return { title: "That version does not exist.", detail: message };
      return { title: "Not found.", detail: message };

    case 500:
      if (kind === "prompt_template") return { title: "A prompt template is broken.", detail: message };
      if (kind === "internal_error") {
        return { title: "The server hit an unexpected error.", detail: "Try again. If it keeps happening, report the reference below." };
      }
      return { title: "The backend failed unexpectedly.", detail: message };

    default:
      return { title: `Unexpected error (HTTP ${error.status}).`, detail: message };
  }
}

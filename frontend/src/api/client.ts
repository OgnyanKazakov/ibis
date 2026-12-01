// Thin fetch wrapper for the backend API. Every non-2xx answer becomes an
// ApiError carrying the status and the parsed JSON body, which
// model/errors.ts turns into a plain-language message.

import type {
  Backlog,
  Draft,
  DraftCreate,
  DraftSave,
  DraftSummary,
  EpicsProposal,
  Health,
  Plan,
  Project,
  RunView,
  TicketsProposal,
} from "./types";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly body: unknown,
    readonly path: string,
  ) {
    super(`HTTP ${status} from ${path}`);
    this.name = "ApiError";
  }
}

/** Thrown when the backend cannot be reached at all. */
export class NetworkError extends Error {
  constructor(readonly path: string, cause: unknown) {
    super(`Cannot reach the backend (${path})`, { cause });
    this.name = "NetworkError";
  }
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, {
      method,
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch (cause) {
    throw new NetworkError(path, cause);
  }
  const text = await response.text();
  let data: unknown = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = text;
    }
  }
  if (!response.ok) throw new ApiError(response.status, data, path);
  return data as T;
}

const json = { get: "GET", post: "POST", put: "PUT", del: "DELETE" } as const;

export const api = {
  health: () => request<Health>(json.get, "/api/health"),

  // Proposal
  proposeEpics: (body: { spec_text: string; project_key: string; extra_instructions?: string | null }) =>
    request<EpicsProposal>(json.post, "/api/propose/epics", body),
  proposeTickets: (body: {
    spec_text: string;
    backlog: Backlog;
    extra_instructions?: string | null;
    epic_ids?: string[] | null;
  }) => request<TicketsProposal>(json.post, "/api/propose/tickets", body),

  // Jira
  projects: () => request<Project[]>(json.get, "/api/jira/projects"),
  plan: (backlog: Backlog) => request<Plan>(json.post, "/api/jira/plan", { backlog }),
  startRun: (backlog: Backlog, draftId: string | null) =>
    request<RunView>(json.post, "/api/jira/runs", { backlog, draft_id: draftId, background: true }),
  getRun: (id: string) => request<RunView>(json.get, `/api/jira/runs/${encodeURIComponent(id)}`),
  resumeRun: (id: string) =>
    request<RunView>(json.post, `/api/jira/runs/${encodeURIComponent(id)}/resume`, { background: true }),

  // Drafts
  listDrafts: () => request<DraftSummary[]>(json.get, "/api/drafts"),
  getDraft: (id: string) => request<Draft>(json.get, `/api/drafts/${encodeURIComponent(id)}`),
  createDraft: (body: DraftCreate) => request<Draft>(json.post, "/api/drafts", body),
  saveDraft: (id: string, body: DraftSave) => request<Draft>(json.put, `/api/drafts/${encodeURIComponent(id)}`, body),
  deleteDraft: (id: string) => request<null>(json.del, `/api/drafts/${encodeURIComponent(id)}`),
};

export type Api = typeof api;

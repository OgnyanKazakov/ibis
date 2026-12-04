// Hand-written mirrors of the backend's Pydantic models (backend/src/spec2backlog).
// Kept in step by src/api/types.test.ts, which checks them against the backend's
// own sample_backlog.json fixture.

// --- Backlog (schema/backlog.py) ------------------------------------------------

export const TICKET_TYPES = ["Story", "Task", "Spike", "Bug"] as const;
export type TicketType = (typeof TICKET_TYPES)[number];

export const ESTIMATE_POINTS = [1, 2, 3, 5, 8] as const;
export type EstimatePoints = (typeof ESTIMATE_POINTS)[number];

export const SUMMARY_MAX_LENGTH = 120;

export interface Subtask {
  local_id: string;
  summary: string;
  description: string;
}

export interface Ticket {
  local_id: string;
  type: TicketType;
  summary: string;
  description: string;
  acceptance_criteria: string[];
  estimate_points: EstimatePoints | null;
  labels: string[];
  depends_on: string[];
  subtasks: Subtask[];
}

export interface EpicDraft {
  local_id: string;
  summary: string;
  goal: string;
  in_scope: string[];
  out_of_scope: string[];
  acceptance_criteria: string[];
}

export interface Epic extends EpicDraft {
  tickets: Ticket[];
}

export interface Backlog {
  project_key: string;
  epics: Epic[];
  open_questions: string[];
}

// --- Proposal (proposal/service.py) ---------------------------------------------

export interface ProposalVersions {
  rules: number | null;
  prompt: number | null;
}

export interface EpicsProposal {
  project_key: string;
  epics: EpicDraft[];
  open_questions: string[];
  versions: ProposalVersions | null;
  model: string | null;
}

export interface EpicFailure {
  epic_id: string;
  kind: "invalid_output" | "model_unavailable";
  message: string;
  errors: string[];
}

export interface TicketsProposal {
  backlog: Backlog;
  failures: EpicFailure[];
  versions: ProposalVersions | null;
  model: string | null;
}

// --- Jira (jira/plan.py, jira/runner.py, api/jira.py) ----------------------------

export type StepKind = "epic" | "ticket" | "subtask" | "link";

export interface PlanStep {
  ordinal: number;
  local_id: string;
  kind: StepKind;
  method: string;
  path: string;
  body: Record<string, unknown>;
  summary: string | null;
  blocker: string | null;
  dependent: string | null;
}

export interface SkippedLink {
  local_id: string;
  depends_on: string;
  reason: string;
}

export interface Plan {
  project_key: string;
  flavor: string;
  steps: PlanStep[];
  skipped_links: SkippedLink[];
  issue_types: string[];
  mapping_version: number | null;
}

export type ItemState = "planned" | "in_progress" | "created" | "failed" | "skipped";
export type RunStatus = "pending" | "running" | "completed" | "partial" | "failed_preflight";

export interface RunItem {
  ordinal: number;
  local_id: string;
  kind: string;
  state: ItemState;
  key: string | null;
  url: string | null;
  error: string | null;
}

export interface RunView {
  id: string;
  label: string;
  project_key: string;
  flavor: string;
  status: RunStatus;
  error: string | null;
  created_at: string;
  updated_at: string;
  draft_id: string | null;
  /** The Jira mapping version the run is pinned to. */
  mapping_version: number | null;
  /** Every mapping version the run used, in order. */
  mapping_versions: number[];
  /** The active mapping version in Settings now. */
  active_mapping_version: number | null;
  counts: Partial<Record<ItemState, number>>;
  items: RunItem[];
}

export interface Project {
  key: string;
  name: string;
}

export interface Health {
  status: string;
  llm_provider: string;
  model: string | null;
  jira_flavor: string | null;
}

// --- Drafts (api/drafts.py) -----------------------------------------------------

export const DRAFT_STEPS = ["spec", "epics", "tickets", "plan", "results"] as const;
export type DraftStep = (typeof DRAFT_STEPS)[number];

export interface DraftRun {
  id: string;
  status: RunStatus;
  created_at: string;
}

export interface DraftProposal {
  id: string;
  pass: "epics" | "tickets";
  epic_ids: string[];
  rules_version: number | null;
  prompt_version: number | null;
  model: string | null;
  created_at: string;
}

export interface Draft {
  id: string;
  title: string;
  spec_text: string;
  project_key: string;
  extra_instructions: string | null;
  step: DraftStep;
  /** Stored unvalidated: may hold half-edited content. */
  backlog: Backlog | null;
  revision: number;
  created_at: string;
  updated_at: string;
  runs: DraftRun[];
  /** Provenance of each proposal, newest first. */
  proposals: DraftProposal[];
}

export type DraftSummary = Pick<Draft, "id" | "title" | "project_key" | "step" | "revision" | "updated_at">;

export interface DraftCreate {
  spec_text: string;
  project_key: string;
  extra_instructions?: string | null;
  title?: string | null;
  step?: DraftStep;
  backlog?: Backlog | null;
}

export interface DraftSave {
  base_revision: number;
  title: string;
  spec_text: string;
  project_key: string;
  extra_instructions: string | null;
  step: DraftStep;
  backlog: Backlog | null;
}

// --- Settings (api/settings.py, versions/) --------------------------------------

export const SETTINGS_DOCUMENTS = ["rules", "prompt_epics", "prompt_tickets", "jira_mapping", "review_checks"] as const;
export type SettingsDocument = (typeof SETTINGS_DOCUMENTS)[number];

export const ISSUE_KINDS = ["Epic", "Story", "Task", "Spike", "Bug", "Sub-task"] as const;
export type IssueKind = (typeof ISSUE_KINDS)[number];

export interface JiraMapping {
  issue_types: Record<IssueKind, string>;
  story_points_field: string;
  epic_link_field: string;
  epic_name_field: string;
  link_type: string;
  default_labels: string[];
}

export interface ReviewChecksContent {
  max_tickets_per_epic: number;
  near_duplicate_similarity: number;
}

export type SettingsContent = string | JiraMapping | ReviewChecksContent;

export interface ConfigVersionMeta {
  document: SettingsDocument;
  version: number;
  author: string;
  note: string | null;
  created_at: string;
}

export interface ConfigVersion extends ConfigVersionMeta {
  content: SettingsContent;
}

export interface DiffLine {
  op: "equal" | "add" | "remove";
  text: string;
}

export interface SettingsDiff {
  document: SettingsDocument;
  from_version: number;
  to_version: number;
  lines: DiffLine[];
}

export interface SettingsProblem {
  field: string;
  message: string;
}

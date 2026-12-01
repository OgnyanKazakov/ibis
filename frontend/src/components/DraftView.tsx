// One draft: step navigation, save status, conflict handling, and the current step.

import { useState } from "react";
import { DRAFT_STEPS, type Backlog, type Draft, type DraftStep, type EpicFailure } from "../api/types";
import { useDraft, type DraftHandle, type SaveState } from "../hooks/useDraft";
import { allTickets, validate } from "../model/backlog";
import { navigate } from "../router";
import { ErrorNotice } from "./common";
import { STEP_LABELS } from "./DraftList";
import { EpicsStep } from "./EpicsStep";
import { PlanStep } from "./PlanStep";
import { ResultsStep } from "./ResultsStep";
import { SpecStep } from "./SpecStep";
import { TicketsStep } from "./TicketsStep";

/** What every step component receives. */
export interface StepProps {
  draft: Draft;
  handle: DraftHandle;
  /** Edit the backlog (no-op while there is none). */
  editBacklog: (change: (backlog: Backlog) => Backlog) => void;
  failures: EpicFailure[];
  setFailures: (failures: EpicFailure[]) => void;
}

/** Which steps can be opened now. After a run starts only Results is reachable (the backlog is locked). */
export function reachableSteps(draft: Draft): Set<DraftStep> {
  if (draft.runs.length > 0) return new Set(["results"]);
  const steps = new Set<DraftStep>(["spec"]);
  const backlog = draft.backlog;
  if (backlog) steps.add("epics");
  if (backlog && allTickets(backlog).length > 0) {
    steps.add("tickets");
    if (validate(backlog).length === 0) steps.add("plan");
  }
  return steps;
}

const SAVE_TEXT: Record<SaveState, string> = {
  saved: "Saved",
  unsaved: "Unsaved changes",
  saving: "Saving…",
  error: "Not saved",
  conflict: "Not saved: changed elsewhere",
};

function StepNav({ draft, onGo }: { draft: Draft; onGo: (step: DraftStep) => void }) {
  const reachable = reachableSteps(draft);
  return (
    <nav aria-label="Steps" className="steps">
      <ol>
        {DRAFT_STEPS.map((step, i) => (
          <li key={step}>
            <button
              type="button"
              aria-current={draft.step === step ? "step" : undefined}
              disabled={!reachable.has(step) || draft.step === step}
              onClick={() => onGo(step)}
            >
              {i + 1}. {STEP_LABELS[step]}
            </button>
          </li>
        ))}
      </ol>
    </nav>
  );
}

function ConflictDialog({ handle }: { handle: DraftHandle }) {
  if (handle.saveState !== "conflict") return null;
  return (
    <div className="notice error" role="alertdialog" aria-label="Save conflict">
      <strong>This draft was changed in another tab or by someone else.</strong>
      <p>Your latest edits are not saved. Choose which version to keep. Autosave is paused until you choose.</p>
      <div className="actions">
        <button type="button" onClick={handle.loadNewer}>
          Load the newer version (discard my edits)
        </button>
        <button type="button" className="danger" onClick={handle.overwrite}>
          Overwrite it with my version
        </button>
      </div>
    </div>
  );
}

export function DraftView({ id }: { id: string }) {
  const handle = useDraft(id);
  const [failures, setFailures] = useState<EpicFailure[]>([]);
  const { draft } = handle;

  if (handle.status === "loading") return <p>Loading draft…</p>;
  if (handle.status === "missing") {
    return (
      <div className="notice error" role="alert">
        <strong>This draft does not exist (it may have been deleted).</strong>{" "}
        <a
          href="/"
          onClick={(e) => {
            e.preventDefault();
            navigate("/");
          }}
        >
          Back to drafts
        </a>
      </div>
    );
  }
  if (handle.status === "error" || !draft) return <ErrorNotice error={handle.loadError} />;

  const editBacklog = (change: (backlog: Backlog) => Backlog) =>
    handle.edit((d) => (d.backlog ? { ...d, backlog: change(d.backlog) } : d));
  const props: StepProps = { draft, handle, editBacklog, failures, setFailures };

  return (
    <article className="draft">
      <div className="toolbar">
        <h2>{draft.title}</h2>
        <span className={`save-state ${handle.saveState}`} role="status">
          {SAVE_TEXT[handle.saveState]}
        </span>
      </div>
      <StepNav draft={draft} onGo={handle.goTo} />
      <ConflictDialog handle={handle} />
      {handle.saveState === "error" && <ErrorNotice error={handle.saveError} />}
      {draft.step === "spec" && <SpecStep {...props} />}
      {draft.step === "epics" && <EpicsStep {...props} />}
      {draft.step === "tickets" && <TicketsStep {...props} />}
      {draft.step === "plan" && <PlanStep {...props} />}
      {draft.step === "results" && <ResultsStep {...props} />}
    </article>
  );
}

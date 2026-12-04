import { useState } from "react";
import { api } from "../api/client";
import type { Backlog, Draft, Epic, EpicDraft, EpicFailure } from "../api/types";
import { addEpic, deleteEpic, fieldDomId, moveEpic, updateEpic, validate } from "../model/backlog";
import { localRecord } from "../model/provenance";
import type { DraftHandle } from "../hooks/useDraft";
import { confirmAction, ErrorNotice, ListField, OpenQuestions, ProblemList, problemKeys, SummaryField, TextField } from "./common";
import type { StepProps } from "./DraftView";

export function EpicFields({
  epic,
  invalid,
  onChange,
}: {
  epic: Epic;
  invalid: Set<string>;
  onChange: (patch: Partial<EpicDraft>) => void;
}) {
  const id = (field: string) => fieldDomId(epic.local_id, field);
  const bad = (field: string) => invalid.has(`${epic.local_id}:${field}`);
  return (
    <div className="fields">
      <SummaryField id={id("summary")} label="Summary" value={epic.summary} invalid={bad("summary")} onChange={(summary) => onChange({ summary })} />
      <TextField id={id("goal")} label="Goal" multiline value={epic.goal} onChange={(goal) => onChange({ goal })} />
      <ListField id={id("in_scope")} label="In scope" hint="one per line" value={epic.in_scope} onChange={(in_scope) => onChange({ in_scope })} />
      <ListField
        id={id("out_of_scope")}
        label="Out of scope"
        hint="one per line"
        value={epic.out_of_scope}
        onChange={(out_of_scope) => onChange({ out_of_scope })}
      />
      <ListField
        id={id("acceptance_criteria")}
        label="Acceptance criteria"
        hint="one per line"
        value={epic.acceptance_criteria}
        onChange={(acceptance_criteria) => onChange({ acceptance_criteria })}
      />
    </div>
  );
}

/** Ask the backend for tickets for the given epics; records the proposal on the draft. */
export async function generateTickets(
  draft: Draft,
  handle: DraftHandle,
  backlog: Backlog,
  epicIds: string[],
): Promise<{ backlog: Backlog; failures: EpicFailure[] }> {
  const result = await api.proposeTickets({
    spec_text: draft.spec_text,
    backlog,
    extra_instructions: draft.extra_instructions || null,
    epic_ids: epicIds,
    draft_id: draft.id,
  });
  handle.merge((d) => ({ ...d, proposals: [localRecord("tickets", epicIds, result), ...d.proposals] }));
  return result;
}

export function EpicsStep({ draft, handle, editBacklog, setFailures }: StepProps) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const backlog = draft.backlog;
  if (!backlog) return <p>Propose epics on the Spec step first.</p>;

  const problems = validate(backlog);
  const invalid = problemKeys(problems);
  const withoutTickets = backlog.epics.filter((e) => e.tickets.length === 0).map((e) => e.local_id);

  const remove = (epic: Epic) => {
    if (epic.tickets.length > 0 && !confirmAction(`Delete epic ${epic.local_id} and its ${epic.tickets.length} tickets?`)) return;
    const result = deleteEpic(backlog, epic.local_id);
    editBacklog(() => result.backlog);
    setNotice(
      result.removedDependencies > 0
        ? `Deleted ${epic.local_id}. Removed ${result.removedDependencies} dependencies on its tickets.`
        : `Deleted ${epic.local_id}.`,
    );
  };

  const next = async () => {
    if (withoutTickets.length === 0) return handle.goTo("tickets");
    setBusy(true);
    setError(null);
    try {
      const result = await generateTickets(draft, handle, backlog, withoutTickets);
      handle.edit((d) => ({ ...d, backlog: result.backlog }));
      setFailures(result.failures);
      handle.goTo("tickets");
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };

  return (
    <section>
      <h3>2. Review the epics</h3>
      <OpenQuestions questions={backlog.open_questions} />
      {notice && (
        <p className="notice info" role="status">
          {notice}
        </p>
      )}
      <fieldset disabled={busy}>
        {backlog.epics.map((epic, i) => (
          <div className="card epic" key={epic.local_id} aria-label={`Epic ${epic.local_id}`} role="group">
            <div className="card-head">
              <strong>{epic.local_id}</strong>
              {epic.tickets.length > 0 && <small>{epic.tickets.length} tickets</small>}
              <span className="spacer" />
              <button type="button" aria-label={`Move ${epic.local_id} up`} disabled={i === 0} onClick={() => editBacklog((b) => moveEpic(b, epic.local_id, -1))}>
                ↑
              </button>
              <button
                type="button"
                aria-label={`Move ${epic.local_id} down`}
                disabled={i === backlog.epics.length - 1}
                onClick={() => editBacklog((b) => moveEpic(b, epic.local_id, 1))}
              >
                ↓
              </button>
              <button type="button" className="danger" aria-label={`Delete ${epic.local_id}`} onClick={() => remove(epic)}>
                Delete
              </button>
            </div>
            <EpicFields epic={epic} invalid={invalid} onChange={(patch) => editBacklog((b) => updateEpic(b, epic.local_id, patch))} />
          </div>
        ))}
        <button type="button" onClick={() => editBacklog(addEpic)}>
          Add epic
        </button>
      </fieldset>
      <ProblemList problems={problems} title="Fix these before generating tickets:" />
      <ErrorNotice error={error} />
      <div className="actions">
        <button
          type="button"
          className="primary"
          disabled={busy || backlog.epics.length === 0 || problems.length > 0}
          onClick={next}
        >
          {busy
            ? "Generating tickets…"
            : withoutTickets.length === 0
              ? "Continue to tickets"
              : `Generate tickets (${withoutTickets.length} epic${withoutTickets.length === 1 ? "" : "s"})`}
        </button>
      </div>
    </section>
  );
}

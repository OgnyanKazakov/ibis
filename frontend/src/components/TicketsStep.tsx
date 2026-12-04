import { useState } from "react";
import { ESTIMATE_POINTS, TICKET_TYPES, type Backlog, type Epic, type EstimatePoints, type Ticket, type TicketType } from "../api/types";
import {
  addSubtask,
  addTicket,
  allIds,
  deleteSubtask,
  deleteTicket,
  dependencyOptions,
  fieldDomId,
  moveSubtask,
  moveTicket,
  moveTicketToEpic,
  updateEpic,
  updateSubtask,
  updateTicket,
  validate,
} from "../model/backlog";
import { confirmAction, ErrorNotice, ListField, OpenQuestions, ProblemList, problemKeys, SummaryField, TextField } from "./common";
import type { StepProps } from "./DraftView";
import { EpicFields, generateTickets } from "./EpicsStep";
import { provenanceText } from "../model/provenance";
import { WarningList } from "./WarningList";

type Edit = (change: (backlog: Backlog) => Backlog) => void;

function DependsOnPicker({ backlog, ticket, edit }: { backlog: Backlog; ticket: Ticket; edit: Edit }) {
  const options = dependencyOptions(backlog, ticket.local_id);
  const known = new Set(allIds(backlog));
  const unresolved = ticket.depends_on.filter((d) => !known.has(d));
  const toggle = (id: string, on: boolean) =>
    edit((b) =>
      updateTicket(b, ticket.local_id, {
        depends_on: on ? [...ticket.depends_on, id] : ticket.depends_on.filter((d) => d !== id),
      }),
    );
  return (
    <details className="depends-on">
      <summary>Depends on ({ticket.depends_on.length})</summary>
      <p className="hint">Each dependency becomes a Jira link: the chosen ticket blocks this one.</p>
      {options.map((o) => (
        <label key={o.id} className="check">
          <input type="checkbox" checked={ticket.depends_on.includes(o.id)} onChange={(e) => toggle(o.id, e.target.checked)} />
          {o.id}: {o.summary || "(no summary)"}
        </label>
      ))}
      {unresolved.map((id) => (
        <div key={id} className="unresolved">
          {id} is not in this backlog and will be skipped.{" "}
          <button type="button" className="link" onClick={() => toggle(id, false)}>
            Remove
          </button>
        </div>
      ))}
    </details>
  );
}

function TicketCard({
  backlog,
  epic,
  ticket,
  index,
  invalid,
  edit,
  onDelete,
}: {
  backlog: Backlog;
  epic: Epic;
  ticket: Ticket;
  index: number;
  invalid: Set<string>;
  edit: Edit;
  onDelete: (ticket: Ticket) => void;
}) {
  const tid = ticket.local_id;
  const id = (field: string) => fieldDomId(tid, field);
  const bad = (field: string) => invalid.has(`${tid}:${field}`);
  const patch = (p: Partial<Omit<Ticket, "local_id">>) => edit((b) => updateTicket(b, tid, p));
  return (
    <div className="card ticket" role="group" aria-label={`Ticket ${tid}`}>
      <div className="card-head">
        <strong>{tid}</strong>
        <span className="spacer" />
        <button type="button" aria-label={`Move ${tid} up`} disabled={index === 0} onClick={() => edit((b) => moveTicket(b, tid, -1))}>
          ↑
        </button>
        <button
          type="button"
          aria-label={`Move ${tid} down`}
          disabled={index === epic.tickets.length - 1}
          onClick={() => edit((b) => moveTicket(b, tid, 1))}
        >
          ↓
        </button>
        <label className="inline">
          <span>Move to</span>
          <select
            aria-label={`Move ${tid} to epic`}
            value=""
            onChange={(e) => e.target.value && edit((b) => moveTicketToEpic(b, tid, e.target.value))}
          >
            <option value="">epic…</option>
            {backlog.epics
              .filter((e) => e.local_id !== epic.local_id)
              .map((e) => (
                <option key={e.local_id} value={e.local_id}>
                  {e.local_id}: {e.summary}
                </option>
              ))}
          </select>
        </label>
        <button type="button" className="danger" aria-label={`Delete ${tid}`} onClick={() => onDelete(ticket)}>
          Delete
        </button>
      </div>
      <div className="fields">
        <div className="row">
          <label className="field">
            <span>Type</span>
            <select id={id("type")} value={ticket.type} onChange={(e) => patch({ type: e.target.value as TicketType })}>
              {TICKET_TYPES.map((t) => (
                <option key={t}>{t}</option>
              ))}
            </select>
          </label>
          <label className="field">
            <span>Points</span>
            <select
              id={id("estimate_points")}
              value={ticket.estimate_points ?? ""}
              onChange={(e) => patch({ estimate_points: e.target.value ? (Number(e.target.value) as EstimatePoints) : null })}
            >
              <option value="">–</option>
              {ESTIMATE_POINTS.map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
            </select>
          </label>
        </div>
        <SummaryField id={id("summary")} label="Summary" value={ticket.summary} invalid={bad("summary")} onChange={(summary) => patch({ summary })} />
        <TextField id={id("description")} label="Description" multiline value={ticket.description} onChange={(description) => patch({ description })} />
        <ListField
          id={id("acceptance_criteria")}
          label="Acceptance criteria"
          hint="one per line"
          value={ticket.acceptance_criteria}
          invalid={bad("acceptance_criteria")}
          onChange={(acceptance_criteria) => patch({ acceptance_criteria })}
        />
        <ListField id={id("labels")} label="Labels" hint="comma-separated" separator="commas" value={ticket.labels} onChange={(labels) => patch({ labels })} />
        <DependsOnPicker backlog={backlog} ticket={ticket} edit={edit} />
        <div className="subtasks">
          <strong>Sub-tasks ({ticket.subtasks.length})</strong>
          {ticket.subtasks.map((s, i) => (
            <div className="subtask" key={s.local_id} role="group" aria-label={`Sub-task ${s.local_id}`}>
              <div className="card-head">
                <small>{s.local_id}</small>
                <span className="spacer" />
                <button type="button" aria-label={`Move ${s.local_id} up`} disabled={i === 0} onClick={() => edit((b) => moveSubtask(b, s.local_id, -1))}>
                  ↑
                </button>
                <button
                  type="button"
                  aria-label={`Move ${s.local_id} down`}
                  disabled={i === ticket.subtasks.length - 1}
                  onClick={() => edit((b) => moveSubtask(b, s.local_id, 1))}
                >
                  ↓
                </button>
                <button type="button" className="danger" aria-label={`Delete ${s.local_id}`} onClick={() => edit((b) => deleteSubtask(b, s.local_id))}>
                  Delete
                </button>
              </div>
              <SummaryField
                id={fieldDomId(s.local_id, "summary")}
                label="Summary"
                value={s.summary}
                invalid={invalid.has(`${s.local_id}:summary`)}
                onChange={(summary) => edit((b) => updateSubtask(b, s.local_id, { summary }))}
              />
              <TextField
                id={fieldDomId(s.local_id, "description")}
                label="Description"
                value={s.description}
                onChange={(description) => edit((b) => updateSubtask(b, s.local_id, { description }))}
              />
            </div>
          ))}
          <button type="button" onClick={() => edit((b) => addSubtask(b, tid))}>
            Add sub-task to {tid}
          </button>
        </div>
      </div>
    </div>
  );
}

export function TicketsStep({ draft, handle, editBacklog, failures, setFailures }: StepProps) {
  const [busy, setBusy] = useState<string | null>(null); // epic being (re)generated, or "all"
  const [error, setError] = useState<unknown>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const backlog = draft.backlog;
  if (!backlog) return <p>Propose epics on the Spec step first.</p>;

  const problems = validate(backlog);
  const invalid = problemKeys(problems);
  const failureFor = (epicId: string) => failures.find((f) => f.epic_id === epicId);

  const removeTicket = (ticket: Ticket) => {
    const result = deleteTicket(backlog, ticket.local_id);
    editBacklog(() => result.backlog);
    setNotice(
      result.removedDependencies > 0
        ? `Deleted ${ticket.local_id}. Removed ${result.removedDependencies} ${result.removedDependencies === 1 ? "dependency" : "dependencies"} on it from other tickets.`
        : `Deleted ${ticket.local_id}.`,
    );
  };

  const regenerate = async (epic: Epic) => {
    if (epic.tickets.length > 0 && !confirmAction(`Replace the ${epic.tickets.length} tickets of ${epic.local_id} with newly generated ones?`)) {
      return;
    }
    setBusy(epic.local_id);
    setError(null);
    try {
      const result = await generateTickets(draft, handle, backlog, [epic.local_id]);
      handle.edit((d) => ({ ...d, backlog: result.backlog }));
      setFailures([...failures.filter((f) => f.epic_id !== epic.local_id), ...result.failures]);
    } catch (e) {
      setError(e);
    } finally {
      setBusy(null);
    }
  };

  return (
    <section>
      <h3>3. Review the tickets</h3>
      {provenanceText(draft.proposals) && (
        <p className="provenance" aria-label="Generated with">
          {provenanceText(draft.proposals)}
        </p>
      )}
      <OpenQuestions questions={backlog.open_questions} />
      {notice && (
        <p className="notice info" role="status">
          {notice}
        </p>
      )}
      <ErrorNotice error={error} />
      <fieldset disabled={busy !== null}>
        {backlog.epics.map((epic) => {
          const failure = failureFor(epic.local_id);
          return (
            <section className="card epic" key={epic.local_id} aria-label={`Epic ${epic.local_id}`}>
              <div className="card-head">
                <h4>
                  {epic.local_id}: {epic.summary || "(no summary)"}
                </h4>
                <span className="spacer" />
                <button type="button" onClick={() => regenerate(epic)}>
                  {busy === epic.local_id
                    ? "Generating…"
                    : failure
                      ? `Retry ${epic.local_id}`
                      : epic.tickets.length > 0
                        ? `Regenerate ${epic.local_id}`
                        : `Generate tickets for ${epic.local_id}`}
                </button>
              </div>
              {failure && (
                <div className="notice error" role="alert">
                  <strong>
                    Ticket generation failed for {epic.local_id}: {failure.message}
                  </strong>
                  {failure.errors.length > 0 && (
                    <ul>
                      {failure.errors.map((e, i) => (
                        <li key={i}>{e}</li>
                      ))}
                    </ul>
                  )}
                </div>
              )}
              <details>
                <summary>Epic details</summary>
                <EpicFields epic={epic} invalid={invalid} onChange={(patch) => editBacklog((b) => updateEpic(b, epic.local_id, patch))} />
              </details>
              {epic.tickets.map((ticket, i) => (
                <TicketCard
                  key={ticket.local_id}
                  backlog={backlog}
                  epic={epic}
                  ticket={ticket}
                  index={i}
                  invalid={invalid}
                  edit={editBacklog}
                  onDelete={removeTicket}
                />
              ))}
              <button type="button" onClick={() => editBacklog((b) => addTicket(b, epic.local_id))}>
                Add ticket to {epic.local_id}
              </button>
            </section>
          );
        })}
      </fieldset>
      <ProblemList problems={problems} title="Fix these before the dry-run:" />
      <WarningList backlog={backlog} />
      <div className="actions">
        <button type="button" className="primary" disabled={problems.length > 0 || busy !== null} onClick={() => handle.goTo("plan")}>
          Continue to dry-run
        </button>
      </div>
    </section>
  );
}

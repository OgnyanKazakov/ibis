import { useState } from "react";
import { api } from "../api/client";
import type { RunStatus } from "../api/types";
import { isActive, useRunPolling } from "../hooks/useRunPolling";
import { draftPath, navigate } from "../router";
import { ErrorNotice, OpenQuestions } from "./common";
import type { StepProps } from "./DraftView";

const STATUS_TEXT: Record<RunStatus, string> = {
  pending: "Starting…",
  running: "Creating issues in Jira…",
  completed: "Completed: every item was created.",
  partial: "Stopped before the end. Fix the cause if needed, then resume: nothing is created twice.",
  failed_preflight: "Nothing was created: the Jira project is not ready for this backlog.",
};

export function ResultsStep({ draft }: StepProps) {
  const runId = draft.runs[0]?.id;
  const { run, error, restart } = useRunPolling(runId);
  const [actionError, setActionError] = useState<unknown>(null);
  const [resuming, setResuming] = useState(false);
  const [copying, setCopying] = useState(false);

  if (!runId) return <p>No Jira run has been started from this draft yet.</p>;

  const resume = async (useCurrentMapping = false) => {
    setResuming(true);
    setActionError(null);
    try {
      restart(await api.resumeRun(runId, useCurrentMapping));
    } catch (e) {
      setActionError(e);
    } finally {
      setResuming(false);
    }
  };

  const copy = async () => {
    setCopying(true);
    try {
      const copied = await api.createDraft({
        title: `Copy of ${draft.title}`,
        spec_text: draft.spec_text,
        project_key: draft.project_key,
        extra_instructions: draft.extra_instructions,
        step: draft.backlog ? "tickets" : "spec",
        backlog: draft.backlog,
      });
      navigate(draftPath(copied.id));
    } catch (e) {
      setActionError(e);
      setCopying(false);
    }
  };

  const total = run?.items.filter((i) => i.state !== "skipped").length ?? 0;
  const created = run?.counts.created ?? 0;
  const issues = run?.items.filter((i) => i.kind !== "link") ?? [];

  return (
    <section>
      <h3>5. Results</h3>
      {draft.backlog && <OpenQuestions questions={draft.backlog.open_questions} />}
      <ErrorNotice error={error ?? actionError} />
      {!run && !error && <p>Loading the run…</p>}
      {run && (
        <>
          <div className={`notice run ${run.status}`} role="status" aria-label="Run status">
            <strong>{STATUS_TEXT[run.status]}</strong>
            <p>
              Created {created} of {total} items
              {isActive(run) && <progress max={total} value={created} aria-label="Progress" />}
            </p>
            {run.error && <p className="run-error">{run.error}</p>}
            {run.mapping_versions.length > 0 && (
              <p className="hint" aria-label="Jira mapping versions">
                Jira mapping: {run.mapping_versions.map((v) => `v${v}`).join(" → ")}
              </p>
            )}
            <p className="hint">
              Every issue carries the label <code>{run.label}</code>, so the batch can be found in Jira with{" "}
              <code>labels = {run.label}</code>.
            </p>
          </div>
          {(run.status === "partial" || run.status === "failed_preflight") && (
            <div className="actions">
              <button type="button" className="primary" disabled={resuming} onClick={() => resume()}>
                {resuming ? "Resuming…" : "Resume"}
              </button>
              {run.active_mapping_version !== null && run.active_mapping_version !== run.mapping_version && (
                <>
                  <button type="button" disabled={resuming} onClick={() => resume(true)}>
                    Resume with current mapping (v{run.active_mapping_version})
                  </button>
                  <small>
                    Resume keeps the Jira mapping this run started with (v{run.mapping_version}). Use the current one if you
                    fixed the mapping in Settings.
                  </small>
                </>
              )}
            </div>
          )}
          <table className="items" aria-label="Run items">
            <thead>
              <tr>
                <th>#</th>
                <th>Item</th>
                <th>Kind</th>
                <th>State</th>
                <th>Jira</th>
              </tr>
            </thead>
            <tbody>
              {run.items.map((item) => (
                <tr key={item.ordinal} className={item.state}>
                  <td>{item.ordinal}</td>
                  <td>{item.local_id.replace(">", " depends on ")}</td>
                  <td>{item.kind}</td>
                  <td>{item.state.replace("_", " ")}</td>
                  <td>
                    {item.url ? (
                      <a href={item.url} target="_blank" rel="noreferrer">
                        {item.key}
                      </a>
                    ) : (
                      item.key
                    )}
                    {item.error && <div className="item-error">{item.error}</div>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="hint">{issues.filter((i) => i.key).length} Jira issues linked above.</p>
        </>
      )}
      <div className="actions">
        <p className="hint">This backlog is locked because a Jira run was started from it.</p>
        <button type="button" disabled={copying} onClick={copy}>
          Copy into a new draft
        </button>
      </div>
    </section>
  );
}

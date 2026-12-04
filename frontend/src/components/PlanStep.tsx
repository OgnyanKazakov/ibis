import { useEffect, useState } from "react";
import { api, ApiError } from "../api/client";
import type { Plan, PlanStep as Step } from "../api/types";
import { useAppInfo } from "../App";
import { problemsFromDetail, type Problem, type ValidationDetail } from "../model/backlog";
import { confirmAction, ErrorNotice, OpenQuestions } from "./common";
import { useWarningCount, WarningList } from "./WarningList";
import type { StepProps } from "./DraftView";

const KIND_LABELS: Record<Step["kind"], string> = { epic: "Epics", ticket: "Tickets", subtask: "Sub-tasks", link: "Links" };

function describeStep(step: Step): string {
  if (step.kind === "link") return `${step.blocker} blocks ${step.dependent}`;
  return `${step.local_id}: ${step.summary ?? ""}`;
}

export function PlanStep({ draft, handle }: StepProps) {
  const { jiraConfigured, health } = useAppInfo();
  const [plan, setPlan] = useState<Plan | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [problems, setProblems] = useState<Problem[]>([]);
  const [starting, setStarting] = useState(false);
  const backlog = draft.backlog;
  const warningCount = useWarningCount(backlog);

  useEffect(() => {
    if (!backlog) return;
    let cancelled = false;
    api.plan(backlog).then(
      (p) => !cancelled && setPlan(p),
      (e: unknown) => {
        if (cancelled) return;
        const detail = e instanceof ApiError && e.status === 422 ? (e.body as { detail?: unknown }).detail : undefined;
        if (Array.isArray(detail)) setProblems(problemsFromDetail(backlog, detail as ValidationDetail[]));
        else setError(e);
      },
    );
    return () => {
      cancelled = true;
    };
    // The plan is for the backlog as it was when the step opened; editing happens on the Tickets step.
  }, []);

  if (!backlog) return <p>Nothing to plan yet.</p>;

  const byKind = (kind: Step["kind"]) => plan?.steps.filter((s) => s.kind === kind).length ?? 0;
  const issues = byKind("epic") + byKind("ticket") + byKind("subtask");
  const links = byKind("link");

  const create = async () => {
    if (!plan) return;
    const warningNote =
      warningCount > 0 ? ` There ${warningCount === 1 ? "is 1 open review warning" : `are ${warningCount} open review warnings`}.` : "";
    const ok = confirmAction(
      `Create ${issues} issues and ${links} links in Jira project ${plan.project_key}?${warningNote} This writes to Jira and cannot be undone from here.`,
    );
    if (!ok) return;
    setStarting(true);
    setError(null);
    try {
      const run = await api.startRun(backlog, draft.id);
      handle.merge((d) => ({ ...d, runs: [{ id: run.id, status: run.status, created_at: run.created_at }, ...d.runs] }));
      handle.goTo("results");
    } catch (e) {
      setError(e);
      setStarting(false);
    }
  };

  return (
    <section>
      <h3>4. Dry-run</h3>
      <p className="hint">Exactly what will be sent to Jira, in order. Nothing has been written yet.</p>
      <OpenQuestions questions={backlog.open_questions} />
      {problems.length > 0 && (
        <div className="notice error" role="alert">
          <strong>The backend rejected the backlog. Go back to the Tickets step and fix:</strong>
          <ul>
            {problems.map((p, i) => (
              <li key={i}>{p.message}</li>
            ))}
          </ul>
          <button type="button" onClick={() => handle.goTo("tickets")}>
            Back to tickets
          </button>
        </div>
      )}
      <ErrorNotice error={error} />
      {!plan && problems.length === 0 && !error && <p>Computing the plan…</p>}
      {plan && (
        <>
          <dl className="plan-summary" aria-label="Plan summary">
            {(["epic", "ticket", "subtask", "link"] as const).map((kind) => (
              <div key={kind}>
                <dt>{KIND_LABELS[kind]}</dt>
                <dd>{byKind(kind)}</dd>
              </div>
            ))}
            <div>
              <dt>Project</dt>
              <dd>{plan.project_key}</dd>
            </div>
            <div>
              <dt>Jira issue types needed</dt>
              <dd>{plan.issue_types.join(", ")}</dd>
            </div>
          </dl>
          {plan.skipped_links.length > 0 && (
            <div className="notice warning">
              <strong>Dependencies that will be skipped:</strong>
              <ul>
                {plan.skipped_links.map((s) => (
                  <li key={`${s.local_id}>${s.depends_on}`}>
                    {s.local_id} depends on {s.depends_on}: {s.reason}
                  </li>
                ))}
              </ul>
            </div>
          )}
          <ol className="plan-steps" aria-label="Planned requests">
            {plan.steps.map((step) => (
              <li key={step.ordinal}>
                <details>
                  <summary>
                    <code>
                      {step.method} {step.path}
                    </code>{" "}
                    {describeStep(step)}
                  </summary>
                  <pre>{JSON.stringify(step.body, null, 2)}</pre>
                </details>
              </li>
            ))}
          </ol>
          <WarningList backlog={backlog} jump={false} />
          {health && !jiraConfigured && (
            <p className="notice info">Jira creation is not configured on this server, so the backlog cannot be created from here.</p>
          )}
          <div className="actions">
            <button type="button" className="primary" disabled={starting || !jiraConfigured} onClick={create}>
              {starting ? "Starting…" : `Create ${issues} issues in ${plan.project_key}`}
            </button>
          </div>
        </>
      )}
    </section>
  );
}

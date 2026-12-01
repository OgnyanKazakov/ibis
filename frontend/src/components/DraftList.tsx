import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import type { DraftStep, DraftSummary } from "../api/types";
import { draftPath, navigate } from "../router";
import { confirmAction, ErrorNotice } from "./common";

export const STEP_LABELS: Record<DraftStep, string> = {
  spec: "Spec",
  epics: "Epics",
  tickets: "Tickets",
  plan: "Dry-run",
  results: "Results",
};

const when = (iso: string) => new Date(iso).toLocaleString();

export function DraftList() {
  const [drafts, setDrafts] = useState<DraftSummary[] | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [creating, setCreating] = useState(false);

  const load = useCallback(() => {
    api.listDrafts().then(setDrafts, (e: unknown) => {
      setError(e);
      setDrafts([]);
    });
  }, []);
  useEffect(load, [load]);

  const create = async () => {
    setCreating(true);
    try {
      const draft = await api.createDraft({ spec_text: "", project_key: "" });
      navigate(draftPath(draft.id));
    } catch (e) {
      setError(e);
      setCreating(false);
    }
  };

  const remove = async (draft: DraftSummary) => {
    if (!confirmAction(`Delete the draft "${draft.title}"? Jira issues already created are not affected.`)) return;
    try {
      await api.deleteDraft(draft.id);
      setDrafts((list) => (list ?? []).filter((d) => d.id !== draft.id));
    } catch (e) {
      setError(e);
    }
  };

  return (
    <section>
      <div className="toolbar">
        <h2>Drafts</h2>
        <button type="button" className="primary" onClick={create} disabled={creating}>
          New draft
        </button>
      </div>
      <ErrorNotice error={error} onDismiss={() => setError(null)} />
      {drafts === null && <p>Loading drafts…</p>}
      {drafts?.length === 0 && !error && <p>No drafts yet. Start one and paste a PRD.</p>}
      {drafts && drafts.length > 0 && (
        <table className="drafts">
          <thead>
            <tr>
              <th>Title</th>
              <th>Project</th>
              <th>Step</th>
              <th>Updated</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {drafts.map((d) => (
              <tr key={d.id}>
                <td>
                  <a
                    href={draftPath(d.id)}
                    onClick={(e) => {
                      e.preventDefault();
                      navigate(draftPath(d.id));
                    }}
                  >
                    {d.title}
                  </a>
                </td>
                <td>{d.project_key || "—"}</td>
                <td>{STEP_LABELS[d.step]}</td>
                <td>{when(d.updated_at)}</td>
                <td>
                  <button type="button" className="link danger" onClick={() => remove(d)} aria-label={`Delete ${d.title}`}>
                    Delete
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}

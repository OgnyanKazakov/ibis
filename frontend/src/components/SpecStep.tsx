import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { Draft, Project } from "../api/types";
import { useAppInfo } from "../App";
import { fromEpicsProposal } from "../model/backlog";
import { localRecord } from "../model/provenance";
import { confirmAction, ErrorNotice } from "./common";
import type { StepProps } from "./DraftView";

function ProjectPicker({ draft, onChange }: { draft: Draft; onChange: (key: string) => void }) {
  const { health, jiraConfigured } = useAppInfo();
  const [projects, setProjects] = useState<Project[] | null>(null);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    if (!jiraConfigured) return;
    api.projects().then(setProjects, setError);
  }, [jiraConfigured]);

  if (jiraConfigured && projects && !error) {
    const known = projects.some((p) => p.key === draft.project_key);
    return (
      <label className="field">
        <span>Jira project</span>
        <select id="field-project-project_key" value={draft.project_key} onChange={(e) => onChange(e.target.value)}>
          {!known && <option value={draft.project_key}>{draft.project_key ? draft.project_key : "Choose a project…"}</option>}
          {projects.map((p) => (
            <option key={p.key} value={p.key}>
              {p.key}: {p.name}
            </option>
          ))}
        </select>
      </label>
    );
  }
  return (
    <>
      {health && !jiraConfigured && (
        <p className="notice info">
          Jira creation is not configured on this server. You can still propose and edit a backlog; type the project
          key by hand.
        </p>
      )}
      {error !== null && <ErrorNotice error={error} />}
      <label className="field">
        <span>Jira project key</span>
        <input
          id="field-project-project_key"
          value={draft.project_key}
          placeholder="e.g. LM"
          onChange={(e) => onChange(e.target.value.trim().toUpperCase())}
        />
      </label>
    </>
  );
}

export function SpecStep({ draft, handle }: StepProps) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const ready = draft.spec_text.trim() !== "" && draft.project_key.trim() !== "";

  const setProject = (key: string) =>
    handle.edit((d) => ({ ...d, project_key: key, backlog: d.backlog ? { ...d.backlog, project_key: key } : d.backlog }));

  const propose = async () => {
    if (draft.backlog && draft.backlog.epics.length > 0) {
      if (!confirmAction("Proposing again replaces the current epics and tickets. Continue?")) return;
    }
    setBusy(true);
    setError(null);
    try {
      const proposal = await api.proposeEpics({
        spec_text: draft.spec_text,
        project_key: draft.project_key,
        extra_instructions: draft.extra_instructions || null,
        draft_id: draft.id,
      });
      handle.merge((d) => ({ ...d, proposals: [localRecord("epics", [], proposal), ...d.proposals] }));
      handle.edit((d) => ({ ...d, backlog: fromEpicsProposal(proposal) }));
      handle.goTo("epics");
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  };

  return (
    <section>
      <h3>1. Paste the PRD</h3>
      <fieldset disabled={busy}>
        <label className="field">
          <span>PRD (markdown or plain text)</span>
          <textarea
            id="field-spec-spec_text"
            rows={16}
            value={draft.spec_text}
            onChange={(e) => handle.edit((d) => ({ ...d, spec_text: e.target.value }))}
          />
        </label>
        <ProjectPicker draft={draft} onChange={setProject} />
        <label className="field">
          <span>Extra instructions (optional)</span>
          <input
            value={draft.extra_instructions ?? ""}
            placeholder='e.g. "mobile only"'
            onChange={(e) => handle.edit((d) => ({ ...d, extra_instructions: e.target.value || null }))}
          />
        </label>
      </fieldset>
      <ErrorNotice error={error} />
      <div className="actions">
        <button type="button" className="primary" disabled={!ready || busy} onClick={propose}>
          {busy ? "Proposing epics…" : "Propose epics"}
        </button>
        {!ready && <small>Paste the PRD and choose a project first.</small>}
      </div>
    </section>
  );
}

// Settings: the architect-editable breakdown rules, prompts and Jira mapping.
// Each tab edits one versioned document. A save becomes the live version for
// the next proposal or run; history, diff and restore make every change
// attributable and reversible.

import { useEffect, useState } from "react";
import { api } from "../api/client";
import {
  ISSUE_KINDS,
  SETTINGS_DOCUMENTS,
  type ConfigVersion,
  type DiffLine,
  type JiraMapping,
  type ReviewChecksContent,
  type SettingsDocument,
} from "../api/types";
import { useSettingsDocument, type SettingsHandle } from "../hooks/useSettingsDocument";
import { navigate, settingsPath } from "../router";
import { confirmAction, ErrorNotice, ListField, TextField } from "./common";

export const DOCUMENT_LABELS: Record<SettingsDocument, string> = {
  rules: "Breakdown rules",
  prompt_epics: "Epics prompt",
  prompt_tickets: "Tickets prompt",
  jira_mapping: "Jira mapping",
  review_checks: "Review checks",
};

const DESCRIPTIONS: Record<SettingsDocument, string> = {
  rules: "Team conventions for sizing and splitting work. Inserted into both prompts as {{rules}}.",
  prompt_epics: "System prompt for pass 1, which proposes the epics.",
  prompt_tickets: "System prompt for pass 2, which proposes the tickets and sub-tasks of one epic.",
  jira_mapping: "How backlog items map onto Jira issue types and fields. Used by the dry-run and by new runs.",
  review_checks:
    "Limits for the review warnings on the Tickets and Dry-run steps. Warnings never block creating the backlog.",
};

/** Placeholders per prompt: name -> [required, what it holds]. */
const PLACEHOLDER_HELP: Partial<Record<SettingsDocument, [string, boolean, string][]>> = {
  prompt_epics: [
    ["rules", true, "the active breakdown rules"],
    ["schema", true, "the JSON Schema of the answer, with field descriptions"],
    ["extra_instructions", false, "the TL's extra instructions, or (none)"],
  ],
  prompt_tickets: [
    ["rules", true, "the active breakdown rules"],
    ["schema", true, "the JSON Schema of the answer, with field descriptions"],
    ["extra_instructions", false, "the TL's extra instructions, or (none)"],
    ["epic", true, "the epic being broken down, as JSON"],
    ["other_epics", false, "the other epics, one per line, for context"],
  ],
};

const AUTHOR_KEY = "s2b.author";

function readAuthor(): string {
  try {
    return window.localStorage.getItem(AUTHOR_KEY) ?? "";
  } catch {
    return "";
  }
}

function rememberAuthor(name: string): void {
  try {
    window.localStorage.setItem(AUTHOR_KEY, name);
  } catch {
    // Storage blocked (private window, policy): the name just isn't remembered.
  }
}

const when = (iso: string) => new Date(iso).toLocaleString();

// --- Editors ------------------------------------------------------------------------------

function MappingForm({ mapping, onChange }: { mapping: JiraMapping; onChange: (m: JiraMapping) => void }) {
  const set = (patch: Partial<JiraMapping>) => onChange({ ...mapping, ...patch });
  return (
    <div className="mapping-form">
      <fieldset>
        <legend>Jira issue type names</legend>
        <p className="hint">The exact (case-sensitive) issue type names in your Jira projects. No Spike type? Use Task.</p>
        <div className="row wrap">
          {ISSUE_KINDS.map((kind) => (
            <TextField
              key={kind}
              id={`mapping-type-${kind}`}
              label={kind}
              value={mapping.issue_types[kind]}
              onChange={(value) => set({ issue_types: { ...mapping.issue_types, [kind]: value } })}
            />
          ))}
        </div>
      </fieldset>
      <fieldset>
        <legend>Fields</legend>
        <p className="hint">Custom field IDs look like customfield_10016. Leave a field empty to not use it.</p>
        <TextField id="mapping-story_points_field" label="Story points field" value={mapping.story_points_field} onChange={(v) => set({ story_points_field: v })} />
        <TextField id="mapping-epic_link_field" label="Epic Link field (Data Center)" value={mapping.epic_link_field} onChange={(v) => set({ epic_link_field: v })} />
        <TextField id="mapping-epic_name_field" label="Epic Name field (Data Center)" value={mapping.epic_name_field} onChange={(v) => set({ epic_name_field: v })} />
        <TextField id="mapping-link_type" label="Link type" value={mapping.link_type} onChange={(v) => set({ link_type: v })} />
        <ListField
          id="mapping-default_labels"
          label="Default labels"
          hint="comma-separated, added to every created issue"
          separator="commas"
          value={mapping.default_labels}
          onChange={(default_labels) => set({ default_labels })}
        />
      </fieldset>
    </div>
  );
}

function NumberField({
  id,
  label,
  hint,
  value,
  step,
  min,
  max,
  onChange,
}: {
  id: string;
  label: string;
  hint: string;
  value: number;
  step: number;
  min: number;
  max: number;
  onChange: (value: number) => void;
}) {
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        type="number"
        inputMode="decimal"
        step={step}
        min={min}
        max={max}
        aria-describedby={`${id}-hint`}
        value={Number.isFinite(value) ? value : ""}
        onChange={(e) => onChange(e.target.value === "" ? Number.NaN : Number(e.target.value))}
      />
      <small id={`${id}-hint`} className="hint">
        {hint}
      </small>
    </div>
  );
}

function ReviewChecksForm({ checks, onChange }: { checks: ReviewChecksContent; onChange: (c: ReviewChecksContent) => void }) {
  return (
    <div className="review-checks-form">
      <NumberField
        id="checks-max_tickets_per_epic"
        label="Maximum tickets per epic"
        hint="Warn when an epic has more tickets than this (1–100). Keep it in line with the breakdown rules."
        value={checks.max_tickets_per_epic}
        step={1}
        min={1}
        max={100}
        onChange={(max_tickets_per_epic) => onChange({ ...checks, max_tickets_per_epic })}
      />
      <NumberField
        id="checks-near_duplicate_similarity"
        label="Near-duplicate similarity"
        hint="Warn when two summaries are at least this similar (0.5–1.0). Higher means fewer, closer matches; 1.0 flags only exact duplicates."
        value={checks.near_duplicate_similarity}
        step={0.01}
        min={0.5}
        max={1}
        onChange={(near_duplicate_similarity) => onChange({ ...checks, near_duplicate_similarity })}
      />
    </div>
  );
}

function PlaceholderHelp({ document }: { document: SettingsDocument }) {
  const help = PLACEHOLDER_HELP[document];
  if (!help) return null;
  return (
    <section className="placeholder-help" aria-label="Placeholders">
      <strong>Placeholders this prompt can use</strong>
      <ul>
        {help.map(([name, required, what]) => (
          <li key={name}>
            <code>{`{{${name}}}`}</code> {required && <em>(required)</em>}: {what}
          </li>
        ))}
      </ul>
      <p className="hint">The PRD itself is never put into the prompt: it is sent as a separate message.</p>
    </section>
  );
}

// --- History, view and diff -------------------------------------------------------------

type Panel = { kind: "view"; version: ConfigVersion } | { kind: "diff"; from: number; to: number; lines: DiffLine[] };

function DiffView({ lines }: { lines: DiffLine[] }) {
  const changed = lines.filter((l) => l.op !== "equal").length;
  return (
    <>
      <p className="hint">{changed === 0 ? "No differences." : `${changed} changed line${changed === 1 ? "" : "s"}.`}</p>
      <pre className="diff">
        {lines.map((line, i) => (
          <div
            key={i}
            className={`diff-line ${line.op}`}
            aria-label={line.op === "add" ? "added" : line.op === "remove" ? "removed" : undefined}
          >
            <span className="diff-sign">{line.op === "add" ? "+" : line.op === "remove" ? "−" : " "}</span>
            {line.text}
          </div>
        ))}
      </pre>
    </>
  );
}

function History({
  document,
  handle,
  author,
}: {
  document: SettingsDocument;
  handle: SettingsHandle;
  author: string;
}) {
  const [panel, setPanel] = useState<Panel | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const activeVersion = handle.active?.version ?? 0;

  const view = async (version: number) => {
    setError(null);
    try {
      setPanel({ kind: "view", version: await api.settingVersion(document, version) });
    } catch (e) {
      setError(e);
    }
  };

  const diff = async (from: number, to: number) => {
    setError(null);
    try {
      const result = await api.settingDiff(document, from, to);
      setPanel({ kind: "diff", from: result.from_version, to: result.to_version, lines: result.lines });
    } catch (e) {
      setError(e);
    }
  };

  const restore = async (version: number) => {
    if (!author.trim()) {
      setNotice("Fill in Your name above before restoring.");
      return;
    }
    const ok = confirmAction(
      `Make version ${version} of the ${DOCUMENT_LABELS[document]} active again? It becomes version ${activeVersion + 1}; nothing is deleted.`,
    );
    if (!ok) return;
    setNotice(null);
    if (await handle.restore(version, author)) {
      setPanel(null);
      setNotice(`Restored version ${version} as version ${activeVersion + 1}.`);
    }
  };

  return (
    <section className="history" aria-label="History">
      <h4>History</h4>
      {notice && (
        <p className="notice info" role="status">
          {notice}
        </p>
      )}
      <ErrorNotice error={error} />
      <table aria-label="Versions">
        <thead>
          <tr>
            <th>Version</th>
            <th>Author</th>
            <th>When</th>
            <th>Note</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {handle.history.map((v) => (
            <tr key={v.version}>
              <td>
                v{v.version}
                {v.version === activeVersion && <em> (active)</em>}
              </td>
              <td>{v.author}</td>
              <td>{when(v.created_at)}</td>
              <td>{v.note}</td>
              <td className="actions-cell">
                <button type="button" className="link" onClick={() => view(v.version)} aria-label={`View version ${v.version}`}>
                  View
                </button>
                {v.version > 1 && (
                  <button
                    type="button"
                    className="link"
                    onClick={() => diff(v.version - 1, v.version)}
                    aria-label={`Diff version ${v.version} with previous`}
                  >
                    Diff with previous
                  </button>
                )}
                {v.version !== activeVersion && (
                  <>
                    <button
                      type="button"
                      className="link"
                      onClick={() => diff(v.version, activeVersion)}
                      aria-label={`Diff version ${v.version} with active`}
                    >
                      Diff with active
                    </button>
                    <button
                      type="button"
                      className="link"
                      disabled={handle.busy}
                      onClick={() => restore(v.version)}
                      aria-label={`Restore version ${v.version}`}
                    >
                      Restore
                    </button>
                  </>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {panel && (
        <section className="card" aria-label={panel.kind === "view" ? `Version ${panel.version.version}` : `Diff v${panel.from} to v${panel.to}`}>
          <div className="card-head">
            <strong>
              {panel.kind === "view" ? `Version ${panel.version.version} by ${panel.version.author}` : `Changes from v${panel.from} to v${panel.to}`}
            </strong>
            <span className="spacer" />
            <button type="button" onClick={() => setPanel(null)}>
              Close
            </button>
          </div>
          {panel.kind === "view" ? (
            <pre className="version-content">
              {typeof panel.version.content === "string" ? panel.version.content : JSON.stringify(panel.version.content, null, 2)}
            </pre>
          ) : (
            <DiffView lines={panel.lines} />
          )}
        </section>
      )}
    </section>
  );
}

// --- One document tab ---------------------------------------------------------------------

function DocumentEditor({ document }: { document: SettingsDocument }) {
  const handle = useSettingsDocument(document);
  const [author, setAuthor] = useState(readAuthor);
  const [note, setNote] = useState("");
  const [saved, setSaved] = useState<number | null>(null);

  if (handle.status === "loading") return <p>Loading…</p>;
  if (handle.status === "error" || !handle.active || handle.content === null) return <ErrorNotice error={handle.loadError} />;
  const active = handle.active;

  const save = async () => {
    rememberAuthor(author.trim());
    setSaved(null);
    if (await handle.save(author, note)) {
      setNote("");
      setSaved(active.version + 1);
    }
  };

  return (
    <section aria-label={DOCUMENT_LABELS[document]}>
      <p className="hint">{DESCRIPTIONS[document]}</p>
      <p className="active-version" aria-label="Active version">
        Active: <strong>version {active.version}</strong> by {active.author}, {when(active.created_at)}
        {active.note && <> · “{active.note}”</>}
      </p>
      {saved !== null && (
        <p className="notice info" role="status">
          Saved as version {saved}. It applies to the next proposal or run.
        </p>
      )}
      {handle.conflict && (
        <div className="notice error" role="alert">
          <strong>Someone saved a newer version (v{handle.conflict.version} by {handle.conflict.author}) since you opened this one.</strong>
          <p>Your edits are not saved.</p>
          <button type="button" onClick={handle.loadNewer}>
            Load the newer version (discard my edits)
          </button>
        </div>
      )}
      {handle.problems.length > 0 && (
        <div className="notice error" role="alert">
          <strong>This version was not saved: fix these problems first.</strong>
          <ul>
            {handle.problems.map((p, i) => (
              <li key={i}>{p.field && p.field !== "content" ? `${p.field}: ${p.message}` : p.message}</li>
            ))}
          </ul>
        </div>
      )}
      <ErrorNotice error={handle.error} />

      <fieldset disabled={handle.busy}>
        {document === "jira_mapping" ? (
          <MappingForm mapping={handle.content as JiraMapping} onChange={handle.setContent} />
        ) : document === "review_checks" ? (
          <ReviewChecksForm checks={handle.content as ReviewChecksContent} onChange={handle.setContent} />
        ) : (
          <>
            <PlaceholderHelp document={document} />
            <label className="field">
              <span>{DOCUMENT_LABELS[document]}</span>
              <textarea
                className="mono"
                rows={22}
                value={handle.content as string}
                spellCheck={false}
                onChange={(e) => handle.setContent(e.target.value)}
              />
            </label>
          </>
        )}
        <div className="row">
          <TextField id={`author-${document}`} label="Your name" value={author} onChange={setAuthor} />
          <TextField id={`note-${document}`} label="Note (optional)" value={note} onChange={setNote} />
        </div>
        <div className="actions">
          <button type="button" className="primary" disabled={!handle.dirty || !author.trim() || handle.busy} onClick={save}>
            Save as version {active.version + 1}
          </button>
          <button type="button" disabled={!handle.dirty || handle.busy} onClick={() => handle.setContent(structuredClone(active.content))}>
            Discard changes
          </button>
          {!handle.dirty && <small>No changes yet.</small>}
          {handle.dirty && !author.trim() && <small>Fill in Your name to save.</small>}
        </div>
      </fieldset>
      <History document={document} handle={handle} author={author} />
    </section>
  );
}

// --- The page -------------------------------------------------------------------------------

export function SettingsPage({ document }: { document: string | null }) {
  const current = (document ?? "rules") as SettingsDocument;
  const known = (SETTINGS_DOCUMENTS as readonly string[]).includes(current);

  useEffect(() => {
    if (document === null) navigate(settingsPath("rules"), { replace: true });
  }, [document]);

  return (
    <section className="settings">
      <h2>Settings</h2>
      <p className="hint">
        Changes apply to the next proposal or Jira run for everyone. Every save is a new version you can compare with and
        restore.
      </p>
      <nav aria-label="Settings documents" className="tabs">
        {SETTINGS_DOCUMENTS.map((doc) => (
          <a
            key={doc}
            href={settingsPath(doc)}
            aria-current={doc === current ? "page" : undefined}
            onClick={(e) => {
              e.preventDefault();
              navigate(settingsPath(doc));
            }}
          >
            {DOCUMENT_LABELS[doc]}
          </a>
        ))}
      </nav>
      {known ? (
        <DocumentEditor key={current} document={current} />
      ) : (
        <div className="notice error" role="alert">
          <strong>There is no such settings page.</strong>
        </div>
      )}
    </section>
  );
}

// Small shared widgets: error notice, list/summary fields, open questions, problem list.

import { useEffect, useId, useState } from "react";
import { SUMMARY_MAX_LENGTH } from "../api/types";
import { fieldDomId, type Problem } from "../model/backlog";
import { describeError, type FriendlyError } from "../model/errors";

export function ErrorNotice({ error, onDismiss }: { error: unknown; onDismiss?: () => void }) {
  if (!error) return null;
  const e: FriendlyError = describeError(error);
  return (
    <div className="notice error" role="alert">
      <strong>{e.title}</strong>
      {e.detail && <p>{e.detail}</p>}
      {e.list && e.list.length > 0 && (
        <ul>
          {e.list.map((item, i) => (
            <li key={i}>{item}</li>
          ))}
        </ul>
      )}
      {e.reference && <p className="reference">Reference: {e.reference}</p>}
      {e.raw && (
        <details>
          <summary>Raw model output</summary>
          <pre>{e.raw}</pre>
        </details>
      )}
      {onDismiss && (
        <button type="button" className="link" onClick={onDismiss}>
          Dismiss
        </button>
      )}
    </div>
  );
}

/** Ask the TL to confirm a destructive or outward-facing action. */
export const confirmAction = (message: string) => window.confirm(message);

interface FieldProps {
  id: string;
  label: string;
  invalid?: boolean;
}

/** A one-line summary with a live length counter; over-long values are marked, not cut. */
export function SummaryField({
  id,
  label,
  value,
  invalid,
  onChange,
}: FieldProps & { value: string; onChange: (value: string) => void }) {
  const over = value.length > SUMMARY_MAX_LENGTH;
  return (
    <label className="field">
      <span>{label}</span>
      <input
        id={id}
        value={value}
        aria-invalid={invalid || over || undefined}
        className={invalid || over ? "invalid" : undefined}
        onChange={(e) => onChange(e.target.value)}
      />
      <small className={over ? "over" : undefined}>
        {value.length}/{SUMMARY_MAX_LENGTH}
      </small>
    </label>
  );
}

export function TextField({
  id,
  label,
  value,
  multiline,
  invalid,
  onChange,
}: FieldProps & { value: string; multiline?: boolean; onChange: (value: string) => void }) {
  return (
    <label className="field">
      <span>{label}</span>
      {multiline ? (
        <textarea id={id} rows={3} value={value} aria-invalid={invalid || undefined} onChange={(e) => onChange(e.target.value)} />
      ) : (
        <input id={id} value={value} aria-invalid={invalid || undefined} onChange={(e) => onChange(e.target.value)} />
      )}
    </label>
  );
}

const sameList = (a: string[], b: string[]) => a.length === b.length && a.every((x, i) => x === b[i]);

/**
 * A list of strings edited as text: one item per line (or per comma).
 * Keeps the raw text while typing, so blank lines don't vanish mid-edit.
 */
export function ListField({
  id,
  label,
  value,
  invalid,
  separator = "lines",
  hint,
  onChange,
}: FieldProps & {
  value: string[];
  separator?: "lines" | "commas";
  hint?: string;
  onChange: (value: string[]) => void;
}) {
  const join = (items: string[]) => items.join(separator === "lines" ? "\n" : ", ");
  const split = (text: string) =>
    text
      .split(separator === "lines" ? "\n" : ",")
      .map((s) => s.trim())
      .filter(Boolean);
  const [text, setText] = useState(() => join(value));
  useEffect(() => {
    // Follow external changes (load newer, regenerate) without disturbing local typing.
    if (!sameList(split(text), value)) setText(join(value));
  }, [value]);
  return (
    <label className="field">
      <span>
        {label} {hint && <small>({hint})</small>}
      </span>
      {separator === "lines" ? (
        <textarea
          id={id}
          rows={Math.max(2, value.length + 1)}
          value={text}
          aria-invalid={invalid || undefined}
          className={invalid ? "invalid" : undefined}
          onChange={(e) => {
            setText(e.target.value);
            const items = split(e.target.value);
            if (!sameList(items, value)) onChange(items);
          }}
        />
      ) : (
        <input
          id={id}
          value={text}
          aria-invalid={invalid || undefined}
          onChange={(e) => {
            setText(e.target.value);
            const items = split(e.target.value);
            if (!sameList(items, value)) onChange(items);
          }}
        />
      )}
    </label>
  );
}

export function OpenQuestions({ questions }: { questions: string[] }) {
  const headingId = useId();
  if (questions.length === 0) return null;
  return (
    <section className="open-questions" aria-labelledby={headingId}>
      <h3 id={headingId}>Open questions ({questions.length})</h3>
      <p className="hint">Gaps the model found in the PRD. Resolve them with the PM; they are not sent to Jira.</p>
      <ol>
        {questions.map((q, i) => (
          <li key={i}>{q}</li>
        ))}
      </ol>
    </section>
  );
}

export function focusField(itemId: string, field: string) {
  const el = document.getElementById(fieldDomId(itemId, field));
  if (!el) return;
  // Open any collapsed section (e.g. "Epic details") so the field can take focus.
  for (let parent = el.parentElement; parent; parent = parent.parentElement) {
    if (parent instanceof HTMLDetailsElement) parent.open = true;
  }
  el.scrollIntoView?.({ block: "center" });
  el.focus();
}

export function ProblemList({ problems, title }: { problems: Problem[]; title: string }) {
  if (problems.length === 0) return null;
  return (
    <section className="notice warning" aria-label="Problems to fix">
      <strong>{title}</strong>
      <ul>
        {problems.map((p, i) => (
          <li key={i}>
            <button type="button" className="link" onClick={() => focusField(p.itemId, p.field)}>
              {p.message}
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}

/** Problems as a lookup: "E1-T2:summary". */
export const problemKeys = (problems: Problem[]) => new Set(problems.map((p) => `${p.itemId}:${p.field}`));

import { useId } from "react";
import type { Backlog } from "../api/types";
import { useReviewChecks } from "../hooks/useReviewChecks";
import { reviewWarnings, type ReviewWarning } from "../model/warnings";
import { focusField } from "./common";

/** Review warnings for a backlog: non-blocking, each with a jump link. */
export function WarningList({ backlog, jump = true }: { backlog: Backlog; jump?: boolean }) {
  const { checks, fallback } = useReviewChecks();
  const headingId = useId();
  const warnings = reviewWarnings(backlog, checks);
  return (
    <section className="notice review-warnings" aria-labelledby={headingId}>
      <strong id={headingId}>Review warnings ({warnings.length})</strong>
      {warnings.length === 0 ? (
        <p>No warnings: no oversized or empty epics, near-duplicates, missing dependencies or cycles.</p>
      ) : (
        <>
          <p className="hint">Worth a look before creating. They don't block anything.</p>
          <ul>
            {warnings.map((w, i) => (
              <WarningItem key={i} warning={w} jump={jump} />
            ))}
          </ul>
        </>
      )}
      {fallback && <p className="hint">Could not load the review checks from Settings; using the defaults.</p>}
    </section>
  );
}

function WarningItem({ warning, jump }: { warning: ReviewWarning; jump: boolean }) {
  const target = warning.itemIds[0];
  return (
    <li>
      {warning.message}
      {jump && target && (
        <>
          {" "}
          <button type="button" className="link" onClick={() => focusField(target, "summary")} aria-label={`Go to ${target}`}>
            Go to {target}
          </button>
        </>
      )}
    </li>
  );
}

/** The current warning count, for the create confirmation. */
export function useWarningCount(backlog: Backlog | null): number {
  const { checks } = useReviewChecks();
  return backlog ? reviewWarnings(backlog, checks).length : 0;
}

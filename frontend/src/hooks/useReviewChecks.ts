// The active review checks from Settings, with the defaults as a fallback.

import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { ReviewChecksContent } from "../api/types";
import { DEFAULT_REVIEW_CHECKS } from "../model/warnings";

export function useReviewChecks(): { checks: ReviewChecksContent; version: number | null; fallback: boolean } {
  const [state, setState] = useState<{ checks: ReviewChecksContent; version: number | null; fallback: boolean }>({
    checks: DEFAULT_REVIEW_CHECKS,
    version: null,
    fallback: false,
  });
  useEffect(() => {
    let cancelled = false;
    api.setting("review_checks").then(
      (v) => !cancelled && setState({ checks: v.content as ReviewChecksContent, version: v.version, fallback: false }),
      () => !cancelled && setState({ checks: DEFAULT_REVIEW_CHECKS, version: null, fallback: true }),
    );
    return () => {
      cancelled = true;
    };
  }, []);
  return state;
}

// Reads a Jira run and keeps polling it while it is pending or running.
// `restart` polls again after the run was resumed.

import { useCallback, useEffect, useState } from "react";
import { api } from "../api/client";
import type { RunView } from "../api/types";
import { timing } from "../timing";

export const isActive = (run: RunView | null) => run?.status === "pending" || run?.status === "running";

export function useRunPolling(runId: string | undefined) {
  const [run, setRun] = useState<RunView | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [generation, setGeneration] = useState(0);

  useEffect(() => {
    if (!runId) return;
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | null = null;
    const tick = async () => {
      try {
        const view = await api.getRun(runId);
        if (cancelled) return;
        setRun(view);
        setError(null);
        if (isActive(view)) timer = setTimeout(tick, timing.pollMs);
      } catch (e) {
        if (cancelled) return;
        setError(e);
        timer = setTimeout(tick, timing.pollMs * 5); // keep trying; the run continues server-side
      }
    };
    void tick();
    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
    };
  }, [runId, generation]);

  const restart = useCallback((view?: RunView) => {
    if (view) setRun(view);
    setGeneration((g) => g + 1);
  }, []);

  return { run, error, restart };
}

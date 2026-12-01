// Loads one draft and autosaves local edits (design D10):
// - a save is sent autosaveMs after the last edit, or at once on a step change
// - only one save is in flight; edits made meanwhile trigger another save
// - a 409 stops autosaving until the TL picks "load newer" or "overwrite"
// - the browser warns before leaving while edits are unsaved

import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError } from "../api/client";
import type { Draft, DraftStep } from "../api/types";
import { timing } from "../timing";

export type SaveState = "saved" | "unsaved" | "saving" | "error" | "conflict";

export interface DraftHandle {
  status: "loading" | "ready" | "missing" | "error";
  loadError: unknown;
  draft: Draft | null;
  saveState: SaveState;
  saveError: unknown;
  /** The newer server version when saveState is "conflict". */
  conflict: Draft | null;
  edit: (change: (draft: Draft) => Draft) => void;
  goTo: (step: DraftStep) => void;
  loadNewer: () => void;
  overwrite: () => void;
  /** Merge server-owned fields (e.g. a new run) without marking the draft unsaved. */
  merge: (change: (draft: Draft) => Draft) => void;
}

export function useDraft(id: string): DraftHandle {
  const [status, setStatus] = useState<DraftHandle["status"]>("loading");
  const [loadError, setLoadError] = useState<unknown>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [saveState, setSaveState] = useState<SaveState>("saved");
  const [saveError, setSaveError] = useState<unknown>(null);
  const [conflict, setConflict] = useState<Draft | null>(null);

  // Refs hold what async code needs without re-running effects.
  const draftRef = useRef<Draft | null>(null);
  const revision = useRef(0);
  const editVersion = useRef(0); // bumps on every local edit
  const savedVersion = useRef(0); // editVersion covered by the last successful save
  const inFlight = useRef(false);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const blocked = useRef(false); // true while a conflict is unresolved
  const mounted = useRef(true);

  const clearTimer = () => {
    if (timer.current) clearTimeout(timer.current);
    timer.current = null;
  };

  const save = useCallback(async () => {
    clearTimer();
    const current = draftRef.current;
    if (!current || blocked.current || savedVersion.current === editVersion.current) return;
    if (inFlight.current) return; // the running save re-checks when it finishes
    inFlight.current = true;
    const version = editVersion.current;
    setSaveState("saving");
    try {
      const saved = await api.saveDraft(current.id, {
        base_revision: revision.current,
        title: "",
        spec_text: current.spec_text,
        project_key: current.project_key,
        extra_instructions: current.extra_instructions,
        step: current.step,
        backlog: current.backlog,
      });
      revision.current = saved.revision;
      savedVersion.current = version;
      setSaveError(null);
      if (mounted.current) {
        // Keep local content (it may be newer); take server-owned fields.
        setDraft((d) => (d ? { ...d, title: saved.title, revision: saved.revision, updated_at: saved.updated_at } : d));
      }
    } catch (error) {
      if (error instanceof ApiError && error.status === 409) {
        blocked.current = true;
        const current409 = (error.body as { current?: Draft } | null)?.current ?? null;
        setConflict(current409);
        setSaveState("conflict");
        inFlight.current = false;
        return;
      }
      setSaveError(error);
      setSaveState("error");
      inFlight.current = false;
      return;
    }
    inFlight.current = false;
    if (savedVersion.current !== editVersion.current) {
      void save(); // edits arrived during the save
    } else {
      setSaveState("saved");
    }
  }, []);

  const schedule = useCallback(
    (immediately: boolean) => {
      if (blocked.current) return;
      setSaveState((s) => (s === "saving" ? s : "unsaved"));
      clearTimer();
      if (immediately) void save();
      else timer.current = setTimeout(() => void save(), timing.autosaveMs);
    },
    [save],
  );

  const apply = (change: (draft: Draft) => Draft): Draft | null => {
    const current = draftRef.current;
    if (!current) return null;
    const next = change(current);
    draftRef.current = next;
    setDraft(next);
    return next;
  };

  const edit = useCallback(
    (change: (draft: Draft) => Draft) => {
      if (!apply(change)) return;
      editVersion.current++;
      schedule(false);
    },
    [schedule],
  );

  const goTo = useCallback(
    (step: DraftStep) => {
      if (!apply((d) => ({ ...d, step }))) return;
      editVersion.current++;
      schedule(true);
    },
    [schedule],
  );

  const merge = useCallback((change: (draft: Draft) => Draft) => {
    apply(change);
  }, []);

  const loadNewer = useCallback(() => {
    if (!conflict) return;
    draftRef.current = conflict;
    revision.current = conflict.revision;
    savedVersion.current = editVersion.current;
    blocked.current = false;
    setDraft(conflict);
    setConflict(null);
    setSaveState("saved");
  }, [conflict]);

  const overwrite = useCallback(() => {
    if (!conflict) return;
    revision.current = conflict.revision;
    blocked.current = false;
    setConflict(null);
    savedVersion.current = -1; // force a save of the local version
    void save();
  }, [conflict, save]);

  // Load.
  useEffect(() => {
    mounted.current = true;
    let cancelled = false;
    setStatus("loading");
    api
      .getDraft(id)
      .then((loaded) => {
        if (cancelled) return;
        draftRef.current = loaded;
        revision.current = loaded.revision;
        editVersion.current = 0;
        savedVersion.current = 0;
        blocked.current = false;
        setDraft(loaded);
        setConflict(null);
        setSaveState("saved");
        setStatus("ready");
      })
      .catch((error: unknown) => {
        if (cancelled) return;
        setLoadError(error);
        setStatus(error instanceof ApiError && error.status === 404 ? "missing" : "error");
      });
    return () => {
      cancelled = true;
      mounted.current = false;
      clearTimer();
    };
  }, [id]);

  // Warn before leaving with unsaved edits.
  useEffect(() => {
    const onBeforeUnload = (event: BeforeUnloadEvent) => {
      if (savedVersion.current !== editVersion.current || inFlight.current) {
        event.preventDefault();
        event.returnValue = "";
      }
    };
    window.addEventListener("beforeunload", onBeforeUnload);
    return () => window.removeEventListener("beforeunload", onBeforeUnload);
  }, []);

  return { status, loadError, draft, saveState, saveError, conflict, edit, goTo, loadNewer, overwrite, merge };
}

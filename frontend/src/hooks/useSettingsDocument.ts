// One Settings document: the active version, its history, the local edit,
// and save / restore / diff with the backend's conflict and validation rules.
// Saving is explicit (no autosave): every save becomes the live version.

import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "../api/client";
import type { ConfigVersion, ConfigVersionMeta, SettingsContent, SettingsDocument, SettingsProblem } from "../api/types";

export interface SettingsHandle {
  status: "loading" | "ready" | "error";
  loadError: unknown;
  active: ConfigVersion | null;
  history: ConfigVersionMeta[];
  content: SettingsContent | null;
  dirty: boolean;
  busy: boolean;
  /** Validation problems from the last rejected save (the edit is kept). */
  problems: SettingsProblem[];
  /** The newer version when a save was rejected as stale. */
  conflict: ConfigVersion | null;
  error: unknown;
  setContent: (content: SettingsContent) => void;
  save: (author: string, note: string) => Promise<boolean>;
  restore: (version: number, author: string) => Promise<boolean>;
  loadNewer: () => void;
}

const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);

export function useSettingsDocument(document: SettingsDocument): SettingsHandle {
  const [status, setStatus] = useState<SettingsHandle["status"]>("loading");
  const [loadError, setLoadError] = useState<unknown>(null);
  const [active, setActive] = useState<ConfigVersion | null>(null);
  const [history, setHistory] = useState<ConfigVersionMeta[]>([]);
  const [content, setContent] = useState<SettingsContent | null>(null);
  const [busy, setBusy] = useState(false);
  const [problems, setProblems] = useState<SettingsProblem[]>([]);
  const [conflict, setConflict] = useState<ConfigVersion | null>(null);
  const [error, setError] = useState<unknown>(null);

  const refreshHistory = useCallback(() => api.settingHistory(document).then(setHistory, setError), [document]);

  const adopt = useCallback(
    (version: ConfigVersion) => {
      setActive(version);
      setContent(structuredClone(version.content));
      setProblems([]);
      setConflict(null);
      setError(null);
      void refreshHistory();
    },
    [refreshHistory],
  );

  useEffect(() => {
    let cancelled = false;
    setStatus("loading");
    setActive(null);
    setContent(null);
    api.setting(document).then(
      (version) => {
        if (cancelled) return;
        adopt(version);
        setStatus("ready");
      },
      (e: unknown) => {
        if (cancelled) return;
        setLoadError(e);
        setStatus("error");
      },
    );
    return () => {
      cancelled = true;
    };
  }, [document, adopt]);

  const handleFailure = (e: unknown) => {
    if (e instanceof ApiError && e.status === 409) {
      setConflict((e.body as { current: ConfigVersion }).current);
      return;
    }
    if (e instanceof ApiError && e.status === 422 && (e.body as { error?: string }).error === "invalid_settings") {
      setProblems((e.body as { problems: SettingsProblem[] }).problems);
      return;
    }
    setError(e);
  };

  const run = async (call: () => Promise<ConfigVersion>): Promise<boolean> => {
    setBusy(true);
    setProblems([]);
    setError(null);
    try {
      adopt(await call());
      return true;
    } catch (e) {
      handleFailure(e);
      return false;
    } finally {
      setBusy(false);
    }
  };

  const save = (author: string, note: string) =>
    active && content !== null
      ? run(() =>
          api.saveSetting(document, { base_version: active.version, author: author.trim(), note: note.trim() || null, content }),
        )
      : Promise.resolve(false);

  const restore = (version: number, author: string) =>
    active ? run(() => api.restoreSetting(document, version, { base_version: active.version, author: author.trim() })) : Promise.resolve(false);

  const loadNewer = () => {
    if (conflict) adopt(conflict);
  };

  return {
    status,
    loadError,
    active,
    history,
    content,
    dirty: active !== null && content !== null && !same(content, active.content),
    busy,
    problems,
    conflict,
    error,
    setContent,
    save,
    restore,
    loadNewer,
  };
}

// A two-route router on the History API: "/" (draft list) and "/drafts/:id".
// The backend serves index.html for these paths (FRONTEND_DIST_DIR), so a
// reload on /drafts/:id lands back in the app.

import { useSyncExternalStore } from "react";

const listeners = new Set<() => void>();
const notify = () => listeners.forEach((l) => l());

function subscribe(listener: () => void) {
  listeners.add(listener);
  window.addEventListener("popstate", listener);
  return () => {
    listeners.delete(listener);
    window.removeEventListener("popstate", listener);
  };
}

export function navigate(path: string, { replace = false } = {}) {
  if (replace) window.history.replaceState(null, "", path);
  else window.history.pushState(null, "", path);
  notify();
}

export function usePath(): string {
  return useSyncExternalStore(subscribe, () => window.location.pathname);
}

export type Route = { name: "list" } | { name: "draft"; id: string } | { name: "notFound" };

export function parseRoute(path: string): Route {
  if (path === "/" || path === "") return { name: "list" };
  const match = /^\/drafts\/([^/]+)\/?$/.exec(path);
  if (match) return { name: "draft", id: decodeURIComponent(match[1]!) };
  return { name: "notFound" };
}

export const draftPath = (id: string) => `/drafts/${encodeURIComponent(id)}`;

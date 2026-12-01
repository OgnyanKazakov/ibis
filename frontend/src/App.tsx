import { createContext, useContext, useEffect, useState } from "react";
import { api } from "./api/client";
import type { Health } from "./api/types";
import { DraftList } from "./components/DraftList";
import { DraftView } from "./components/DraftView";
import { navigate, parseRoute, usePath } from "./router";

interface AppInfo {
  /** null until loaded, or when the health check failed. */
  health: Health | null;
  jiraConfigured: boolean;
}

const AppInfoContext = createContext<AppInfo>({ health: null, jiraConfigured: false });
export const useAppInfo = () => useContext(AppInfoContext);

export function App() {
  const route = parseRoute(usePath());
  const [health, setHealth] = useState<Health | null>(null);

  useEffect(() => {
    api.health().then(setHealth, () => setHealth(null));
  }, []);

  return (
    <AppInfoContext.Provider value={{ health, jiraConfigured: Boolean(health?.jira_flavor) }}>
      <header className="app-header">
        <a
          href="/"
          onClick={(e) => {
            e.preventDefault();
            navigate("/");
          }}
        >
          <h1>Spec-to-Backlog</h1>
        </a>
        {health && (
          <span className="env">
            Model: {health.model ?? health.llm_provider} · Jira: {health.jira_flavor ?? "not configured"}
          </span>
        )}
      </header>
      <main>
        {route.name === "list" && <DraftList />}
        {route.name === "draft" && <DraftView key={route.id} id={route.id} />}
        {route.name === "notFound" && (
          <div className="notice error" role="alert">
            <strong>Page not found.</strong> <a href="/">Back to drafts</a>
          </div>
        )}
      </main>
    </AppInfoContext.Provider>
  );
}
